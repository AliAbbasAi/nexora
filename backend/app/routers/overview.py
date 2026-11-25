"""Overview (Command Center): one call that combines the three modules, a getting-started
checklist and plain-language alerts.

Alerts are written by explicit rules over the model outputs (not by a language model),
so every sentence can be traced back to a number on the module pages.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..services import fx_engine, liquidity_engine as le, market_data as md, payment_engine as pe
from ..settings import get_settings
from .data import data_status

router = APIRouter(prefix="/api", tags=["Overview"])


def _fmt(v: float, base: str) -> str:
    a = abs(v)
    s = f"{a/1e9:.1f}bn" if a >= 1e9 else f"{a/1e6:.2f}m" if a >= 1e6 else f"{a/1e3:.0f}k" if a >= 1e4 else f"{a:,.0f}"
    return f"{'-' if v < 0 else ''}{s} {base}"


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    s = get_settings(db)
    base = s["base_currency"]
    st = data_status(db)
    c = st["counts"]
    have = lambda k: c[k]["demo"] + c[k]["user"] > 0  # noqa: E731
    out: dict = {"base": base, "status": st, "insights": [], "checklist": [
        {"id": "rates", "label": "Exchange rates downloaded", "done": bool(st["rates"]["latest_date"]),
         "detail": "Real ECB rates, updated every weekday"},
        {"id": "cash", "label": "Bank accounts and cash flows", "done": have("bank_accounts") and have("cash_flows"),
         "detail": "Unlocks the cash outlook"},
        {"id": "payments", "label": "Supplier payments", "done": have("payments"),
         "detail": "Unlocks payment checks"},
        {"id": "fx", "label": "Foreign-currency items", "done": have("exposures") or have("hedges"),
         "detail": "Unlocks currency risk and hedging"},
    ]}
    ins = out["insights"]

    def add(level, module, text, link):
        ins.append({"level": level, "module": module, "text": text, "link": link})

    # ---- Currency risk
    try:
        risk = fx_engine.risk_report(db, base, s["include_cash_in_fx"], int(s["risk_lookback_days"]))
        expo = fx_engine.exposure_table(db, base, s["include_cash_in_fx"])
        if not risk.get("empty"):
            out["fx"] = {"abs_exposure": risk["exposure_abs_base"], "currencies": len(expo["rows"]),
                         "var95_1d": risk["var"]["hist_95_1d"], "var95_10d": risk["var"]["hist_95_10d"],
                         "top": [{"currency": r["currency"], "net_base": r["net_base"], "share": r["share"],
                                  "hedge_ratio": r["hedge_ratio"]} for r in expo["rows"][:6]],
                         "as_of": risk["as_of"]}
            top = risk["per_currency"][0]
            share = top["var95_1d_contribution"] / risk["var"]["param_95_1d"] if risk["var"]["param_95_1d"] else 0
            add("warning" if share >= 0.5 else "info", "Currency risk",
                f"Most of your currency risk comes from {top['currency']} ({share*100:.0f}% of it).", "#/fx/exposure")
            unhedged = [r for r in expo["rows"] if abs(r["net_base"]) > 0.1 * expo["totals"]["abs_net_base"] and r["hedge_ratio"] < 0.25]
            if unhedged:
                add("warning", "Currency risk", "Large amounts with little or no hedge: " +
                    ", ".join(f"{r['currency']} {_fmt(r['net_base'], base)}" for r in unhedged[:4]) +
                    ". The hedge planner shows what hedging would save.", "#/fx/hedging")
            add("info", "Currency risk", f"On a bad day (1 day in 20), exchange-rate moves could cost you about "
                f"{_fmt(risk['var']['hist_95_1d'], base)}.", "#/fx/risk")
    except md.MarketDataError as exc:
        add("critical", "Currency risk", str(exc), "#/data")

    # ---- Payment checks
    try:
        df, dups = pe.score_payments(db, base, float(s["approval_threshold"]))
        if not df.empty:
            summ = pe.summary(df, dups)
            out["payments"] = {k: summ[k] for k in ("payments", "open_high", "open_medium", "duplicate_pairs",
                                                    "duplicate_value_base", "flagged_value_base", "confirmed_issues")}
            top = df[(df["review_status"] == "open") & (df["risk_level"] != "low")].sort_values("risk_score", ascending=False).head(5)
            out["payments"]["top_alerts"] = pe.payment_records(top)
            if summ["open_high"]:
                add("critical", "Payment checks", f"{summ['open_high']} high-risk payment(s) need a look before anything else is paid.",
                    "#/payments/alerts")
            elif summ["open_medium"]:
                add("warning", "Payment checks", f"{summ['open_medium']} payment(s) look unusual and are waiting for review.",
                    "#/payments/alerts")
            if dups:
                add("warning", "Payment checks", f"{len(dups)} invoice(s) may have been paid twice ({_fmt(summ['duplicate_value_base'], base)} "
                    "you could ask back).", "#/payments/duplicates")
    except md.MarketDataError as exc:
        add("critical", "Payment checks", str(exc), "#/data")

    # ---- Cash outlook
    try:
        fc = le.forecast(db, base, 91, float(s["liquidity_buffer"]))
        if not fc.get("empty"):
            b = fc["baseline"]
            out["liquidity"] = {"total": fc["start_balance_base"], "min_13w": b["min_balance"], "min_date": b["min_date"],
                                "end_13w": b["end_balance"], "breaches": b["account_breaches"],
                                "dates": fc["dates"], "path": b["total"], "lo80": b["lo80"], "hi80": b["hi80"]}
            for br in b["account_breaches"][:3]:
                add("warning", "Cash outlook", f"{br['account']} ({br['currency']}) is expected to drop below its minimum "
                    f"balance on {br['date']}. Plan a transfer before then.", "#/liquidity/forecast")
            if b["buffer_breach_date"]:
                add("critical", "Cash outlook", f"Total cash is expected to fall below your {_fmt(float(s['liquidity_buffer']), base)} "
                    f"safety buffer on {b['buffer_breach_date']}.", "#/liquidity/forecast")
            change = b["end_balance"] - fc["start_balance_base"]
            add("info", "Cash outlook", f"Over the next 13 weeks total cash is expected to {'rise' if change >= 0 else 'fall'} "
                f"by {_fmt(abs(change), base)}.", "#/liquidity/forecast")
    except md.MarketDataError as exc:
        add("critical", "Cash outlook", str(exc), "#/data")

    order = {"critical": 0, "warning": 1, "info": 2}
    ins.sort(key=lambda i: order[i["level"]])
    return out
