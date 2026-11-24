"""Synthetic demo dataset.

IMPORTANT: everything created here is fictional and tagged source="demo". It exists so
the product can be explored before a company loads its own data. The UI shows a
"Demo data" banner whenever any demo record exists, and it can be removed with one
click. Exchange rates are NOT synthetic - they always come from the ECB.

A handful of known issues (duplicate invoices, bank-detail changes, split payments...)
are deliberately planted so reviewers can see the detection features work. The list of
planted issues is returned by `planted_issues()` and shown on the Data page.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
from sqlalchemy.orm import Session

import json

from ..db import BankAccount, CashFlow, Exposure, Hedge, Payment, Setting, Supplier

SUPPLIER_SPECS = [
    # name, country, currency, typical amount, payments per month
    ("Brightfield Logistics", "United States", "USD", 18000, 3), ("Kestrel Components", "Germany", "EUR", 42000, 2),
    ("Halden Packaging", "United Kingdom", "GBP", 9500, 4), ("Sora Precision Works", "Japan", "JPY", 3_800_000, 1),
    ("Linqiao Electronics", "China", "CNY", 260000, 2), ("Mesa Verde Plastics", "Mexico", "MXN", 310000, 2),
    ("Arvind Software Services", "India", "INR", 2_400_000, 1), ("Orchard Office Supplies", "United States", "USD", 1800, 6),
    ("Trellis Facilities", "United States", "USD", 7200, 2), ("Northcape Freight", "Norway", "EUR", 15500, 3),
    ("Bellmont Legal", "United Kingdom", "GBP", 22000, 1), ("Pioneer Steelworks", "United States", "USD", 64000, 1),
    ("Vantor Cloud Hosting", "Ireland", "EUR", 11800, 1), ("Riverstone Marketing", "United States", "USD", 8600, 2),
    ("Caldera Chemicals", "Germany", "EUR", 27500, 2), ("Quillon Translation", "Canada", "CAD", 3100, 2),
    ("Tamsin Recruitment", "United Kingdom", "GBP", 14000, 1), ("Yarrow Energy", "United States", "USD", 21000, 1),
    ("Delmare Textiles", "Brazil", "BRL", 95000, 1), ("Granite Peak Security", "United States", "USD", 5400, 2),
    ("Ostrava Machining", "Czech Republic", "EUR", 33000, 1), ("Seabright Insurance Brokers", "United States", "USD", 48000, 0.34),
    ("Kowhai Analytics", "Australia", "AUD", 12500, 1), ("Lumen Print House", "United States", "USD", 2600, 3),
]

DEMO_ACCOUNTS = [
    # name, bank, currency, opening balance, min balance
    ("US Operating", "Demo Bank North America", "USD", 5_200_000, 1_000_000),
    ("Euro Collections", "Demo Bank Europe", "EUR", 1_900_000, 400_000),
    ("UK Operating", "Demo Bank Europe", "GBP", 640_000, 250_000),
    ("Japan Subsidiary", "Demo Bank Asia", "JPY", 140_000_000, 30_000_000),
    ("Mexico Subsidiary", "Demo Bank Americas", "MXN", 21_000_000, 5_000_000),
    ("India Development Centre", "Demo Bank Asia", "INR", 72_000_000, 20_000_000),
]

_PLANTED: list[str] = []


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


def _acct(i: int) -> str:
    return f"DEMO-ACCT-{i:04d}"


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

    # ------------------------------------------------------------ FX exposures & hedges
    exposures = [
        ("EUR", 2_450_000, "receivable", 45, "EU customer invoices outstanding"),
        ("EUR", -880_000, "payable", 30, "EU supplier invoices"),
        ("GBP", 610_000, "receivable", 30, "UK customer invoices"),
        ("GBP", -240_000, "payable", 20, "UK supplier invoices"),
        ("JPY", -185_000_000, "payable", 60, "Components from Japan"),
        ("CNY", -9_400_000, "payable", 75, "Electronics sourcing"),
        ("MXN", 14_800_000, "receivable", 40, "Mexico distributor sales"),
        ("INR", -42_000_000, "payable", 30, "India development centre costs"),
        ("BRL", 2_900_000, "receivable", 90, "Brazil customer contract"),
        ("CAD", 1_250_000, "forecast_receipt", 120, "Expected Canadian sales next quarter"),
        ("EUR", 1_600_000, "forecast_receipt", 150, "Expected EU sales next quarter"),
        ("AUD", -520_000, "forecast_payment", 100, "Planned Australia analytics contract"),
    ]
    for c, amt, cat, days, desc in exposures:
        db.add(Exposure(currency=c, amount=amt, category=cat, due_date=today + timedelta(days=days),
                        description=desc, source="demo"))
    db.add(Hedge(currency="EUR", amount=-1_000_000, maturity=today + timedelta(days=60),
                 counterparty="Demo Bank Europe", source="demo"))
    db.add(Hedge(currency="JPY", amount=60_000_000, maturity=today + timedelta(days=45),
                 counterparty="Demo Bank Asia", source="demo"))

    # ------------------------------------------------------------ suppliers & payments
    start = today - timedelta(days=365)
    suppliers = []
    for i, (name, country, ccy, typical, per_month) in enumerate(SUPPLIER_SPECS):
        s = Supplier(name=name, country=country, bank_account=_acct(100 + i),
                     onboarded_on=start - timedelta(days=int(rng.integers(200, 1500))), source="demo")
        db.add(s)
        suppliers.append((s, ccy, typical, per_month))
    db.flush()

    payments: list[Payment] = []
    for s, ccy, typical, per_month in suppliers:
        n = max(1, int(round(per_month * 12 + rng.normal(0, 1))))
        days = np.sort(rng.choice(range(0, 360), size=min(n, 300), replace=False))
        for k, d in enumerate(days):
            pay = _bday(start + timedelta(days=int(d)))
            if pay > today:
                continue
            amt = float(np.round(typical * rng.lognormal(0, 0.25), 2))
            inv = pay - timedelta(days=int(rng.integers(14, 46)))
            p = Payment(supplier_id=s.id, invoice_number=f"INV-{s.id:03d}-{1000 + k}", invoice_date=inv,
                        payment_date=pay, amount=amt, currency=ccy, paid_to_account=s.bank_account,
                        description="Goods and services", source="demo")
            db.add(p)
            payments.append(p)
    db.flush()

    by_sup = {}
    for p in payments:
        by_sup.setdefault(p.supplier_id, []).append(p)
    sup = {s.id: (s, ccy) for s, ccy, _, _ in suppliers}

    def clone(p: Payment, **kw) -> Payment:
        q = Payment(supplier_id=p.supplier_id, invoice_number=p.invoice_number, invoice_date=p.invoice_date,
                    payment_date=p.payment_date, amount=p.amount, currency=p.currency,
                    paid_to_account=p.paid_to_account, description=p.description, source="demo")
        for k, v in kw.items():
            setattr(q, k, v)
        db.add(q)
        return q

    # 1. Duplicate invoices (same invoice paid twice, sometimes with reformatted number)
    for idx, fmt in ((1, lambda n: n), (4, lambda n: n.replace("-", "")), (9, lambda n: n.replace("INV-", "INV ")), (14, lambda n: n)):
        p = by_sup[suppliers[idx][0].id][-3]
        clone(p, invoice_number=fmt(p.invoice_number), payment_date=_bday(p.payment_date + timedelta(days=int(rng.integers(6, 20)))))
        _PLANTED.append(f"Duplicate payment of invoice {p.invoice_number} to {sup[p.supplier_id][0].name}")

    # 2. Bank-detail change followed by payments (classic business email compromise pattern)
    s, ccy, typical, _ = suppliers[11]
    s.bank_account = "DEMO-ACCT-9911"
    s.bank_account_changed_on = today - timedelta(days=21)
    for old in by_sup[s.id]:  # payments after the change went to the new account
        if old.payment_date >= s.bank_account_changed_on:
            old.paid_to_account = "DEMO-ACCT-9911"
    p = Payment(supplier_id=s.id, invoice_number=f"INV-{s.id:03d}-2001", invoice_date=today - timedelta(days=25),
                payment_date=_bday(today - timedelta(days=12)), amount=round(typical * 2.6, 2), currency=ccy,
                paid_to_account="DEMO-ACCT-9911", description="Urgent invoice - updated bank details", source="demo")
    db.add(p)
    _PLANTED.append(f"{s.name}: bank details changed 21 days ago, followed by an unusually large payment")

    # 3. Payment to an account that differs from the supplier master record
    s2 = suppliers[2][0]
    p = by_sup[s2.id][-2]
    p.paid_to_account = "DEMO-ACCT-7777"
    _PLANTED.append(f"{s2.name}: payment {p.invoice_number} sent to an account not on the supplier record")

    # 4. Split payments to avoid the approval threshold
    s3, ccy3, _, _ = suppliers[8]
    d0 = _bday(today - timedelta(days=40))
    for j, amt in enumerate((9400.0, 8750.0, 9100.0)):
        db.add(Payment(supplier_id=s3.id, invoice_number=f"INV-{s3.id:03d}-31{j}", invoice_date=d0 - timedelta(days=20),
                       payment_date=d0 + timedelta(days=j), amount=amt, currency=ccy3, paid_to_account=s3.bank_account,
                       description="Facilities work", source="demo"))
    _PLANTED.append(f"{s3.name}: three payments just under the approval threshold within 3 days")

    # 5. Large outliers
    for idx in (7, 23):
        s4, ccy4, typical4, _ = suppliers[idx]
        db.add(Payment(supplier_id=s4.id, invoice_number=f"INV-{s4.id:03d}-4400", invoice_date=today - timedelta(days=60),
                       payment_date=_bday(today - timedelta(days=33)), amount=round(typical4 * 14, 2), currency=ccy4,
                       paid_to_account=s4.bank_account, description="Annual bulk order", source="demo"))
        _PLANTED.append(f"{s4.name}: payment about 14x the supplier's usual amount")

    # 6. New supplier with large round payment on a weekend
    ns = Supplier(name="Zephyr Consulting Group", country="Cyprus", bank_account="DEMO-ACCT-5150",
                  onboarded_on=today - timedelta(days=16), source="demo")
    db.add(ns)
    db.flush()
    wk = today - timedelta(days=8)
    while wk.weekday() != 5:
        wk -= timedelta(days=1)
    db.add(Payment(supplier_id=ns.id, invoice_number="ZCG-001", invoice_date=today - timedelta(days=14), payment_date=wk,
                   amount=48000.0, currency="EUR", paid_to_account="DEMO-ACCT-5150",
                   description="Advisory retainer", source="demo"))
    _PLANTED.append("Zephyr Consulting Group: brand-new supplier paid a large round amount on a Saturday")

    # 7. Same invoice under two supplier records (duplicate vendor master data)
    dup_sup = Supplier(name="Kestrel Components GmbH", country="Germany", bank_account="DEMO-ACCT-0202",
                       onboarded_on=today - timedelta(days=200), source="demo")
    db.add(dup_sup)
    db.flush()
    p = by_sup[suppliers[1][0].id][-6]
    db.add(Payment(supplier_id=dup_sup.id, invoice_number=p.invoice_number, invoice_date=p.invoice_date,
                   payment_date=_bday(p.payment_date + timedelta(days=9)), amount=p.amount, currency=p.currency,
                   paid_to_account="DEMO-ACCT-0202", description=p.description, source="demo"))
    _PLANTED.append("Invoice paid to both 'Kestrel Components' and a second record 'Kestrel Components GmbH'")

    # ------------------------------------------------------------ bank accounts & cash flows
    hist_days = 200
    open_date = today - timedelta(days=hist_days)
    for name, bank, ccy, opening, minimum in DEMO_ACCOUNTS:
        a = BankAccount(name=name, bank=bank, currency=ccy, opening_balance=opening, opening_date=open_date,
                        min_balance=minimum, source="demo")
        db.add(a)
        db.flush()
        scale = opening / 40
        # GBP account is set up to drift down so the forecast shows a minimum-balance breach
        recv_mu = scale * (0.82 if ccy == "GBP" else 1.0)
        pay_mu = scale * 0.82
        payroll = scale * 2.5
        for k in range(hist_days + 92):
            d = open_date + timedelta(days=k)
            future = d > today
            if d.weekday() < 5 and not future:
                if rng.random() < 0.9:
                    db.add(CashFlow(account_id=a.id, date=d, amount=round(recv_mu * rng.lognormal(0, 0.45), 2),
                                    category="customer_receipts", description="Customer receipts", source="demo"))
                if rng.random() < 0.85:
                    db.add(CashFlow(account_id=a.id, date=d, amount=-round(pay_mu * rng.lognormal(0, 0.5), 2),
                                    category="supplier_payments", description="Supplier payments", source="demo"))
                if rng.random() < 0.15:
                    db.add(CashFlow(account_id=a.id, date=d, amount=-round(scale * 0.03 * rng.random(), 2),
                                    category="bank_fees", description="Bank charges", source="demo"))
            if d.day == 25:
                db.add(CashFlow(account_id=a.id, date=d, amount=-round(payroll * (1 + 0.02 * rng.standard_normal()), 2),
                                category="payroll", description="Monthly payroll", is_scheduled=future, source="demo"))
            if d.day == 15 and d.month in (1, 4, 7, 10):
                db.add(CashFlow(account_id=a.id, date=d, amount=-round(scale * 3, 2), category="tax",
                                description="Quarterly tax payment", is_scheduled=future, source="demo"))
        if ccy == "GBP":
            db.add(CashFlow(account_id=a.id, date=_bday(today + timedelta(days=45)), amount=-260_000, category="rent",
                            description="Annual UK office lease (contracted)", is_scheduled=True, source="demo"))
        if ccy == "USD":
            db.add(CashFlow(account_id=a.id, date=_bday(today + timedelta(days=38)), amount=-1_750_000, category="capex",
                            description="Equipment purchase (contracted)", is_scheduled=True, source="demo"))
            db.add(CashFlow(account_id=a.id, date=_bday(today + timedelta(days=70)), amount=-600_000, category="debt_service",
                            description="Term loan repayment", is_scheduled=True, source="demo"))
            db.add(CashFlow(account_id=a.id, date=_bday(today + timedelta(days=55)), amount=900_000, category="intercompany",
                            description="Dividend from EU subsidiary", is_scheduled=True, source="demo"))
    _PLANTED.append("UK Operating account: a scheduled annual lease payment pushes it below its minimum balance in the forecast")
    _save_planted(db)
    db.commit()
    return {"suppliers": len(SUPPLIER_SPECS) + 2, "payments": db.query(Payment).filter(Payment.source == "demo").count(),
            "accounts": len(DEMO_ACCOUNTS), "cash_flows": db.query(CashFlow).filter(CashFlow.source == "demo").count(),
            "exposures": len(exposures), "planted_issues": planted_issues()}
