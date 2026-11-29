"""Payment Intelligence engine.

Each payment gets a 0-100 risk score made of two transparent parts:

1. Control rules (up to ~100 pts) - checks auditors and AP teams use: payment sent to a
   different bank account than the supplier master record, recent bank-detail change,
   new supplier, amount far outside the supplier's normal range, payments just under
   the approval threshold, split payments, weekend payments, possible duplicates...
2. Machine-learning anomaly score (up to 25 pts) - an Isolation Forest trained on the
   user's own payment history. It finds payments whose combination of features is
   unusual, without needing labelled fraud examples.

Every point added is accompanied by a plain-English reason, so a reviewer can see
exactly why a payment was flagged. Scores are recomputed on demand from current data.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

import numpy as np
import pandas as pd
from rapidfuzz import fuzz
from sklearn.ensemble import IsolationForest
from sqlalchemy.orm import Session

from ..db import Payment, Supplier
from . import market_data as md

HIGH, MEDIUM = 60, 35


def _norm_invoice(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]", "", (s or "").upper())
    s = re.sub(r"^(INV|INVOICE|BILL|NO)", "", s)
    return s.lstrip("0")


def load_frame(db: Session, base: str) -> pd.DataFrame:
    rows = (db.query(Payment, Supplier).join(Supplier, Payment.supplier_id == Supplier.id).all())
    if not rows:
        return pd.DataFrame()
    recs = []
    for p, s in rows:
        recs.append({
            "id": p.id, "supplier_id": s.id, "supplier": s.name, "country": s.country,
            "master_account": s.bank_account or "", "bank_changed_on": s.bank_account_changed_on,
            "onboarded_on": s.onboarded_on, "invoice_number": p.invoice_number or "",
            "invoice_date": p.invoice_date, "payment_date": p.payment_date, "amount": p.amount,
            "currency": p.currency, "paid_to_account": p.paid_to_account or "",
            "description": p.description, "review_status": p.review_status,
            "review_note": p.review_note, "source": p.source,
        })
    df = pd.DataFrame(recs)
    df["payment_date"] = pd.to_datetime(df["payment_date"])
    df["invoice_date"] = pd.to_datetime(df["invoice_date"])
    df["bank_changed_on"] = pd.to_datetime(df["bank_changed_on"])
    df["onboarded_on"] = pd.to_datetime(df["onboarded_on"])
    df["amount_base"] = md.convert_on_dates(db, df["amount"], df["currency"], df["payment_date"], base)
    return df.sort_values("payment_date").reset_index(drop=True)


def _mismatch(df: pd.DataFrame) -> pd.Series:
    """Paid to an account other than the master record (ignoring payments made before a
    recorded bank-detail change, which legitimately went to the old account)."""
    before_change = df["bank_changed_on"].notna() & (df["payment_date"] < df["bank_changed_on"])
    return (df["paid_to_account"] != df["master_account"]) & (df["master_account"] != "") & (df["paid_to_account"] != "") & ~before_change


# --------------------------------------------------------------------- duplicates
def find_duplicates(df: pd.DataFrame) -> list[dict]:
    """Pairs of payments that look like the same invoice paid twice."""
    if df.empty:
        return []
    df = df.assign(inv_norm=df["invoice_number"].map(_norm_invoice))
    pairs: dict[tuple[int, int], dict] = {}

    def add(a, b, conf, reasons):
        key = tuple(sorted((int(a["id"]), int(b["id"]))))
        if key not in pairs or pairs[key]["confidence"] < conf:
            pairs[key] = {"payment_ids": list(key), "confidence": conf, "reasons": reasons,
                          "supplier": a["supplier"], "amount": float(a["amount"]), "currency": a["currency"],
                          "amount_base": float(a["amount_base"]),
                          "invoices": [a["invoice_number"], b["invoice_number"]],
                          "dates": [a["payment_date"].date().isoformat(), b["payment_date"].date().isoformat()],
                          "suppliers": [a["supplier"], b["supplier"]]}

    # Within the same supplier
    for _, g in df.groupby("supplier_id"):
        recs = g.to_dict("records")
        for i in range(len(recs)):
            for j in range(i + 1, len(recs)):
                a, b = recs[i], recs[j]
                if a["currency"] != b["currency"]:
                    continue
                exact_amt = abs(a["amount"] - b["amount"]) < 0.01
                near_amt = abs(a["amount"] - b["amount"]) <= 0.01 * max(abs(a["amount"]), 1)
                same_inv = bool(a["inv_norm"]) and a["inv_norm"] == b["inv_norm"]
                # Same invoice number tolerates small amount differences (bank charges, rounding);
                # otherwise the amount must match to the cent.
                if not (exact_amt or (same_inv and near_amt)):
                    continue
                reasons = ["Same supplier", "Same amount" if exact_amt else "Amount within 1%"]
                conf = 0.35
                if same_inv:
                    conf += 0.55
                    reasons.append("Same invoice number" + (" (after removing formatting)" if a["invoice_number"] != b["invoice_number"] else ""))
                elif a["inv_norm"] and b["inv_norm"]:
                    sim = fuzz.ratio(a["inv_norm"], b["inv_norm"])
                    if sim >= 85:
                        conf += 0.3
                        reasons.append(f"Very similar invoice numbers ({sim:.0f}% match)")
                if pd.notna(a["invoice_date"]) and pd.notna(b["invoice_date"]) and a["invoice_date"] == b["invoice_date"]:
                    conf += 0.15
                    reasons.append("Same invoice date")
                gap = abs((a["payment_date"] - b["payment_date"]).days)
                if gap <= 30:
                    conf += 0.05
                    reasons.append(f"Paid {gap} days apart")
                if conf >= 0.7:
                    add(a, b, round(min(conf, 0.99), 2), reasons)

    # Same invoice number + amount across different suppliers (e.g. duplicated vendor record)
    dup = df[df["inv_norm"] != ""].groupby(["inv_norm", "currency"])
    for _, g in dup:
        if g["supplier_id"].nunique() < 2:
            continue
        recs = g.to_dict("records")
        for i in range(len(recs)):
            for j in range(i + 1, len(recs)):
                a, b = recs[i], recs[j]
                if a["supplier_id"] == b["supplier_id"]:
                    continue
                if abs(a["amount"] - b["amount"]) <= 0.01 * max(abs(a["amount"]), 1):
                    add(a, b, 0.8, ["Same invoice number and amount under two different supplier records",
                                    "Possible duplicate supplier master data"])
    return sorted(pairs.values(), key=lambda p: (-p["confidence"], -p["amount_base"]))


# --------------------------------------------------------------------- scoring
def score_payments(db: Session, base: str, threshold: float) -> tuple[pd.DataFrame, list[dict]]:
    df = load_frame(db, base)
    if df.empty:
        return df, []
    dups = find_duplicates(df)
    dup_ids: dict[int, list[int]] = defaultdict(list)
    for p in dups:
        a, b = p["payment_ids"]
        dup_ids[a].append(b)
        dup_ids[b].append(a)

    reasons: list[list[tuple[int, str]]] = [[] for _ in range(len(df))]

    # --- per-supplier robust statistics (computed on other payments of the supplier)
    grp = df.groupby("supplier_id")["amount_base"]
    med = grp.transform("median")
    mad = grp.transform(lambda s: (s - s.median()).abs().median())
    cnt = grp.transform("count")
    robust_z = ((df["amount_base"] - med) / (1.4826 * mad.replace(0, np.nan))).fillna(0)
    df["robust_z"] = robust_z
    df["supplier_payment_count"] = cnt

    # Split-payment detection: same supplier, within 3 days, each below threshold, total above
    split_ids: set[int] = set()
    for _, g in df.groupby("supplier_id"):
        g = g.sort_values("payment_date")
        below = g[g["amount_base"] < threshold]
        recs = below.to_dict("records")
        for i, a in enumerate(recs):
            window = [b for b in recs[i:] if (b["payment_date"] - a["payment_date"]).days <= 3]
            if len(window) >= 2 and sum(b["amount_base"] for b in window) >= threshold:
                split_ids.update(int(b["id"]) for b in window)

    for i, r in df.iterrows():
        rs = reasons[i]
        before_change = pd.notna(r["bank_changed_on"]) and r["payment_date"] < r["bank_changed_on"]
        if r["master_account"] and r["paid_to_account"] and r["paid_to_account"] != r["master_account"] and not before_change:
            rs.append((35, "Paid to a bank account that differs from the supplier's master record"))
        if pd.notna(r["bank_changed_on"]):
            d = (r["payment_date"] - r["bank_changed_on"]).days
            if 0 <= d <= 30:
                rs.append((25, f"Supplier bank details were changed {d} day{'' if d == 1 else 's'} before this payment"))
        if pd.notna(r["onboarded_on"]):
            d = (r["payment_date"] - r["onboarded_on"]).days
            if 0 <= d <= 30:
                rs.append((10, f"New supplier (set up {d} day{'' if d == 1 else 's'} before payment)"))
        if r["supplier_payment_count"] >= 6:
            z = r["robust_z"]
            if z > 6:
                rs.append((25, f"Amount is far above this supplier's usual range ({z:.1f}× typical spread)"))
            elif z > 3.5:
                rs.append((12, f"Amount is above this supplier's usual range ({z:.1f}× typical spread)"))
        if 0.90 * threshold <= r["amount_base"] < threshold:
            rs.append((15, f"Just below the {threshold:,.0f} approval threshold"))
        if int(r["id"]) in split_ids:
            rs.append((30, "Part of several same-supplier payments within 3 days that together exceed the approval threshold"))
        if r["payment_date"].weekday() >= 5:
            rs.append((10, "Paid on a weekend"))
        if r["amount"] >= 5000 and float(r["amount"]) % 1000 == 0:
            rs.append((5, "Large round-number amount"))
        if pd.notna(r["invoice_date"]) and r["payment_date"] < r["invoice_date"]:
            rs.append((15, "Paid before the invoice date"))
        if int(r["id"]) in dup_ids:
            rs.append((30, "Possible duplicate of payment #" + ", #".join(str(x) for x in dup_ids[int(r["id"])])))

    # --- Isolation Forest anomaly score
    ml_pct = np.zeros(len(df))
    if len(df) >= 50:
        feats = pd.DataFrame({
            "log_amt": np.log1p(df["amount_base"].abs()),
            "robust_z": df["robust_z"].clip(-20, 20),
            "weekday": df["payment_date"].dt.weekday,
            "days_inv": (df["payment_date"] - df["invoice_date"]).dt.days.fillna(30).clip(-60, 180),
            "supplier_freq": np.log1p(df["supplier_payment_count"]),
            "acct_mismatch": _mismatch(df).astype(int),
        })
        model = IsolationForest(n_estimators=200, contamination="auto", random_state=42)
        model.fit(feats)
        raw = -model.score_samples(feats)  # higher = more anomalous
        ml_pct = pd.Series(raw).rank(pct=True).to_numpy()
    df["ml_percentile"] = ml_pct
    for i, p in enumerate(ml_pct):
        top = max(1, int(np.ceil((1 - p) * 100)))
        if p >= 0.98:
            reasons[i].append((25, f"Statistical anomaly: among the most unusual {top}% of all payments (Isolation Forest)"))
        elif p >= 0.95:
            reasons[i].append((12, f"Statistical anomaly: among the most unusual {top}% of all payments (Isolation Forest)"))

    df["risk_score"] = [min(100, sum(p for p, _ in rs)) for rs in reasons]
    df["reasons"] = [[t for _, t in sorted(rs, key=lambda x: -x[0])] for rs in reasons]
    df["risk_level"] = np.where(df["risk_score"] >= HIGH, "high", np.where(df["risk_score"] >= MEDIUM, "medium", "low"))
    return df, dups


def payment_records(df: pd.DataFrame) -> list[dict]:
    out = []
    for r in df.to_dict("records"):
        out.append({
            "id": int(r["id"]), "supplier_id": int(r["supplier_id"]), "supplier": r["supplier"],
            "invoice_number": r["invoice_number"],
            "invoice_date": r["invoice_date"].date().isoformat() if pd.notna(r["invoice_date"]) else None,
            "payment_date": r["payment_date"].date().isoformat(),
            "amount": float(r["amount"]), "currency": r["currency"], "amount_base": round(float(r["amount_base"]), 2),
            "paid_to_account": r["paid_to_account"], "master_account": r["master_account"],
            "description": r["description"], "risk_score": int(r["risk_score"]), "risk_level": r["risk_level"],
            "reasons": r["reasons"], "ml_percentile": round(float(r["ml_percentile"]), 3),
            "review_status": r["review_status"], "review_note": r["review_note"], "source": r["source"],
        })
    return out


def supplier_risk(df: pd.DataFrame, dups: list[dict]) -> list[dict]:
    if df.empty:
        return []
    total = df["amount_base"].sum()
    dup_count: dict[str, int] = defaultdict(int)
    for p in dups:
        for s in set(p["suppliers"]):
            dup_count[s] += 1
    today = pd.Timestamp(date.today())
    out = []
    for sid, g in df.groupby("supplier_id"):
        first = g.iloc[0]
        spend = float(g["amount_base"].sum())
        share = spend / total if total else 0
        high = int((g["risk_level"] == "high").sum())
        med_ = int((g["risk_level"] == "medium").sum())
        mismatch = int(_mismatch(g).sum())
        confirmed = int((g["review_status"] == "confirmed_issue").sum())
        score, why = 0.0, []
        if high:
            score += min(35, 12 * high); why.append(f"{high} high-risk payment(s)")
        if med_:
            score += min(15, 3 * med_); why.append(f"{med_} medium-risk payment(s)")
        if mismatch:
            score += 20; why.append(f"{mismatch} payment(s) to a non-master bank account")
        if pd.notna(first["bank_changed_on"]) and (today - first["bank_changed_on"]).days <= 90:
            score += 15; why.append(f"Bank details changed {(today - first['bank_changed_on']).days} days ago")
        if dup_count.get(first["supplier"]):
            score += min(20, 8 * dup_count[first["supplier"]]); why.append(f"{dup_count[first['supplier']]} possible duplicate pair(s)")
        if share >= 0.15:
            score += 10; why.append(f"Concentration: {share*100:.0f}% of total spend")
        if confirmed:
            score += 25; why.append(f"{confirmed} confirmed issue(s) from review")
        out.append({
            "supplier_id": int(sid), "supplier": first["supplier"], "country": first["country"],
            "payments": int(len(g)), "spend_base": round(spend, 2), "spend_share": share,
            "avg_risk": float(g["risk_score"].mean()), "high_risk": high, "medium_risk": med_,
            "account_mismatches": mismatch, "duplicates": dup_count.get(first["supplier"], 0),
            "bank_changed_on": first["bank_changed_on"].date().isoformat() if pd.notna(first["bank_changed_on"]) else None,
            "last_payment": g["payment_date"].max().date().isoformat(),
            "risk_score": int(min(100, score)), "reasons": why or ["No risk indicators"],
        })
    return sorted(out, key=lambda s: (-s["risk_score"], -s["spend_base"]))


def summary(df: pd.DataFrame, dups: list[dict]) -> dict:
    if df.empty:
        return {"empty": True}
    open_ = df[df["review_status"] == "open"]
    monthly = (df.set_index("payment_date").groupby(pd.Grouper(freq="MS"))
               .agg(total=("amount_base", "sum"), flagged=("risk_level", lambda s: int((s != "low").sum())),
                    count=("id", "count")))
    # each pair counts the extra (duplicated) payment once
    dup_value = sum(p["amount_base"] for p in dups)
    return {
        "payments": int(len(df)), "total_base": float(df["amount_base"].sum()),
        "high": int((df["risk_level"] == "high").sum()), "medium": int((df["risk_level"] == "medium").sum()),
        "open_high": int((open_["risk_level"] == "high").sum()),
        "open_medium": int((open_["risk_level"] == "medium").sum()),
        "cleared": int((df["review_status"] == "cleared").sum()),
        "confirmed_issues": int((df["review_status"] == "confirmed_issue").sum()),
        "duplicate_pairs": len(dups), "duplicate_value_base": float(dup_value),
        "flagged_value_base": float(df.loc[df["risk_level"] == "high", "amount_base"].sum()),
        "date_from": df["payment_date"].min().date().isoformat(),
        "date_to": df["payment_date"].max().date().isoformat(),
        "monthly": {"months": [d.strftime("%b %Y") for d in monthly.index],
                    "total": monthly["total"].round(2).tolist(), "flagged": monthly["flagged"].tolist(),
                    "count": monthly["count"].tolist()},
        "score_distribution": np.histogram(df["risk_score"], bins=[0, 10, 20, 35, 50, 60, 80, 101])[0].tolist(),
    }
