"""CSV import / templates. Users bring their own data through simple spreadsheets.

Each dataset has a template with required and optional columns. Imports are
validated row by row; if any row is invalid nothing is saved and the user gets a list
of the exact problems (row number + column).
"""
from __future__ import annotations

import io
from datetime import date

import pandas as pd
from sqlalchemy.orm import Session

from ..db import BankAccount, CashFlow, Exposure, Hedge, Payment, Supplier

TEMPLATES: dict[str, dict] = {
    "exposures": {
        "title": "FX exposures",
        "required": ["currency", "amount", "category"],
        "optional": ["due_date", "description"],
        "help": "amount: positive = you will receive the currency, negative = you owe it. "
                "category: receivable, payable, forecast_receipt, forecast_payment or other.",
        "example": [["EUR", 250000, "receivable", "2027-02-28", "Invoice batch Q1"],
                    ["JPY", -12000000, "payable", "2027-01-15", "Component order"]],
    },
    "hedges": {
        "title": "FX hedges (forwards)",
        "required": ["currency", "amount"],
        "optional": ["contract_rate", "maturity", "counterparty"],
        "help": "amount signed like exposures: selling 1m USD forward = -1000000.",
        "example": [["EUR", -500000, 1.09, "2027-03-31", "Bank name"]],
    },
    "suppliers": {
        "title": "Suppliers",
        "required": ["name"],
        "optional": ["country", "bank_account", "bank_account_changed_on", "onboarded_on"],
        "help": "bank_account: the account on your approved supplier master record.",
        "example": [["Example Supplier Ltd", "United Kingdom", "GB00XXXX00000000", "", "2023-04-01"]],
    },
    "payments": {
        "title": "Supplier payments",
        "required": ["supplier", "payment_date", "amount", "currency"],
        "optional": ["invoice_number", "invoice_date", "paid_to_account", "description"],
        "help": "supplier must match a supplier name (unknown names are created automatically). "
                "paid_to_account: the account the money actually went to.",
        "example": [["Example Supplier Ltd", "2026-10-03", 12500.00, "GBP", "INV-1043", "2026-09-12", "GB00XXXX00000000", "Raw materials"]],
    },
    "bank_accounts": {
        "title": "Bank accounts",
        "required": ["name", "currency", "opening_balance", "opening_date"],
        "optional": ["bank", "min_balance"],
        "help": "opening_balance on opening_date; later movements come from the cash-flows file.",
        "example": [["UK Operating", "GBP", 500000, "2026-01-01", "Example Bank", 100000]],
    },
    "cash_flows": {
        "title": "Cash flows",
        "required": ["account", "date", "amount"],
        "optional": ["category", "description", "is_scheduled"],
        "help": "account must match a bank account name. amount: positive = money in. "
                "is_scheduled: yes for known future items (payroll, tax, loan repayments). "
                "Suggested categories: customer_receipts, supplier_payments, payroll, tax, debt_service, capex, intercompany, other.",
        "example": [["UK Operating", "2026-11-03", 42000, "customer_receipts", "Receipts", "no"],
                    ["UK Operating", "2026-12-24", -180000, "payroll", "December payroll", "yes"]],
    },
}

CATEGORIES = {"receivable", "payable", "forecast_receipt", "forecast_payment", "other"}


class ImportError_(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems[:5]))
        self.problems = problems


def template_csv(kind: str) -> str:
    t = TEMPLATES[kind]
    df = pd.DataFrame(t["example"], columns=t["required"] + t["optional"])
    return df.to_csv(index=False)


def _date(v, problems, row, col, required=False):
    if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == "":
        if required:
            problems.append(f"Row {row}: '{col}' is required")
        return None
    try:
        return pd.to_datetime(str(v), dayfirst=False).date()
    except Exception:
        problems.append(f"Row {row}: '{col}' value '{v}' is not a date (use YYYY-MM-DD)")
        return None


def _num(v, problems, row, col, required=True):
    if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == "":
        if required:
            problems.append(f"Row {row}: '{col}' is required")
        return None
    try:
        return float(str(v).replace(",", "").replace(" ", ""))
    except Exception:
        problems.append(f"Row {row}: '{col}' value '{v}' is not a number")
        return None


def _ccy(v, problems, row, valid: set[str]):
    c = str(v or "").strip().upper()
    if c not in valid:
        problems.append(f"Row {row}: currency '{v}' is not supported (ECB publishes rates for: {', '.join(sorted(valid))})")
    return c


