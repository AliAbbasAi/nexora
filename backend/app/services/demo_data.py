"""Synthetic demo company.

IMPORTANT: everything created here is fictional and tagged source="demo". It exists so
the product can be explored before a company loads its own data. The UI shows a
"Demo data" banner whenever any demo record exists, and it can be removed with one
click. Exchange rates are NOT synthetic - they always come from the ECB.

The demo is deliberately small and tells one story: a US company that has just
expanded abroad. A handful of known issues are planted so users can see each feature
find something; they are listed by `planted_issues()` and shown in the app.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np
from sqlalchemy.orm import Session

from ..db import BankAccount, CashFlow, Exposure, Hedge, Payment, Setting, Supplier

COMPANY = {
    "name": "Harborline Home Goods (demo)",
    "story": ("A US home-goods company (reports in USD) that expanded abroad in the last 18 months: "
              "it now sells through new offices in Germany and the UK, runs a factory in Mexico and buys "
              "components from a supplier in China. It earns euros and pounds, pays in Mexican pesos and "
              "Chinese yuan, and wants to know its currency risk, whether its supplier payments are safe "
              "and whether every country office has enough cash."),
    "currencies": ["USD", "EUR", "GBP", "MXN", "CNY"],
}

SUPPLIERS = [
    # name, country, currency, typical amount (in that currency), payments per month
    ("Shenzhen Brightway Components", "China", "CNY", 420_000, 2),
    ("Monterrey Plant Services", "Mexico", "MXN", 380_000, 2),
    ("Guadalajara Textiles", "Mexico", "MXN", 150_000, 2),
    ("Rhein Logistik", "Germany", "EUR", 14_000, 3),
    ("Munich Trade Fairs", "Germany", "EUR", 9_500, 1),
    ("Thames Office Partners", "United Kingdom", "GBP", 4_200, 2),
    ("Clearwater Legal", "United Kingdom", "GBP", 8_000, 1),
    ("Pacific Freight Lines", "United States", "USD", 22_000, 3),
    ("Cedar Packaging", "United States", "USD", 4_500, 4),
    ("Bayside IT Services", "United States", "USD", 3_900, 2),
]

ACCOUNTS = [
    # name, bank, currency, opening balance, minimum balance
    ("US Main Account", "Demo Bank USA", "USD", 3_200_000, 750_000),
    ("Germany Office", "Demo Bank Europe", "EUR", 900_000, 200_000),
    ("UK Office", "Demo Bank Europe", "GBP", 350_000, 80_000),
    ("Mexico Factory", "Demo Bank Mexico", "MXN", 9_000_000, 3_500_000),
]

FX_ITEMS = [
    # currency, amount (signed), category, days until due, description
    ("EUR", 1_150_000, "receivable", 45, "Invoices to German retail customers"),
    ("GBP", 380_000, "receivable", 30, "Invoices to UK retail customers"),
    ("CNY", -5_800_000, "payable", 60, "Component order from Shenzhen Brightway"),
    ("MXN", -8_500_000, "payable", 40, "Mexico factory running costs"),
    ("EUR", 700_000, "forecast_receipt", 120, "Expected EU sales next quarter"),
    ("MXN", -4_000_000, "forecast_payment", 90, "Mexico factory payroll next quarter"),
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
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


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
    clear_demo(db)
    rng = np.random.default_rng(seed)
    today = date.today()
    _PLANTED.clear()

    # ------------------------------------------------------------ foreign-currency items and one hedge
    for c, amt, cat, days, desc in FX_ITEMS:
        db.add(Exposure(currency=c, amount=amt, category=cat, due_date=today + timedelta(days=days),
                        description=desc, source="demo"))
    db.add(Hedge(currency="EUR", amount=-500_000, maturity=today + timedelta(days=60),
                 counterparty="Demo Bank Europe", source="demo"))

    # ------------------------------------------------------------ suppliers and 6 months of payments
    start = today - timedelta(days=182)
    sups: dict[str, tuple[Supplier, str, float]] = {}
    for i, (name, country, ccy, typical, per_month) in enumerate(SUPPLIERS):
        s = Supplier(name=name, country=country, bank_account=f"DEMO-ACCT-{100 + i:04d}",
                     onboarded_on=start - timedelta(days=int(rng.integers(120, 700))), source="demo")
        db.add(s)
        sups[name] = (s, ccy, typical)
    db.flush()

    by_sup: dict[str, list[Payment]] = {}
    for name, (s, ccy, typical) in sups.items():
        per_month = next(p for n, _, _, _, p in SUPPLIERS if n == name)
        n = max(2, int(round(per_month * 6)))
        days = np.sort(rng.choice(range(0, 175), size=n, replace=False))
        for k, d in enumerate(days):
            pay = _bday(start + timedelta(days=int(d)))
            if pay > today:
                continue
            p = Payment(supplier_id=s.id, invoice_number=f"{''.join(w[0] for w in name.split()[:2])}-{2001 + k}",
                        invoice_date=pay - timedelta(days=int(rng.integers(14, 40))), payment_date=pay,
                        amount=float(np.round(typical * rng.lognormal(0, 0.22), 2)), currency=ccy,
                        paid_to_account=s.bank_account, description="Goods and services", source="demo")
            db.add(p)
            by_sup.setdefault(name, []).append(p)
    db.flush()

    # 1. The same invoice paid twice (the second time typed slightly differently)
    p = by_sup["Rhein Logistik"][-3]
    db.add(Payment(supplier_id=p.supplier_id, invoice_number=p.invoice_number.replace("-", " "),
                   invoice_date=p.invoice_date, payment_date=_bday(p.payment_date + timedelta(days=9)),
                   amount=p.amount, currency=p.currency, paid_to_account=p.paid_to_account,
                   description=p.description, source="demo"))
    _PLANTED.append(f"Rhein Logistik: invoice {p.invoice_number} paid twice, the second time typed as "
                    f"\"{p.invoice_number.replace('-', ' ')}\"")

    # 2. Bank details changed, then an unusually large payment (classic invoice fraud pattern)
    s, ccy, typical = sups["Pacific Freight Lines"]
    s.bank_account = "DEMO-ACCT-9911"
    s.bank_account_changed_on = today - timedelta(days=12)
    for old in by_sup["Pacific Freight Lines"]:
        if old.payment_date >= s.bank_account_changed_on:
            old.paid_to_account = "DEMO-ACCT-9911"
    db.add(Payment(supplier_id=s.id, invoice_number="PF-2990", invoice_date=today - timedelta(days=14),
                   payment_date=_bday(today - timedelta(days=6)), amount=round(typical * 3.4, 2), currency=ccy,
                   paid_to_account="DEMO-ACCT-9911", description="Urgent invoice - new bank details", source="demo"))
    _PLANTED.append("Pacific Freight Lines: bank details changed 12 days ago, then a payment about 3x the usual size")

    # 3. Money sent to an account that is not on the supplier record
    p = by_sup["Cedar Packaging"][-2]
    p.paid_to_account = "DEMO-ACCT-7777"
    _PLANTED.append(f"Cedar Packaging: invoice {p.invoice_number} sent to a bank account not on the supplier record")

    # 4. One bill split into three payments just under the 10,000 USD approval limit
    s, ccy, _ = sups["Bayside IT Services"]
    d0 = _bday(today - timedelta(days=30))
    for j, amt in enumerate((9_400.0, 9_150.0, 9_700.0)):
        db.add(Payment(supplier_id=s.id, invoice_number=f"BI-31{j}", invoice_date=d0 - timedelta(days=15),
                       payment_date=d0 + timedelta(days=j), amount=amt, currency=ccy,
                       paid_to_account=s.bank_account, description="IT project", source="demo"))
    _PLANTED.append("Bayside IT Services: three payments in three days, each just under the 10,000 USD approval limit")

    # 5. A brand-new supplier paid a large round amount on a Saturday
    ns = Supplier(name="Apex Advisory Partners", country="Unknown", bank_account="DEMO-ACCT-5150",
                  onboarded_on=today - timedelta(days=9), source="demo")
    db.add(ns)
    db.flush()
    sat = today - timedelta(days=3)
    while sat.weekday() != 5:
        sat -= timedelta(days=1)
    db.add(Payment(supplier_id=ns.id, invoice_number="APX-001", invoice_date=today - timedelta(days=8),
                   payment_date=sat, amount=25_000.0, currency="EUR", paid_to_account="DEMO-ACCT-5150",
                   description="Advisory retainer", source="demo"))
    _PLANTED.append("Apex Advisory Partners: set up 9 days ago and paid a round 25,000 EUR on a Saturday")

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
                                    category="customer_receipts", description="Customer receipts", source="demo"))
                if rng.random() < 0.85:
                    db.add(CashFlow(account_id=a.id, date=d, amount=-round(scale * 0.82 * rng.lognormal(0, 0.5), 2),
                                    category="supplier_payments", description="Supplier payments", source="demo"))
            if d.day == 25:
                db.add(CashFlow(account_id=a.id, date=d, amount=-round(scale * 2.5 * (1 + 0.02 * rng.standard_normal()), 2),
                                category="payroll", description="Monthly payroll", is_scheduled=future, source="demo"))
            if d.day == 15 and d.month in (1, 4, 7, 10):
                db.add(CashFlow(account_id=a.id, date=d, amount=-round(scale * 3, 2), category="tax",
                                description="Quarterly tax payment", is_scheduled=future, source="demo"))
        if ccy == "MXN":
            db.add(CashFlow(account_id=a.id, date=_bday(today + timedelta(days=35)), amount=-7_500_000, category="capex",
                            description="New factory equipment (contracted)", is_scheduled=True, source="demo"))
        if ccy == "USD":
            db.add(CashFlow(account_id=a.id, date=_bday(today + timedelta(days=60)), amount=-400_000,
                            category="debt_service", description="Bank loan repayment", is_scheduled=True, source="demo"))
    _PLANTED.append("Mexico Factory account: a contracted equipment payment takes it below its minimum balance")

    _save_planted(db)
    db.commit()
    return {"company": COMPANY["name"], "suppliers": len(SUPPLIERS) + 1,
            "payments": db.query(Payment).filter(Payment.source == "demo").count(),
            "accounts": len(ACCOUNTS), "fx_items": len(FX_ITEMS) + 1, "planted_issues": planted_issues()}
