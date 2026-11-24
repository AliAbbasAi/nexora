"""Global Liquidity Intelligence engine.

* Positions - balance per bank account = opening balance + booked cash flows, converted
  to the base currency at the latest real ECB rate.
* Forecast  - classic 13-week treasury cash forecast built from two parts:
    1. Scheduled items you entered (payroll, tax, loan repayments...) are used as-is.
    2. Every other flow category is projected from its own recent history
       (average net flow for each weekday over the last 13 weeks).
  The uncertainty band comes from how much daily flows actually varied around that
  average. The statistical part is back-tested on the most recent 4 weeks and compared
  with a naive "balance stays flat" forecast, so you can see whether it adds value.
* Scenarios - stress the forecast: slower receipts, lower receipts, higher payments, a
  one-off outflow, or a move in exchange rates.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from ..db import BankAccount, CashFlow
from . import market_data as md

FIT_DAYS = 91
BACKTEST_DAYS = 28
Z80 = 1.2816


def _frames(db: Session) -> tuple[pd.DataFrame, pd.DataFrame]:
    accts = pd.DataFrame([{
        "account_id": a.id, "name": a.name, "bank": a.bank, "currency": a.currency,
        "opening_balance": a.opening_balance, "opening_date": pd.Timestamp(a.opening_date),
        "min_balance": a.min_balance, "source": a.source,
    } for a in db.query(BankAccount).all()])
    flows = pd.DataFrame([{
        "id": f.id, "account_id": f.account_id, "date": pd.Timestamp(f.date), "amount": f.amount,
        "category": f.category, "description": f.description, "is_scheduled": f.is_scheduled,
    } for f in db.query(CashFlow).all()],
        columns=["id", "account_id", "date", "amount", "category", "description", "is_scheduled"])
    return accts, flows


def positions(db: Session, base: str) -> dict:
    accts, flows = _frames(db)
    if accts.empty:
        return {"empty": True, "message": "No bank accounts yet."}
    today = pd.Timestamp(date.today())
    booked = flows[(~flows["is_scheduled"].astype(bool)) & (flows["date"] <= today)]
    sums = booked.groupby("account_id")["amount"].sum()
    accts["balance"] = accts["opening_balance"] + accts["account_id"].map(sums).fillna(0)
    spot = md.spot_in_base(db, sorted(accts["currency"].unique()), base)
    accts["rate_to_base"] = accts["currency"].map(spot)
    accts["balance_base"] = accts["balance"] * accts["rate_to_base"]
    accts["min_balance_base"] = accts["min_balance"] * accts["rate_to_base"]
    total = float(accts["balance_base"].sum())
    by_ccy = (accts.groupby("currency").agg(balance=("balance", "sum"), balance_base=("balance_base", "sum"))
              .reset_index().sort_values("balance_base", ascending=False))
    by_bank = accts.groupby("bank")["balance_base"].sum().sort_values(ascending=False)
    last_flow = booked.groupby("account_id")["date"].max()
    return {
        "base": base, "total_base": total,
        "as_of_rates": str(md.eur_frame(db).index[-1].date()),
        "accounts": [{
            **{k: (v.date().isoformat() if isinstance(v, pd.Timestamp) else v) for k, v in r.items()},
            "last_activity": last_flow.get(r["account_id"]).date().isoformat() if r["account_id"] in last_flow else None,
            "below_minimum": bool(r["balance"] < r["min_balance"]),
        } for r in accts.to_dict("records")],
        "by_currency": [{**r, "share": r["balance_base"] / total if total else 0} for r in by_ccy.to_dict("records")],
        "by_bank": [{"bank": b, "balance_base": float(v), "share": float(v / total) if total else 0} for b, v in by_bank.items()],
    }


def history(db: Session, base: str, days: int = 180) -> dict:
    accts, flows = _frames(db)
    if accts.empty:
        return {"empty": True}
    today = pd.Timestamp(date.today())
    start = today - pd.Timedelta(days=days)
    idx = pd.date_range(start, today, freq="D")
    booked = flows[(~flows["is_scheduled"].astype(bool)) & (flows["date"] <= today)]
    wide = md.eur_frame(db).reindex(pd.date_range(md.eur_frame(db).index.min(), today)).ffill()
    total = pd.Series(0.0, index=idx)
    by_ccy: dict[str, pd.Series] = {}
    for a in accts.to_dict("records"):
        f = booked[booked["account_id"] == a["account_id"]].groupby("date")["amount"].sum()
        daily = f.reindex(pd.date_range(min(a["opening_date"], start), today), fill_value=0).cumsum() + a["opening_balance"]
        bal = daily.reindex(idx).ffill().fillna(a["opening_balance"])
        bal[idx < a["opening_date"]] = 0.0
        conv = (wide[base] / wide[a["currency"]]).reindex(idx).to_numpy()
        val = bal * conv
        total += val
        by_ccy[a["currency"]] = by_ccy.get(a["currency"], 0) + val
    return {"dates": [d.date().isoformat() for d in idx], "total_base": total.round(2).tolist(),
            "by_currency": {c: s.round(2).tolist() for c, s in by_ccy.items()},
            "note": "Historical balances valued at each day's ECB rate, so currency moves show up in the total."}


# --------------------------------------------------------------------- forecasting core
def _baseline(acct_flows: pd.DataFrame, fit_end: pd.Timestamp, stat_categories: set[str]) -> tuple[dict, float]:
    """Weekday-average daily net flow per statistical category, fitted on FIT_DAYS before fit_end.
    Returns ({category: np.array(7)}, daily residual std)."""
    start = fit_end - pd.Timedelta(days=FIT_DAYS)
    idx = pd.date_range(start, fit_end - pd.Timedelta(days=1), freq="D")
    hist = acct_flows[(acct_flows["date"] >= start) & (acct_flows["date"] < fit_end)
                      & (acct_flows["category"].isin(stat_categories))]
    profiles: dict[str, np.ndarray] = {}
    resid_total = pd.Series(0.0, index=idx)
    for cat, g in hist.groupby("category"):
        daily = g.groupby("date")["amount"].sum().reindex(idx, fill_value=0.0)
        prof = daily.groupby(daily.index.weekday).mean().reindex(range(7), fill_value=0.0).to_numpy()
        profiles[cat] = prof
        resid_total += daily - prof[daily.index.weekday]
    return profiles, float(resid_total.std()) if len(idx) > 1 else 0.0


def _account_forecast(acct: dict, flows: pd.DataFrame, start: pd.Timestamp, horizon: int,
                      use_scheduled: bool = True, fit_end: pd.Timestamp | None = None) -> dict:
    fit_end = fit_end or start
    f = flows[flows["account_id"] == acct["account_id"]]
    days = pd.date_range(start, periods=horizon, freq="D")
    sched = f[f["is_scheduled"].astype(bool) & (f["date"] >= start) & (f["date"] <= days[-1])] if use_scheduled else f.iloc[0:0]
    sched_cats = set(sched["category"])
    actual_hist = f[~f["is_scheduled"].astype(bool)]
    stat_cats = set(actual_hist["category"]) - sched_cats
    profiles, sigma = _baseline(actual_hist, fit_end, stat_cats)
    inflow = np.zeros(horizon)
    outflow = np.zeros(horizon)
    wd = days.weekday.to_numpy()
    for cat, prof in profiles.items():
        vals = prof[wd]
        (inflow if prof.sum() >= 0 else outflow)[:] += vals
    s_in = sched[sched["amount"] > 0].groupby("date")["amount"].sum().reindex(days, fill_value=0).to_numpy()
    s_out = sched[sched["amount"] < 0].groupby("date")["amount"].sum().reindex(days, fill_value=0).to_numpy()
    return {"days": days, "stat_in": inflow, "stat_out": outflow, "sched_in": s_in, "sched_out": s_out,
            "sigma": sigma, "stat_categories": sorted(stat_cats), "scheduled_categories": sorted(sched_cats),
            "scheduled_items": int(len(sched))}


def forecast(db: Session, base: str, horizon: int = 91, buffer: float = 0.0, scenario: dict | None = None) -> dict:
    accts, flows = _frames(db)
    if accts.empty:
        return {"empty": True, "message": "No bank accounts yet."}
    pos = positions(db, base)
    bal_by_acct = {a["account_id"]: a["balance"] for a in pos["accounts"]}
    spot = md.spot_in_base(db, sorted(accts["currency"].unique()), base)
    start = pd.Timestamp(date.today()) + pd.Timedelta(days=1)
    sc = scenario or {}

    def build(apply: bool) -> dict:
        total = None
        var = np.zeros(horizon)
        per_acct = []
        inflows = np.zeros(horizon)
        outflows = np.zeros(horizon)
        for a in accts.to_dict("records"):
            fc = _account_forecast(a, flows, start, horizon)
            fx = spot[a["currency"]]
            if apply and a["currency"] != base and sc.get("fx_shock_pct"):
                fx = fx * (1 - sc["fx_shock_pct"] / 100.0)  # base currency strengthens by X%
            inn = fc["stat_in"] + fc["sched_in"]
            out = fc["stat_out"] + fc["sched_out"]
            if apply:
                inn = inn * (1 + sc.get("receipts_pct", 0) / 100.0)
                out = out * (1 + sc.get("payments_pct", 0) / 100.0)
                delay = int(sc.get("receipt_delay_days", 0) or 0)
                if delay > 0:
                    inn = np.concatenate([np.zeros(delay), inn])[:horizon]
            net = inn + out
            bal = bal_by_acct[a["account_id"]] + np.cumsum(net)
            per_acct.append({"account_id": a["account_id"], "name": a["name"], "currency": a["currency"],
                             "min_balance": a["min_balance"], "balance": bal, "fx": fx,
                             "stat_categories": fc["stat_categories"], "scheduled_categories": fc["scheduled_categories"],
                             "scheduled_items": fc["scheduled_items"]})
            total = bal * fx if total is None else total + bal * fx
            var += (fc["sigma"] * fx) ** 2
            inflows += inn * fx
            outflows += out * fx
        if apply and sc.get("one_off_amount"):
            when = pd.Timestamp(sc.get("one_off_date") or start)
            k = max(0, min(horizon - 1, (when - start).days))
            total = total.copy()
            total[k:] -= float(sc["one_off_amount"])
            outflows[k] -= float(sc["one_off_amount"])
        band = Z80 * np.sqrt(var) * np.sqrt(np.arange(1, horizon + 1))
        return {"total": total, "band": band, "per_acct": per_acct, "inflows": inflows, "outflows": outflows}

    base_run = build(False)
    days = pd.date_range(start, periods=horizon, freq="D")
    result = {
        "base": base, "start_balance_base": pos["total_base"], "horizon_days": horizon,
        "dates": [d.date().isoformat() for d in days],
        "baseline": _summarise(base_run, days, buffer),
    }
    if scenario:
        result["scenario"] = _summarise(build(True), days, buffer)
        result["scenario_params"] = scenario
    result["method"] = {
        "scheduled_items": sum(a["scheduled_items"] for a in base_run["per_acct"]),
        "accounts": [{"name": a["name"], "currency": a["currency"],
                      "statistical": a["stat_categories"], "scheduled": a["scheduled_categories"]}
                     for a in base_run["per_acct"]],
        "note": (f"Scheduled items are used exactly as entered. Other categories are projected from their "
                 f"weekday average over the last {FIT_DAYS} days. Band = 80% range based on how much daily "
                 f"flows varied historically. Foreign balances valued at today's ECB rate."),
    }
    result["backtest"] = backtest(db, base, accts, flows, spot)
    return result


def _summarise(run: dict, days: pd.DatetimeIndex, buffer: float) -> dict:
    total = run["total"]
    k = int(np.argmin(total))
    breaches = []
    for a in run["per_acct"]:
        below = np.where(a["balance"] < a["min_balance"])[0]
        if len(below):
            breaches.append({"account": a["name"], "currency": a["currency"],
                             "date": days[below[0]].date().isoformat(),
                             "min_balance": a["min_balance"], "projected_low": float(a["balance"].min())})
    buffer_breach = None
    if buffer:
        b = np.where(total < buffer)[0]
        if len(b):
            buffer_breach = days[b[0]].date().isoformat()
    weekly = pd.DataFrame({"in": run["inflows"], "out": run["outflows"]}, index=days).resample("W-MON", label="left", closed="left").sum()
    avg_net = float((run["inflows"] + run["outflows"]).mean())
    runway = float(total[0] / -avg_net) if avg_net < 0 and total[0] > 0 else None
    return {
        "total": np.round(total, 2).tolist(),
        "lo80": np.round(total - run["band"], 2).tolist(),
        "hi80": np.round(total + run["band"], 2).tolist(),
        "end_balance": float(total[-1]), "min_balance": float(total[k]), "min_date": days[k].date().isoformat(),
        "lo80_min": float((total - run["band"]).min()),
        "account_breaches": breaches, "buffer_breach_date": buffer_breach,
        "avg_daily_net": avg_net, "runway_days": runway,
        "weekly": {"weeks": [d.date().isoformat() for d in weekly.index],
                   "inflows": weekly["in"].round(2).tolist(), "outflows": weekly["out"].round(2).tolist()},
    }


def backtest(db: Session, base: str, accts: pd.DataFrame, flows: pd.DataFrame, spot: dict) -> dict | None:
    """Re-run the statistical part as if it were 4 weeks ago, and compare to what happened."""
    today = pd.Timestamp(date.today())
    origin = today - pd.Timedelta(days=BACKTEST_DAYS - 1)
    actual = flows[~flows["is_scheduled"].astype(bool)]
    if actual.empty or actual["date"].min() > origin - pd.Timedelta(days=FIT_DAYS // 2):
        return None
    days = pd.date_range(origin, periods=BACKTEST_DAYS, freq="D")
    fc_tot = np.zeros(BACKTEST_DAYS)
    act_tot = np.zeros(BACKTEST_DAYS)
    for a in accts.to_dict("records"):
        f = actual[actual["account_id"] == a["account_id"]]
        # Categories you schedule (payroll, tax...) are treated as known, exactly like the live forecast,
        # so the test measures only the statistical part.
        known = set(flows[(flows["account_id"] == a["account_id"]) & flows["is_scheduled"].astype(bool)]["category"])
        cats = set(f["category"]) - known
        profiles, _ = _baseline(f, origin, cats)
        pred = sum((p[days.weekday.to_numpy()] for p in profiles.values()), np.zeros(BACKTEST_DAYS))
        stat = f[f["category"].isin(cats)]
        real = stat[(stat["date"] >= origin) & (stat["date"] <= days[-1])].groupby("date")["amount"].sum().reindex(days, fill_value=0).to_numpy()
        fc_tot += np.cumsum(pred) * spot[a["currency"]]
        act_tot += np.cumsum(real) * spot[a["currency"]]
    mae_model = float(np.mean(np.abs(fc_tot - act_tot)))
    mae_flat = float(np.mean(np.abs(act_tot)))  # flat forecast predicts zero cumulative change
    return {
        "window": f"{days[0].date()} to {days[-1].date()}",
        "mae_model": mae_model, "mae_flat": mae_flat,
        "skill_vs_flat": 1 - mae_model / mae_flat if mae_flat else None,
        "end_error": float(fc_tot[-1] - act_tot[-1]),
        "dates": [d.date().isoformat() for d in days],
        "forecast_cum": np.round(fc_tot, 2).tolist(), "actual_cum": np.round(act_tot, 2).tolist(),
        "note": "Re-runs the statistical part of the forecast as if it were 4 weeks ago (scheduled categories such as "
                "payroll and tax excluded, as they are entered by you) and compares it with what actually happened, "
                "and with a naive forecast of no net change.",
    }