def _s(v) -> str:
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def import_csv(db: Session, kind: str, content: bytes, valid_ccys: set[str], replace: bool = False) -> dict:
    if kind not in TEMPLATES:
        raise ImportError_([f"Unknown dataset '{kind}'"])
    try:
        df = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False)
    except Exception as exc:
        raise ImportError_([f"Could not read the file as CSV: {exc}"])
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    t = TEMPLATES[kind]
    missing = [c for c in t["required"] if c not in df.columns]
    if missing:
        raise ImportError_([f"Missing column(s): {', '.join(missing)}. Download the template to see the expected format."])
    if df.empty:
        raise ImportError_(["The file has no data rows."])

    problems: list[str] = []
    objs = []
    rows = df.to_dict("records")
    if kind == "exposures":
        for i, r in enumerate(rows, start=2):
            cat = _s(r.get("category")).lower()
            if cat not in CATEGORIES:
                problems.append(f"Row {i}: category '{cat}' must be one of {', '.join(sorted(CATEGORIES))}")
            objs.append(Exposure(currency=_ccy(r["currency"], problems, i, valid_ccys), amount=_num(r["amount"], problems, i, "amount"),
                                 category=cat, due_date=_date(r.get("due_date"), problems, i, "due_date"),
                                 description=_s(r.get("description")), source="user"))
        model = Exposure
    elif kind == "hedges":
        for i, r in enumerate(rows, start=2):
            objs.append(Hedge(currency=_ccy(r["currency"], problems, i, valid_ccys), amount=_num(r["amount"], problems, i, "amount"),
                              contract_rate=_num(r.get("contract_rate"), problems, i, "contract_rate", required=False),
                              maturity=_date(r.get("maturity"), problems, i, "maturity"),
                              counterparty=_s(r.get("counterparty")), source="user"))
        model = Hedge
    elif kind == "suppliers":
        for i, r in enumerate(rows, start=2):
            if not _s(r.get("name")):
                problems.append(f"Row {i}: 'name' is required")
            objs.append(Supplier(name=_s(r.get("name")), country=_s(r.get("country")), bank_account=_s(r.get("bank_account")),
                                 bank_account_changed_on=_date(r.get("bank_account_changed_on"), problems, i, "bank_account_changed_on"),
                                 onboarded_on=_date(r.get("onboarded_on"), problems, i, "onboarded_on"), source="user"))
        model = Supplier
    elif kind == "payments":
        existing = {s.name.lower(): s for s in db.query(Supplier).all()}
        new_sups: dict[str, Supplier] = {}
        pending = []
        for i, r in enumerate(rows, start=2):
            name = _s(r.get("supplier"))
            if not name:
                problems.append(f"Row {i}: 'supplier' is required")
            pending.append(dict(name=name, invoice_number=_s(r.get("invoice_number")),
                                invoice_date=_date(r.get("invoice_date"), problems, i, "invoice_date"),
                                payment_date=_date(r.get("payment_date"), problems, i, "payment_date", required=True),
                                amount=_num(r["amount"], problems, i, "amount"),
                                currency=_ccy(r["currency"], problems, i, valid_ccys),
                                paid_to_account=_s(r.get("paid_to_account")), description=_s(r.get("description"))))
        if problems:
            raise ImportError_(problems)
        if replace:
            db.query(Payment).filter(Payment.source == "user").delete()
        for p in pending:
            key = p["name"].lower()
            sup = existing.get(key) or new_sups.get(key)
            if sup is None:
                sup = Supplier(name=p["name"], bank_account=p["paid_to_account"], source="user")
                db.add(sup)
                db.flush()
                new_sups[key] = sup
            db.add(Payment(supplier_id=sup.id, invoice_number=p["invoice_number"], invoice_date=p["invoice_date"],
                           payment_date=p["payment_date"], amount=p["amount"], currency=p["currency"],
                           paid_to_account=p["paid_to_account"], description=p["description"], source="user"))
        db.commit()
        return {"imported": len(pending), "new_suppliers": len(new_sups)}
    elif kind == "bank_accounts":
        for i, r in enumerate(rows, start=2):
            if not _s(r.get("name")):
                problems.append(f"Row {i}: 'name' is required")
            objs.append(BankAccount(name=_s(r.get("name")), bank=_s(r.get("bank")), currency=_ccy(r["currency"], problems, i, valid_ccys),
                                    opening_balance=_num(r["opening_balance"], problems, i, "opening_balance"),
                                    opening_date=_date(r.get("opening_date"), problems, i, "opening_date", required=True),
                                    min_balance=_num(r.get("min_balance"), problems, i, "min_balance", required=False) or 0.0,
                                    source="user"))
        model = BankAccount
    elif kind == "cash_flows":
        accounts = {a.name.lower(): a for a in db.query(BankAccount).all()}
        for i, r in enumerate(rows, start=2):
            acc = accounts.get(_s(r.get("account")).lower())
            if acc is None:
                problems.append(f"Row {i}: account '{_s(r.get('account'))}' not found - import bank accounts first")
            sched = _s(r.get("is_scheduled")).lower() in {"yes", "y", "true", "1"}
            objs.append(CashFlow(account_id=acc.id if acc else None, date=_date(r.get("date"), problems, i, "date", required=True),
                                 amount=_num(r["amount"], problems, i, "amount"), category=_s(r.get("category")).lower() or "other",
                                 description=_s(r.get("description")), is_scheduled=sched, source="user"))
        model = CashFlow
    if problems:
        raise ImportError_(problems)
    if replace:
        db.query(model).filter(model.source == "user").delete()
    db.add_all(objs)
    db.commit()
    return {"imported": len(objs)}


def export_payments_review(records: list[dict]) -> str:
    cols = ["id", "supplier", "invoice_number", "invoice_date", "payment_date", "amount", "currency", "amount_base",
            "paid_to_account", "master_account", "risk_score", "risk_level", "reasons", "review_status", "review_note"]
    df = pd.DataFrame(records)
    if df.empty:
        return ",".join(cols) + "\n"
    df["reasons"] = df["reasons"].map(lambda r: " | ".join(r))
    return df[cols].to_csv(index=False)
