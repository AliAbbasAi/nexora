from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import Payment, Supplier, get_db
from ..services import data_io, payment_engine as pe
from ..settings import get_settings

router = APIRouter(prefix="/api/payments", tags=["Payment Intelligence"])


class ReviewIn(BaseModel):
    status: str
    note: str = ""


class SupplierBankIn(BaseModel):
    bank_account: str


def _scored(db: Session):
    s = get_settings(db)
    df, dups = pe.score_payments(db, s["base_currency"], float(s["approval_threshold"]))
    return s, df, dups


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    s, df, dups = _scored(db)
    return {"base": s["base_currency"], "threshold": s["approval_threshold"], **pe.summary(df, dups)}


@router.get("/list")
def list_payments(level: str = "all", status: str = "all", q: str = "", supplier_id: int | None = None,
                  limit: int = 200, offset: int = 0, db: Session = Depends(get_db)):
    s, df, _ = _scored(db)
    if df.empty:
        return {"total": 0, "items": [], "base": s["base_currency"]}
    if level != "all":
        df = df[df["risk_level"] == level] if level != "flagged" else df[df["risk_level"] != "low"]
    if status != "all":
        df = df[df["review_status"] == status]
    if supplier_id:
        df = df[df["supplier_id"] == supplier_id]
    if q:
        ql = q.lower()
        df = df[df["supplier"].str.lower().str.contains(ql, regex=False)
                | df["invoice_number"].str.lower().str.contains(ql, regex=False)
                | df["description"].str.lower().str.contains(ql, regex=False)]
    df = df.sort_values(["risk_score", "payment_date"], ascending=[False, False])
    return {"total": int(len(df)), "base": s["base_currency"],
            "items": pe.payment_records(df.iloc[offset:offset + limit])}


@router.get("/duplicates")
def duplicates(db: Session = Depends(get_db)):
    s, df, dups = _scored(db)
    status = dict(zip(df["id"], df["review_status"])) if not df.empty else {}
    for d in dups:
        d["review_status"] = [status.get(i, "open") for i in d["payment_ids"]]
    return {"base": s["base_currency"], "pairs": dups}


@router.get("/suppliers")
def suppliers(db: Session = Depends(get_db)):
    s, df, dups = _scored(db)
    return {"base": s["base_currency"], "suppliers": pe.supplier_risk(df, dups)}


@router.post("/{pid}/review")
def review(pid: int, body: ReviewIn, db: Session = Depends(get_db)):
    if body.status not in {"open", "cleared", "confirmed_issue"}:
        raise HTTPException(400, "status must be open, cleared or confirmed_issue")
    p = db.get(Payment, pid)
    if not p:
        raise HTTPException(404, "Payment not found")
    p.review_status = body.status
    p.review_note = body.note
    p.reviewed_at = datetime.utcnow() if body.status != "open" else None
    db.commit()
    return {"ok": True}


@router.post("/suppliers/{sid}/bank-account")
def update_bank(sid: int, body: SupplierBankIn, db: Session = Depends(get_db)):
    """Record a verified change of supplier bank details (sets the change date to today)."""
    sup = db.get(Supplier, sid)
    if not sup:
        raise HTTPException(404, "Supplier not found")
    if body.bank_account.strip() and body.bank_account.strip() != sup.bank_account:
        sup.bank_account = body.bank_account.strip()
        sup.bank_account_changed_on = datetime.utcnow().date()
        db.commit()
    return {"ok": True}


@router.get("/export.csv", response_class=PlainTextResponse)
def export(level: str = "flagged", db: Session = Depends(get_db)):
    _, df, _ = _scored(db)
    if not df.empty and level != "all":
        df = df[df["risk_level"] != "low"] if level == "flagged" else df[df["risk_level"] == level]
    csv = data_io.export_payments_review(pe.payment_records(df.sort_values("risk_score", ascending=False)) if not df.empty else [])
    return PlainTextResponse(csv, media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename=julesintel_payment_review_{level}.csv"})
