from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import Exposure, Hedge, get_db
from ..services import fx_engine, market_data as md
from ..settings import get_settings

router = APIRouter(prefix="/api/fx", tags=["FX Intelligence"])


class ExposureIn(BaseModel):
    currency: str = Field(min_length=3, max_length=3)
    amount: float
    category: str = "receivable"
    due_date: date | None = None
    description: str = ""


class HedgeIn(BaseModel):
    currency: str = Field(min_length=3, max_length=3)
    amount: float
    contract_rate: float | None = None
    maturity: date | None = None
    counterparty: str = ""


class StressIn(BaseModel):
    custom: dict[str, float] | None = None


class HedgeSimIn(BaseModel):
    horizon_days: int = Field(63, ge=5, le=260)
    hedge_ratios: dict[str, float] = {}
    carry: dict[str, float] = {}


def _ctx(db: Session):
    s = get_settings(db)
    return s["base_currency"], s["include_cash_in_fx"], int(s["risk_lookback_days"])


@router.get("/exposures")
def exposures(db: Session = Depends(get_db)):
    base, inc, _ = _ctx(db)
    table = fx_engine.exposure_table(db, base, inc)
    items = [{"id": e.id, "currency": e.currency, "amount": e.amount, "category": e.category,
              "due_date": e.due_date.isoformat() if e.due_date else None, "description": e.description,
              "source": e.source} for e in db.query(Exposure).order_by(Exposure.currency, Exposure.id)]
    hedges = [{"id": h.id, "currency": h.currency, "amount": h.amount, "contract_rate": h.contract_rate,
               "maturity": h.maturity.isoformat() if h.maturity else None, "counterparty": h.counterparty,
               "source": h.source} for h in db.query(Hedge).order_by(Hedge.currency, Hedge.id)]
    return {**table, "items": items, "hedges": hedges, "include_cash": inc}


def _check_ccy(db: Session, c: str) -> str:
    c = c.upper()
    if c not in md.available_currencies(db):
        raise HTTPException(400, f"{c} has no ECB reference rate, so Jules Intel cannot value it.")
    return c


@router.post("/exposures")
def add_exposure(body: ExposureIn, db: Session = Depends(get_db)):
    if body.category not in {"receivable", "payable", "forecast_receipt", "forecast_payment", "other"}:
        raise HTTPException(400, "Unknown category")
    e = Exposure(currency=_check_ccy(db, body.currency), amount=body.amount, category=body.category,
                 due_date=body.due_date, description=body.description, source="user")
    db.add(e)
    db.commit()
    return {"id": e.id}


@router.delete("/exposures/{eid}")
def delete_exposure(eid: int, db: Session = Depends(get_db)):
    e = db.get(Exposure, eid)
    if not e:
        raise HTTPException(404, "Not found")
    db.delete(e)
    db.commit()
    return {"ok": True}


@router.post("/hedges")
def add_hedge(body: HedgeIn, db: Session = Depends(get_db)):
    h = Hedge(currency=_check_ccy(db, body.currency), amount=body.amount, contract_rate=body.contract_rate,
              maturity=body.maturity, counterparty=body.counterparty, source="user")
    db.add(h)
    db.commit()
    return {"id": h.id}


@router.delete("/hedges/{hid}")
def delete_hedge(hid: int, db: Session = Depends(get_db)):
    h = db.get(Hedge, hid)
    if not h:
        raise HTTPException(404, "Not found")
    db.delete(h)
    db.commit()
    return {"ok": True}


@router.get("/risk")
def risk(db: Session = Depends(get_db)):
    base, inc, lb = _ctx(db)
    return fx_engine.risk_report(db, base, inc, lb)


@router.get("/forecast")
def forecast(pair_base: str, pair_quote: str, horizon: int = 20, db: Session = Depends(get_db)):
    if not 1 <= horizon <= 130:
        raise HTTPException(400, "Horizon must be between 1 and 130 business days")
    if pair_base.upper() == pair_quote.upper():
        raise HTTPException(400, "Choose two different currencies")
    return fx_engine.forecast_pair(db, _check_ccy(db, pair_base), _check_ccy(db, pair_quote), horizon)


@router.post("/stress")
def stress(body: StressIn, db: Session = Depends(get_db)):
    base, inc, lb = _ctx(db)
    custom = {k.upper(): v / 100.0 for k, v in (body.custom or {}).items()} if body.custom else None
    return fx_engine.stress_test(db, base, inc, lb, custom)


@router.post("/hedge-sim")
def hedge_sim(body: HedgeSimIn, db: Session = Depends(get_db)):
    base, inc, lb = _ctx(db)
    return fx_engine.hedge_simulation(
        db, base, inc, lb, body.horizon_days,
        {k.upper(): v / 100.0 for k, v in body.hedge_ratios.items()},
        {k.upper(): v / 100.0 for k, v in body.carry.items()},
    )


@router.get("/rates/latest")
def latest_rates(db: Session = Depends(get_db)):
    base = get_settings(db)["base_currency"]
    wide = md.eur_frame(db)
    ccys = [c for c in md.available_currencies(db) if c != base]
    vals = md.value_in_base(db, ccys, base)
    last, prev = vals.iloc[-1], vals.iloc[-2]
    wk = vals.iloc[-6] if len(vals) > 6 else prev
    names = md.currency_names()
    return {"base": base, "date": str(wide.index[-1].date()), "source": md.SOURCE_LABEL,
            "rates": [{"currency": c, "name": names.get(c, ""), "per_base": float(1 / last[c]), "value_in_base": float(last[c]),
                       "change_1d": float(last[c] / prev[c] - 1), "change_1w": float(last[c] / wk[c] - 1)} for c in ccys]}
