from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from .. import auth
from ..db import BankAccount, CashFlow, Exposure, Hedge, Payment, Supplier, get_db
from ..services import data_io, demo_data, market_data as md
from ..settings import get_settings, update_settings

router = APIRouter(prefix="/api", tags=["Data & settings"])

MODELS = {"exposures": Exposure, "hedges": Hedge, "suppliers": Supplier, "payments": Payment,
          "bank_accounts": BankAccount, "cash_flows": CashFlow}


def data_status(db: Session) -> dict:
    counts = {}
    for k, m in MODELS.items():
        counts[k] = {"demo": db.query(m).filter(m.source == "demo").count(),
                     "user": db.query(m).filter(m.source == "user").count()}
    return {"counts": counts, "has_demo": any(v["demo"] for v in counts.values()),
            "has_user": any(v["user"] for v in counts.values()),
            "rates": md.rate_status(db), "planted_issues": demo_data.planted_issues(db),
            "company": demo_data.company()}


@router.get("/status")
def status(db: Session = Depends(get_db)):
    return {**data_status(db), "settings": get_settings(db), "currencies": md.available_currencies(db),
            "currency_names": md.currency_names(), "auth_enabled": auth.enabled()}


@router.post("/rates/refresh")
def refresh(db: Session = Depends(get_db)):
    try:
        return md.refresh_rates(db)
    except md.MarketDataError as exc:
        raise HTTPException(503, str(exc))


@router.post("/rates/refresh-secondary")
def refresh_secondary(db: Session = Depends(get_db)):
    """Download a chunk of missing rupee history (call repeatedly until remaining is 0)."""
    return md.refresh_secondary(db, time_budget=35)


@router.put("/settings")
def put_settings(body: dict, db: Session = Depends(get_db)):
    if "base_currency" in body and str(body["base_currency"]).upper() not in md.available_currencies(db):
        raise HTTPException(400, "Base currency must have an ECB reference rate")
    try:
        return update_settings(db, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/demo/load")
def load_demo(db: Session = Depends(get_db)):
    if "PKR" not in md.available_currencies(db):
        raise HTTPException(409, "The demo company reports in Pakistani rupees: download the rupee rates first.")
    return demo_data.load_demo(db)


@router.post("/demo/clear")
def clear_demo(db: Session = Depends(get_db)):
    demo_data.clear_demo(db)
    return {"ok": True}


@router.post("/data/clear-user")
def clear_user(dataset: str = "all", db: Session = Depends(get_db)):
    order = ["payments", "suppliers", "cash_flows", "bank_accounts", "hedges", "exposures"]
    targets = order if dataset == "all" else [dataset]
    for k in targets:
        if k not in MODELS:
            raise HTTPException(400, "Unknown dataset")
        m = MODELS[k]
        if k == "suppliers":  # payments of user suppliers go too
            ids = [s.id for s in db.query(Supplier).filter(Supplier.source == "user")]
            db.query(Payment).filter(Payment.supplier_id.in_(ids)).delete(synchronize_session=False)
        if k == "bank_accounts":
            ids = [a.id for a in db.query(BankAccount).filter(BankAccount.source == "user")]
            db.query(CashFlow).filter(CashFlow.account_id.in_(ids)).delete(synchronize_session=False)
        db.query(m).filter(m.source == "user").delete(synchronize_session=False)
    db.commit()
    return {"ok": True}


@router.get("/templates")
def templates():
    return {k: {kk: v[kk] for kk in ("title", "required", "optional", "help")} for k, v in data_io.TEMPLATES.items()}


@router.get("/data-guide")
def data_guide(db: Session = Depends(get_db)):
    """The four files the app asks for, explained in plain words, with example rows and counts."""
    st = data_status(db)
    c = st["counts"]
    counts = {"bank_accounts": c["bank_accounts"], "cash_flows": c["cash_flows"], "payments": c["payments"],
              "fx_items": {k: c["exposures"][k] + c["hedges"][k] for k in ("demo", "user")}}
    out = []
    for g in data_io.GUIDED_FILES:
        t = data_io.TEMPLATES[g["kind"]]
        out.append({**g, "title": t["title"], "help": t["help"], "required": t["required"],
                    "column_order": t["required"] + t["optional"], "example": t["example"], "count": counts[g["kind"]]})
    return {"files": out, "company": demo_data.company(), "has_demo": st["has_demo"]}


@router.get("/samples/{kind}.csv", response_class=PlainTextResponse)
def sample(kind: str, db: Session = Depends(get_db)):
    if kind not in {g["kind"] for g in data_io.GUIDED_FILES}:
        raise HTTPException(404, "Unknown sample")
    if not data_status(db)["has_demo"]:
        raise HTTPException(409, "Load the demo company first; the sample files are its data.")
    return PlainTextResponse(data_io.sample_csv(db, kind), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename=julesintel_sample_{kind}.csv"})


@router.get("/templates/{kind}.csv", response_class=PlainTextResponse)
def template(kind: str):
    if kind not in data_io.TEMPLATES:
        raise HTTPException(404, "Unknown template")
    return PlainTextResponse(data_io.template_csv(kind), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename=julesintel_template_{kind}.csv"})


@router.post("/import/{kind}")
async def import_file(kind: str, file: UploadFile = File(...), replace: bool = Form(False), db: Session = Depends(get_db)):
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(413, "File too large (20 MB max)")
    try:
        return data_io.import_csv(db, kind, content, set(md.available_currencies(db)), replace)
    except data_io.ImportError_ as exc:
        db.rollback()
        raise HTTPException(422, {"message": "Import failed - nothing was saved.", "problems": exc.problems[:50]})
