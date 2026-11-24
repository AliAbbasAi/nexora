"""Real exchange-rate data.

Source: European Central Bank euro foreign exchange reference rates, served free and
without an API key by the Frankfurter API (https://frankfurter.dev). Rates are
published once per working day around 16:00 CET. They are reference rates, not
tradable quotes.

Rates are cached in the local database so the app keeps working offline with the
last data it downloaded. Nothing here ever invents a rate: if a currency/date is not
available the caller gets an explicit error.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

import httpx
import pandas as pd
from sqlalchemy import func, insert
from sqlalchemy.orm import Session

from ..db import FxRate, Setting

log = logging.getLogger("nexora.market")
API = "https://api.frankfurter.dev/v1"
HISTORY_YEARS = 3
SOURCE_LABEL = "European Central Bank reference rates (via Frankfurter API)"

CURRENCY_NAMES: dict[str, str] = {}


class MarketDataError(RuntimeError):
    pass


def refresh_rates(db: Session, years: int = HISTORY_YEARS) -> dict:
    """Download any missing daily rates (up to `years` of history). Returns a status dict."""
    last = db.query(func.max(FxRate.date)).scalar()
    start = (last + timedelta(days=1)) if last else date.today() - timedelta(days=365 * years + 5)
    if start > date.today():
        return {"added_days": 0, "latest": str(last)}
    try:
        with httpx.Client(timeout=60, follow_redirects=True) as client:
            resp = client.get(f"{API}/{start.isoformat()}..{date.today().isoformat()}")
            resp.raise_for_status()
            payload = resp.json()
            if not CURRENCY_NAMES:
                try:
                    CURRENCY_NAMES.update(client.get(f"{API}/currencies").json())
                except Exception:  # names are cosmetic only
                    pass
    except Exception as exc:  # network failure -> keep cached data
        log.warning("Rate refresh failed: %s", exc)
        raise MarketDataError(f"Could not reach the ECB rate service: {exc}") from exc

    added = 0
    returned = [date.fromisoformat(d) for d in payload.get("rates", {})]
    existing = ({d for (d,) in db.query(FxRate.date).filter(FxRate.date >= min(returned)).distinct()}
                if returned else set())
    rows = []
    for day_str, rates in payload.get("rates", {}).items():
        d = date.fromisoformat(day_str)
        if d in existing:
            continue
        rows.extend({"date": d, "currency": ccy, "rate_per_eur": float(rate)} for ccy, rate in rates.items())
        added += 1
    if rows:  # one bulk insert: fast on a hosted database as well as on SQLite
        db.execute(insert(FxRate), rows)
    _set(db, "rates_last_checked", datetime.utcnow().isoformat(timespec="seconds"))
    db.commit()
    return {"added_days": added, "latest": str(db.query(func.max(FxRate.date)).scalar())}


def _set(db: Session, key: str, value: str) -> None:
    import json
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=json.dumps(value)))
    else:
        row.value = json.dumps(value)


def rate_status(db: Session) -> dict:
    import json
    latest = db.query(func.max(FxRate.date)).scalar()
    first = db.query(func.min(FxRate.date)).scalar()
    days = db.query(func.count(func.distinct(FxRate.date))).scalar()
    checked = db.get(Setting, "rates_last_checked")
    return {
        "source": SOURCE_LABEL,
        "latest_date": str(latest) if latest else None,
        "first_date": str(first) if first else None,
        "trading_days": days,
        "last_checked_utc": json.loads(checked.value) if checked else None,
    }


def available_currencies(db: Session) -> list[str]:
    ccys = {c for (c,) in db.query(FxRate.currency).distinct()}
    if ccys:
        ccys.add("EUR")
    return sorted(ccys)


def currency_names() -> dict[str, str]:
    return dict(CURRENCY_NAMES)


# --------------------------------------------------------------------------- frames
_cache: dict = {"key": None, "frame": None}


def eur_frame(db: Session) -> pd.DataFrame:
    """Wide DataFrame: index=date, columns=currency, values=units per 1 EUR (EUR=1)."""
    latest = db.query(func.max(FxRate.date)).scalar()
    count = db.query(func.count(FxRate.date)).scalar()
    key = (latest, count)
    if _cache["key"] == key and _cache["frame"] is not None:
        return _cache["frame"]
    rows = db.query(FxRate.date, FxRate.currency, FxRate.rate_per_eur).all()
    if not rows:
        raise MarketDataError("No exchange-rate data yet. Use 'Refresh rates' on the Data page (internet needed).")
    df = pd.DataFrame(rows, columns=["date", "currency", "rate"])
    wide = df.pivot(index="date", columns="currency", values="rate").sort_index()
    wide.index = pd.to_datetime(wide.index)
    wide["EUR"] = 1.0
    wide = wide.ffill()
    _cache.update(key=key, frame=wide)
    return wide


def value_in_base(db: Session, currencies: list[str], base: str) -> pd.DataFrame:
    """Value of 1 unit of each currency expressed in `base`, per day (real history)."""
    wide = eur_frame(db)
    missing = [c for c in set(currencies) | {base} if c not in wide.columns]
    if missing:
        raise MarketDataError(f"No ECB reference rate for: {', '.join(sorted(missing))}")
    return wide[currencies].rdiv(wide[base], axis=0) if currencies else pd.DataFrame(index=wide.index)


def pair_series(db: Session, base_ccy: str, quote_ccy: str) -> pd.Series:
    """Market-convention pair BASE/QUOTE = units of QUOTE per 1 BASE (e.g. EUR/USD = 1.08)."""
    wide = eur_frame(db)
    for c in (base_ccy, quote_ccy):
        if c not in wide.columns:
            raise MarketDataError(f"No ECB reference rate for {c}")
    return (wide[quote_ccy] / wide[base_ccy]).rename(f"{base_ccy}/{quote_ccy}")


def spot_in_base(db: Session, currencies: list[str], base: str) -> dict[str, float]:
    vals = value_in_base(db, list(currencies), base)
    last = vals.iloc[-1]
    return {c: float(last[c]) for c in currencies}


def convert_on_dates(db: Session, amounts: pd.Series, currencies: pd.Series, dates: pd.Series, base: str) -> pd.Series:
    """Convert amounts to base currency using the ECB rate on (or most recently before) each date."""
    wide = eur_frame(db)
    unknown = set(currencies.unique()) - set(wide.columns)
    if unknown:
        raise MarketDataError(f"No ECB reference rate for: {', '.join(sorted(unknown))}")
    full = wide.reindex(pd.date_range(wide.index.min(), max(wide.index.max(), pd.to_datetime(dates).max()))).ffill()
    d = pd.to_datetime(dates).clip(lower=full.index.min())
    rows = full.index.get_indexer(d)
    arr = full.to_numpy()
    base_rates = arr[rows, full.columns.get_loc(base)]
    ccy_rates = arr[rows, full.columns.get_indexer(currencies)]
    return pd.Series(amounts.to_numpy() * base_rates / ccy_rates, index=amounts.index)
