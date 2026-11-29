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
        "optional": ["invoice_number", "invoice_date", "paid_to_account", "supplier_bank_account", "supplier_country", "description"],
        "help": "One row per payment you made to a supplier. New supplier names are added automatically.",
        "example": [["Multan Cotton Ginners", "2026-10-03", 9150000.00, "PKR", "MC-2041", "2026-09-15", "PK36-0001", "PK36-0001", "Multan, Pakistan", "Raw cotton"],
                    ["Karachi Port Forwarders", "2026-10-07", 14250.50, "USD", "KP-0117", "2026-09-20", "PK12-0042", "PK12-0042", "Karachi, Pakistan", "Sea freight"],
                    ["Ningbo Dye Chemicals", "2026-10-10", 182000.00, "CNY", "ND-0310", "2026-09-25", "CN55-0300", "CN55-0300", "Ningbo, China", "Reactive dyes"]],
    },
    "fx_items": {
        "title": "Foreign-currency items",
        "required": ["currency", "amount", "type"],
        "optional": ["due_date", "description"],
        "help": "Money you will receive or pay in a foreign currency, plus any hedges you have booked. Amounts are always positive.",
        "example": [["USD", 1400000, "receivable", "2027-01-15", "Invoices to US buyers"],
                    ["CNY", 2400000, "payable", "2027-01-10", "Dye chemicals from China"],
                    ["USD", 500000, "hedge_sell", "2027-01-15", "Forward sale with our bank"]],
    },
    "bank_accounts": {
        "title": "Bank accounts",
        "required": ["name", "currency", "opening_balance", "opening_date"],
        "optional": ["bank", "min_balance"],
        "help": "One row per bank account: its balance on a start date and the lowest balance you are comfortable with.",
        "example": [["PKR Operating Account", "PKR", 180000000, "2026-06-01", "Your Bank Faisalabad", 60000000],
                    ["USD Export Proceeds", "USD", 900000, "2026-06-01", "Your Bank Karachi", 150000],
                    ["EUR Export Account", "EUR", 300000, "2026-06-01", "Your Bank Karachi", 50000]],
    },
    "cash_flows": {
        "title": "Cash flows",
        "required": ["account", "date", "amount"],
        "optional": ["category", "description", "is_scheduled"],
        "help": "Money in and out of each bank account (from your bank statement), plus big payments you already know are coming.",
        "example": [["PKR Operating Account", "2026-11-03", 6500000, "customer_receipts", "Buyer payments", "no"],
                    ["PKR Operating Account", "2026-11-04", -2400000, "supplier_payments", "Supplier invoices", "no"],
                    ["PKR Operating Account", "2026-12-01", -11000000, "payroll", "December salaries", "yes"]],
    },
}

CATEGORIES = {"receivable", "payable", "forecast_receipt", "forecast_payment", "other"}

# fx_items "type" -> (table, category or None, sign)
FX_TYPES = {
    "receivable": ("exposure", "receivable", 1),
    "payable": ("exposure", "payable", -1),
    "expected_receipt": ("exposure", "forecast_receipt", 1),
    "expected_payment": ("exposure", "forecast_payment", -1),
    "hedge_sell": ("hedge", None, -1),
    "hedge_buy": ("hedge", None, 1),
}

