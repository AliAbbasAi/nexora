from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import BankAccount, CashFlow, get_db
from ..services import liquidity_engine as le, market_data as md
from ..settings import get_settings

router = APIRouter(prefix="/api/liquidity", tags=["Liquidity Intelligence"])


class ScenarioIn(BaseModel):
    horizon_days: int = Field(91, ge=14, le=182)
    receipts_pct: float = 0
    payments_pct: float = 0
    receipt_delay_days: int = Field(0, ge=0, le=90)
    one_off_amount: float = 0
    one_off_date: date | None = None
    fx_shock_pct: float = 0


class FlowIn(BaseModel):
    account_id: int
    date: date
    amount: float
    category: str = "other"
    description: str = ""
    is_scheduled: bool = True


class AccountIn(BaseModel):
    name: str = Field(min_length=1)
    bank: str = ""
    currency: str = Field(min_length=3, max_length=3)
    opening_balance: float
    opening_date: date
    min_balance: float = 0


def _s(db):
    s = get_settings(db)
    return s["base_currency"], float(s["liquidity_buffer"])


@router.get("/positions")
def positions(db: Session = Depends(get_db)):
    base, _ = _s(db)
    return le.positions(db, base)


@router.get("/history")
def history(days: int = 180, db: Session = Depends(get_db)):
    base, _ = _s(db)
    return le.history(db, base, max(30, min(days, 730)))


@router.get("/forecast")
def forecast(horizon: int = 91, db: Session = Depends(get_db)):
    base, buf = _s(db)
    return le.forecast(db, base, max(14, min(horizon, 182)), buf)


@router.post("/scenario")
def scenario(body: ScenarioIn, db: Session = Depends(get_db)):
    base, buf = _s(db)
    params = body.model_dump()
    if params["one_off_date"]:
        params["one_off_date"] = params["one_off_date"].isoformat()
    return le.forecast(db, base, body.horizon_days, buf, scenario=params)


@router.get("/scheduled")
def scheduled(db: Session = Depends(get_db)):
    today = date.today()
    rows = (db.query(CashFlow, BankAccount).join(BankAccount)
            .filter(CashFlow.is_scheduled.is_(True), CashFlow.date >= today).order_by(CashFlow.date).all())
    return {"items": [{"id": f.id, "account": a.name, "account_id": a.id, "currency": a.currency, "date": f.date.isoformat(),
                       "amount": f.amount, "category": f.category, "description": f.description, "source": f.source}
                      for f, a in rows]}


@router.post("/flows")
def add_flow(body: FlowIn, db: Session = Depends(get_db)):
    if not db.get(BankAccount, body.account_id):
        raise HTTPException(404, "Account not found")
    f = CashFlow(**body.model_dump(), source="user")
    f.category = (f.category or "other").lower()
    db.add(f)
    db.commit()
    return {"id": f.id}


@router.delete("/flows/{fid}")
def delete_flow(fid: int, db: Session = Depends(get_db)):
    f = db.get(CashFlow, fid)
    if not f:
        raise HTTPException(404, "Not found")
    db.delete(f)
    db.commit()
    return {"ok": True}


@router.post("/accounts")
def add_account(body: AccountIn, db: Session = Depends(get_db)):
    c = body.currency.upper()
    if c not in md.available_currencies(db):
        raise HTTPException(400, f"{c} has no ECB reference rate")
    a = BankAccount(**{**body.model_dump(), "currency": c}, source="user")
    db.add(a)
    db.commit()
    return {"id": a.id}


@router.post("/accounts/{aid}/min-balance")
def set_min(aid: int, body: dict, db: Session = Depends(get_db)):
    a = db.get(BankAccount, aid)
    if not a:
        raise HTTPException(404, "Not found")
    try:
        a.min_balance = float(body.get("min_balance", 0))
    except (TypeError, ValueError):
        raise HTTPException(400, "min_balance must be a number")
    db.commit()
    return {"ok": True}


@router.delete("/accounts/{aid}")
def delete_account(aid: int, db: Session = Depends(get_db)):
    a = db.get(BankAccount, aid)
    if not a:
        raise HTTPException(404, "Not found")
    db.delete(a)
    db.commit()
    return {"ok": True}
