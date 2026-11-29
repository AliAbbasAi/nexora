"""Synthetic demo company.

IMPORTANT: everything created here is fictional and tagged source="demo". It exists so
the product can be explored before a company loads its own data. The UI shows a
"Demo data" banner whenever any demo record exists, and it can be removed with one
click. Exchange rates are NOT synthetic: ECB rates, plus the labelled second source
for the Pakistani rupee.

The demo tells one story: a Pakistani home-textile exporter. A handful of known issues
are planted so users can see each feature find something; they are listed by
`planted_issues()` and shown in the app.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np
from sqlalchemy.orm import Session

from ..db import BankAccount, CashFlow, Exposure, Hedge, Payment, Setting, Supplier

COMPANY = {
    "name": "Indus Loom Textiles (demo)",
    "story": ("A family-owned home-textile exporter in Faisalabad, Punjab, with an export office in Karachi. "
              "It buys cotton, packaging, dyeing and power locally in Pakistani rupees, imports dye chemicals "
              "from China and looms from Germany, and sells bed linen and towels to buyers in the US, UK and "
              "Europe, invoicing in dollars, pounds and euros. It reports in rupees (PKR) and wants to know how "
              "much currency moves could cost, whether its supplier payments are safe, and whether each bank "
              "account has enough cash."),
    "currencies": ["PKR", "USD", "EUR", "GBP", "CNY"],
    "home_currency": "PKR",
    "approval_limit": 3_000_000,
}

SUPPLIERS = [
    # name, city/country, currency, typical amount (in that currency), payments per month
    ("Multan Cotton Ginners", "Multan, Pakistan", "PKR", 9_000_000, 2),
    ("Lahore Packaging Works", "Lahore, Pakistan", "PKR", 1_200_000, 3),
    ("Faisalabad Dyeing Services", "Faisalabad, Pakistan", "PKR", 1_300_000, 3),
    ("Sialkot Trims and Labels", "Sialkot, Pakistan", "PKR", 650_000, 2),
    ("Punjab Power Supply", "Faisalabad, Pakistan", "PKR", 3_400_000, 1),
    ("Karachi Port Forwarders", "Karachi, Pakistan", "USD", 14_000, 3),
    ("Ningbo Dye Chemicals", "Ningbo, China", "CNY", 180_000, 2),
    ("Stuttgart Loom Machinery", "Stuttgart, Germany", "EUR", 40_000, 1),
    ("Thames Design Studio", "London, UK", "GBP", 5_500, 1),
]

ACCOUNTS = [
    # name, bank, currency, opening balance, minimum balance
    ("PKR Operating Account", "Demo Bank Faisalabad", "PKR", 180_000_000, 60_000_000),
    ("USD Export Proceeds", "Demo Bank Karachi", "USD", 900_000, 150_000),
    ("EUR Export Account", "Demo Bank Karachi", "EUR", 300_000, 50_000),
    ("GBP Export Account", "Demo Bank Karachi", "GBP", 200_000, 40_000),
]

FX_ITEMS = [
    # currency, amount (signed), category, days until due, description
    ("USD", 1_400_000, "receivable", 45, "Invoices to US home-goods buyers"),
    ("GBP", 450_000, "receivable", 30, "Invoices to UK retail buyers"),
    ("EUR", 900_000, "receivable", 60, "Invoices to European buyers"),
    ("CNY", -2_400_000, "payable", 40, "Dye chemicals from Ningbo"),
    ("EUR", -300_000, "payable", 75, "Loom instalment, Stuttgart"),
    ("USD", 2_000_000, "forecast_receipt", 110, "Confirmed export orders, next quarter"),
]

_PLANTED: list[str] = []


def company() -> dict:
    return dict(COMPANY)


def planted_issues(db: Session | None = None) -> list[str]:
    if db is not None:
        row = db.get(Setting, "demo_planted")
        return json.loads(row.value) if row else []
    return list(_PLANTED)


def _save_planted(db: Session) -> None:
    row = db.get(Setting, "demo_planted")
    if row is None:
        db.add(Setting(key="demo_planted", value=json.dumps(_PLANTED)))
    else:
        row.value = json.dumps(_PLANTED)


def _bday(d: date) -> date:
    while d.weekday() >= 5:  # Saturday and Sunday are the weekend in Pakistan too
        d += timedelta(days=1)
    return d


def _initials(name: str) -> str:
    return "".join(w[0] for w in name.split()[:2]).upper()


def clear_demo(db: Session) -> None:
    db.query(Payment).filter(Payment.source == "demo").delete()
    db.query(Supplier).filter(Supplier.source == "demo").delete()
    db.query(CashFlow).filter(CashFlow.source == "demo").delete()
    db.query(BankAccount).filter(BankAccount.source == "demo").delete()
    db.query(Exposure).filter(Exposure.source == "demo").delete()
    db.query(Hedge).filter(Hedge.source == "demo").delete()
    db.query(Setting).filter(Setting.key == "demo_planted").delete()
    db.commit()
    _PLANTED.clear()


def load_demo(db: Session, seed: int = 2026) -> dict:
    from ..settings import update_settings
    clear_demo(db)
    rng = np.random.default_rng(seed)
    today = date.today()
    _PLANTED.clear()
    # The demo company reports in rupees with a rupee approval limit
    update_settings(db, {"base_currency": COMPANY["home_currency"], "approval_threshold": COMPANY["approval_limit"],
                         "liquidity_buffer": 0})

    # ------------------------------------------------------------ foreign-currency items and one hedge
    for c, amt, cat, days, desc in FX_ITEMS:
        db.add(Exposure(currency=c, amount=amt, category=cat, due_date=today + timedelta(days=days),
                        description=desc, source="demo"))
    db.add(Hedge(currency="USD", amount=-500_000, maturity=today + timedelta(days=45),
                 counterparty="Forward sale with Demo Bank Karachi", source="demo"))

    # ------------------------------------------------------------ suppliers and 6 months of payments
    start = today - timedelta(days=182)
    sups: dict[str, tuple[Supplier, str, float]] = {}
    for i, (name, place, ccy, typical, per_month) in enumerate(SUPPLIERS):
        s = Supplier(name=name, country=place, bank_account=f"DEMO-IBAN-{1100 + i:04d}",
                     onboarded_on=start - timedelta(days=int(rng.integers(120, 900))), source="demo")
        db.add(s)
        sups[name] = (s, ccy, typical)
    db.flush()

    by_sup: dict[str, list[Payment]] = {}
    for name, place, ccy, typical, per_month in SUPPLIERS:
        s = sups[name][0]
        n = max(2, int(round(per_month * 6)))
        days = np.sort(rng.choice(range(0, 175), size=n, replace=False))
        for k, d in enumerate(days):
            pay = _bday(start + timedelta(days=int(d)))
            if pay > today:
                continue
            p = Payment(supplier_id=s.id, invoice_number=f"{_initials(name)}-{2001 + k}",
                        invoice_date=pay - timedelta(days=int(rng.integers(14, 40))), payment_date=pay,
                        amount=float(np.round(typical * rng.lognormal(0, 0.22), 2)), currency=ccy,
                        paid_to_account=s.bank_account, description="Goods and services", source="demo")
            db.add(p)
            by_sup.setdefault(name, []).append(p)
    db.flush()

    # 1. The same invoice paid twice (the second time typed slightly differently)
    p = by_sup["Lahore Packaging Works"][-3]
    db.add(Payment(supplier_id=p.supplier_id, invoice_number=p.invoice_number.replace("-", " "),
                   invoice_date=p.invoice_date, payment_date=_bday(p.payment_date + timedelta(days=9)),
                   amount=p.amount, currency=p.currency, paid_to_account=p.paid_to_account,
                   description=p.description, source="demo"))
    _PLANTED.append(f"Lahore Packaging Works: invoice {p.invoice_number} paid twice, the second time typed as "
                    f"\"{p.invoice_number.replace('-', ' ')}\"")

    # 2. Bank details changed, then an unusually large payment (classic invoice fraud pattern)
    s, ccy, typical = sups["Karachi Port Forwarders"]
    s.bank_account = "DEMO-IBAN-9911"
    s.bank_account_changed_on = today - timedelta(days=12)
    for old in by_sup["Karachi Port Forwarders"]:
        if old.payment_date >= s.bank_account_changed_on:
            old.paid_to_account = "DEMO-IBAN-9911"
    db.add(Payment(supplier_id=s.id, invoice_number="KP-2990", invoice_date=today - timedelta(days=14),
                   payment_date=_bday(today - timedelta(days=6)), amount=round(typical * 3.4, 2), currency=ccy,
                   paid_to_account="DEMO-IBAN-9911", description="Urgent invoice - new bank details", source="demo"))
    _PLANTED.append("Karachi Port Forwarders: bank details changed 12 days ago, then a payment about 3x the usual size")

    # 3. Money sent to an account that is not on the supplier record
    p = by_sup["Faisalabad Dyeing Services"][-2]
    p.paid_to_account = "DEMO-IBAN-7777"
    _PLANTED.append(f"Faisalabad Dyeing Services: invoice {p.invoice_number} sent to a bank account not on the supplier record")

    # 4. One bill split into three payments just under the 3,000,000 PKR approval limit
    s, ccy, _ = sups["Sialkot Trims and Labels"]
    d0 = _bday(today - timedelta(days=30))
    for j, amt in enumerate((2_850_000.0, 2_760_000.0, 2_920_000.0)):
        db.add(Payment(supplier_id=s.id, invoice_number=f"ST-31{j}", invoice_date=d0 - timedelta(days=15),
                       payment_date=d0 + timedelta(days=j), amount=amt, currency=ccy,
                       paid_to_account=s.bank_account, description="Labels for winter order", source="demo"))
    _PLANTED.append("Sialkot Trims and Labels: three payments in three days, each just under the 3,000,000 PKR approval limit")

    # 5. A brand-new supplier paid a large round amount on a Saturday
    ns = Supplier(name="Crescent Trade Advisors", country="Unknown", bank_account="DEMO-IBAN-5150",
                  onboarded_on=today - timedelta(days=9), source="demo")
    db.add(ns)
    db.flush()
    sat = today - timedelta(days=3)
    while sat.weekday() != 5:
        sat -= timedelta(days=1)
    db.add(Payment(supplier_id=ns.id, invoice_number="CTA-001", invoice_date=today - timedelta(days=8),
                   payment_date=sat, amount=7_500_000.0, currency="PKR", paid_to_account="DEMO-IBAN-5150",
                   description="Export consulting retainer", source="demo"))
    _PLANTED.append("Crescent Trade Advisors: set up 9 days ago and paid a round 7,500,000 PKR on a Saturday")

    # ------------------------------------------------------------ bank accounts and cash flows
    hist_days = 182
    open_date = today - timedelta(days=hist_days)
    for name, bank, ccy, opening, minimum in ACCOUNTS:
        a = BankAccount(name=name, bank=bank, currency=ccy, opening_balance=opening, opening_date=open_date,
                        min_balance=minimum, source="demo")
        db.add(a)
        db.flush()
        scale = opening / 40
        for k in range(hist_days + 92):
            d = open_date + timedelta(days=k)
            future = d > today
            if d.weekday() < 5 and not future:
                if rng.random() < 0.9:
                    db.add(CashFlow(account_id=a.id, date=d, amount=round(scale * rng.lognormal(0, 0.45), 2),
                                    category="customer_receipts", description="Buyer payments", source="demo"))
                if rng.random() < 0.85:
                    db.add(CashFlow(account_id=a.id, date=d, amount=-round(scale * 0.82 * rng.lognormal(0, 0.5), 2),
                                    category="supplier_payments", description="Supplier payments", source="demo"))
            if ccy == "PKR" and d.day == 1:
                db.add(CashFlow(account_id=a.id, date=d, amount=-round(scale * 2.5 * (1 + 0.02 * rng.standard_normal()), 2),
                                category="payroll", description="Monthly salaries and wages", is_scheduled=future, source="demo"))
            if ccy == "PKR" and d.day == 15 and d.month in (1, 4, 7, 10):
                db.add(CashFlow(account_id=a.id, date=d, amount=-round(scale * 3, 2), category="tax",
                                description="Quarterly advance tax", is_scheduled=future, source="demo"))
        if ccy == "PKR":
            db.add(CashFlow(account_id=a.id, date=_bday(today + timedelta(days=35)), amount=-140_000_000, category="capex",
                            description="Cotton crop advance purchase (contracted)", is_scheduled=True, source="demo"))
        if ccy == "USD":
            db.add(CashFlow(account_id=a.id, date=_bday(today + timedelta(days=60)), amount=-250_000,
                            category="debt_service", description="Export finance loan repayment", is_scheduled=True, source="demo"))
    _PLANTED.append("PKR Operating Account: a contracted cotton purchase takes it below its minimum balance")

    _save_planted(db)
    db.commit()
    return {"company": COMPANY["name"], "suppliers": len(SUPPLIERS) + 1,
            "payments": db.query(Payment).filter(Payment.source == "demo").count(),
            "accounts": len(ACCOUNTS), "fx_items": len(FX_ITEMS) + 1, "planted_issues": planted_issues()}