# The four files the app asks for, explained in plain words (order = recommended upload order)
GUIDED_FILES = [
    {"kind": "bank_accounts", "step": 1, "feeds": "Cash outlook",
     "where": "Online banking or your treasury spreadsheet",
     "columns": {"name": "A short name for the account, used again in the cash-flows file",
                 "currency": "Three-letter code, e.g. PKR, USD, EUR, GBP",
                 "opening_balance": "The balance on the start date",
                 "opening_date": "The start date, YYYY-MM-DD",
                 "bank": "Optional: bank name",
                 "min_balance": "Optional: the lowest balance you want to keep; Jules Intel warns before it is crossed"}},
    {"kind": "cash_flows", "step": 2, "feeds": "Cash outlook",
     "where": "Bank statement export (CSV) for each account",
     "columns": {"account": "Must match a name in the bank-accounts file",
                 "date": "YYYY-MM-DD",
                 "amount": "Positive = money in, negative = money out",
                 "category": "Optional: customer_receipts, supplier_payments, payroll, tax or other",
                 "description": "Optional: free text",
                 "is_scheduled": "yes for a known future payment (payroll, tax, a contract); no for past movements"}},
    {"kind": "payments", "step": 3, "feeds": "Payment checks",
     "where": "Your accounting system's payment or supplier-ledger report",
     "columns": {"supplier": "Supplier name",
                 "payment_date": "YYYY-MM-DD",
                 "amount": "Amount paid, in the payment currency",
                 "currency": "Three-letter code",
                 "invoice_number": "Optional but important: used to find duplicate payments",
                 "invoice_date": "Optional",
                 "paid_to_account": "Optional but important: the bank account the money actually went to",
                 "supplier_bank_account": "Optional: the approved account on your supplier record; a mismatch is flagged",
                 "supplier_country": "Optional",
                 "description": "Optional: free text"}},
    {"kind": "fx_items", "step": 4, "feeds": "Currency risk",
     "where": "Customer invoices and supplier bills in foreign currencies, sales plans, bank hedge confirmations",
     "columns": {"currency": "The foreign currency, e.g. USD",
                 "amount": "Always positive; the type says the direction",
                 "type": "receivable or payable (invoices), expected_receipt or expected_payment (plans), "
                         "hedge_sell or hedge_buy (forward contracts with your bank)",
                 "due_date": "Optional: when the money moves",
                 "description": "Optional: free text"}},
]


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
    elif kind == "fx_items":
        items = []
        for i, r in enumerate(rows, start=2):
            typ = _s(r.get("type")).lower()
            if typ not in FX_TYPES:
                problems.append(f"Row {i}: type '{typ}' must be one of {', '.join(FX_TYPES)}")
            amt = _num(r["amount"], problems, i, "amount")
            items.append((typ, _ccy(r["currency"], problems, i, valid_ccys), abs(amt) if amt is not None else None,
                          _date(r.get("due_date"), problems, i, "due_date"), _s(r.get("description"))))
        if problems:
            raise ImportError_(problems)
        if replace:
            db.query(Exposure).filter(Exposure.source == "user").delete()
            db.query(Hedge).filter(Hedge.source == "user").delete()
        for typ, ccy, amt, due, desc in items:
            table, cat, sign = FX_TYPES[typ]
            if table == "exposure":
                db.add(Exposure(currency=ccy, amount=sign * amt, category=cat, due_date=due, description=desc, source="user"))
            else:
                db.add(Hedge(currency=ccy, amount=sign * amt, maturity=due, counterparty=desc, source="user"))
        db.commit()
        return {"imported": len(items)}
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
                                master=_s(r.get("supplier_bank_account")), country=_s(r.get("supplier_country")),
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
                sup = Supplier(name=p["name"], bank_account=p["master"] or p["paid_to_account"],
                               country=p["country"], source="user")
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


def sample_csv(db: Session, kind: str) -> str:
    """The demo company's records in exactly the upload format, so users can open a real example."""
    cols = TEMPLATES[kind]["required"] + TEMPLATES[kind]["optional"]
    rows: list[list] = []
    if kind == "bank_accounts":
        for a in db.query(BankAccount).filter(BankAccount.source == "demo"):
            rows.append([a.name, a.currency, a.opening_balance, a.opening_date.isoformat(), a.bank, a.min_balance])
    elif kind == "cash_flows":
        q = db.query(CashFlow, BankAccount).join(BankAccount).filter(CashFlow.source == "demo").order_by(CashFlow.date)
        for f, a in q:
            rows.append([a.name, f.date.isoformat(), round(f.amount, 2), f.category, f.description,
                         "yes" if f.is_scheduled else "no"])
    elif kind == "payments":
        q = db.query(Payment, Supplier).join(Supplier).filter(Payment.source == "demo").order_by(Payment.payment_date)
        for p, s in q:
            rows.append([s.name, p.payment_date.isoformat(), round(p.amount, 2), p.currency, p.invoice_number,
                         p.invoice_date.isoformat() if p.invoice_date else "", p.paid_to_account, s.bank_account,
                         s.country, p.description])
    elif kind == "fx_items":
        names = {v[1]: k for k, v in FX_TYPES.items() if v[0] == "exposure"}
        for e in db.query(Exposure).filter(Exposure.source == "demo"):
            rows.append([e.currency, abs(e.amount), names.get(e.category, "receivable"),
                         e.due_date.isoformat() if e.due_date else "", e.description])
        for h in db.query(Hedge).filter(Hedge.source == "demo"):
            rows.append([h.currency, abs(h.amount), "hedge_sell" if h.amount < 0 else "hedge_buy",
                         h.maturity.isoformat() if h.maturity else "", h.counterparty])
    else:
        raise KeyError(kind)
    return pd.DataFrame(rows, columns=cols).to_csv(index=False)
