"""End-to-end tests of the API and the financial models."""
import numpy as np


# ------------------------------------------------------------------ basics
def test_status_and_settings(client):
    s = client.get("/api/status").json()
    assert "USD" in s["currencies"] and s["rates"]["latest_date"]
    r = client.put("/api/settings", json={"base_currency": "XXX"})
    assert r.status_code == 400
    r = client.put("/api/settings", json={"approval_threshold": 10000})
    assert r.status_code == 200 and r.json()["approval_threshold"] == 10000


def test_every_get_endpoint_works_with_demo(client, demo):
    for url in ["/api/overview", "/api/fx/exposures", "/api/fx/risk", "/api/fx/rates/latest",
                "/api/fx/forecast?pair_base=EUR&pair_quote=USD&horizon=20",
                "/api/payments/summary", "/api/payments/list", "/api/payments/duplicates", "/api/payments/suppliers",
                "/api/liquidity/positions", "/api/liquidity/history", "/api/liquidity/forecast", "/api/liquidity/scheduled",
                "/api/templates", "/api/templates/payments.csv", "/api/payments/export.csv"]:
        r = client.get(url)
        assert r.status_code == 200, (url, r.text[:300])


# ------------------------------------------------------------------ FX
def test_exposure_netting_and_hedge_ratio(client, demo):
    d = client.get("/api/fx/exposures").json()
    eur = next(r for r in d["rows"] if r["currency"] == "EUR")
    assert abs(eur["net"] - (eur["gross"] + eur["hedges"])) < 1e-6
    assert 0 <= eur["hedge_ratio"] <= 1
    assert all(r["currency"] != d["base"] for r in d["rows"])  # base currency carries no FX risk


def test_var_is_consistent(client, demo):
    v = client.get("/api/fx/risk").json()["var"]
    assert 0 < v["hist_95_1d"] <= v["hist_99_1d"] <= v["es_99_1d"] * 1.0001
    assert v["hist_95_1d"] <= v["es_95_1d"]
    assert v["hist_95_10d"] > v["hist_95_1d"]  # longer horizon -> larger risk


def test_forecast_backtest_is_reported_honestly(client):
    f = client.get("/api/fx/forecast?pair_base=EUR&pair_quote=USD&horizon=20").json()
    models = {r["model"] for r in f["backtest"]["results"]}
    assert "naive" in models and len(models) >= 3
    fc = f["forecast"]
    assert all(lo <= c <= hi for lo, c, hi in zip(fc["lo80"], fc["centre"], fc["hi80"]))
    assert all(a <= b for a, b in zip(fc["lo95"], fc["lo80"]))
    # On a pure random walk (test data), no model should claim large skill
    assert max(r["skill_vs_naive"] for r in f["backtest"]["results"]) < 0.25


def test_stress_test_linearity(client, demo):
    st = client.post("/api/fx/stress", json={}).json()
    up = next(s for s in st["scenarios"] if s["id"] == "base_up_10")["total_impact"]
    down = next(s for s in st["scenarios"] if s["id"] == "base_down_10")["total_impact"]
    assert abs(up + down) < 1e-6
    custom = client.post("/api/fx/stress", json={"custom": {"EUR": -10}}).json()
    c = next(s for s in custom["scenarios"] if s["id"] == "custom")
    assert abs(c["total_impact"] - (-0.10 * custom["positions"]["EUR"])) < 1


def test_full_hedge_removes_fx_risk(client, demo):
    ccys = client.get("/api/fx/exposures").json()["rows"]
    r = client.post("/api/fx/hedge-sim", json={"horizon_days": 21, "hedge_ratios": {c["currency"]: 100 for c in ccys}}).json()
    assert r["hedged"]["std"] < 1e-6 and r["var95_reduction"] > 0.99
    frontier = [f["var95"] for f in r["frontier"]]
    assert frontier[0] > frontier[5] > frontier[-1]


def test_exposure_crud_and_validation(client):
    r = client.post("/api/fx/exposures", json={"currency": "ZZZ", "amount": 5, "category": "receivable"})
    assert r.status_code == 400
    r = client.post("/api/fx/exposures", json={"currency": "CAD", "amount": 1000, "category": "receivable"})
    eid = r.json()["id"]
    assert client.delete(f"/api/fx/exposures/{eid}").status_code == 200
    assert client.delete(f"/api/fx/exposures/{eid}").status_code == 404


# ------------------------------------------------------------------ Payments
def test_all_planted_payment_issues_are_detected(client, demo):
    dups = client.get("/api/payments/duplicates").json()["pairs"]
    sups = {s for p in dups for s in p["suppliers"]}
    assert "Lahore Packaging Works" in sups, "planted duplicate invoice not detected"
    items = client.get("/api/payments/list?level=flagged&status=all&limit=1000").json()["items"]
    flagged = {p["supplier"] for p in items}
    for name in ["Karachi Port Forwarders", "Faisalabad Dyeing Services", "Sialkot Trims and Labels", "Crescent Trade Advisors"]:
        assert name in flagged, f"{name} not flagged"
    # false-positive control: suppliers with nothing planted stay (almost) clean
    planted = {"Karachi Port Forwarders", "Faisalabad Dyeing Services", "Sialkot Trims and Labels", "Crescent Trade Advisors",
               "Lahore Packaging Works"}
    s = client.get("/api/payments/summary").json()
    others = [p for p in items if p["supplier"] not in planted]
    assert len(others) / s["payments"] <= 0.03, [(p["supplier"], p["reasons"]) for p in others]


def test_every_flag_has_a_reason(client, demo):
    for p in client.get("/api/payments/list?level=flagged&status=all&limit=1000").json()["items"]:
        assert p["reasons"], p


def test_review_workflow(client, demo):
    p = client.get("/api/payments/list?level=high").json()["items"][0]
    assert client.post(f"/api/payments/{p['id']}/review", json={"status": "bogus"}).status_code == 400
    assert client.post(f"/api/payments/{p['id']}/review", json={"status": "cleared", "note": "ok"}).status_code == 200
    after = client.get("/api/payments/list?level=all&status=cleared").json()["items"]
    assert any(x["id"] == p["id"] and x["review_note"] == "ok" for x in after)


# ------------------------------------------------------------------ Liquidity
def test_liquidity_positions_and_forecast(client, demo):
    pos = client.get("/api/liquidity/positions").json()
    assert abs(pos["total_base"] - sum(a["balance_base"] for a in pos["accounts"])) < 1
    f = client.get("/api/liquidity/forecast").json()
    b = f["baseline"]
    assert len(b["total"]) == 91 and all(lo <= t <= hi for lo, t, hi in zip(b["lo80"], b["total"], b["hi80"]))
    assert any(x["account"] == "PKR Operating Account" for x in b["account_breaches"])  # planted
    assert f["backtest"] and f["backtest"]["mae_model"] >= 0


def test_liquidity_scenarios_move_in_the_right_direction(client, demo):
    base = client.post("/api/liquidity/scenario", json={}).json()["baseline"]["end_balance"]
    worse = client.post("/api/liquidity/scenario", json={"receipts_pct": -20}).json()["scenario"]["end_balance"]
    oneoff = client.post("/api/liquidity/scenario", json={"one_off_amount": 1_000_000}).json()["scenario"]["end_balance"]
    assert worse < base
    assert abs((base - oneoff) - 1_000_000) < 1


# ------------------------------------------------------------------ Data import
def test_csv_import_validation_rolls_back(client):
    bad = b"currency,amount,category\nEUR,abc,receivable\nZZZ,5,receivable\n"
    r = client.post("/api/import/exposures", files={"file": ("x.csv", bad, "text/csv")})
    assert r.status_code == 422
    probs = r.json()["detail"]["problems"]
    assert any("Row 2" in p for p in probs) and any("Row 3" in p for p in probs)


def test_csv_import_roundtrip(client):
    before = client.get("/api/status").json()["counts"]["exposures"]["user"]
    tpl = client.get("/api/templates/exposures.csv").text.encode()
    r = client.post("/api/import/exposures", files={"file": ("t.csv", tpl, "text/csv")})
    assert r.status_code == 200 and r.json()["imported"] == 2
    assert client.get("/api/status").json()["counts"]["exposures"]["user"] == before + 2
    pay = b"supplier,payment_date,amount,currency,invoice_number\nNew Co,2026-01-05,1200.50,GBP,A-1\n"
    r = client.post("/api/import/payments", files={"file": ("p.csv", pay, "text/csv")})
    assert r.status_code == 200 and r.json()["new_suppliers"] == 1
    assert client.post("/api/data/clear-user?dataset=all").status_code == 200
    assert not client.get("/api/status").json()["has_user"]


def test_demo_data_can_be_removed(client, demo):
    assert client.get("/api/status").json()["has_demo"]
    client.post("/api/demo/clear")
    s = client.get("/api/status").json()
    assert not s["has_demo"] and not s["planted_issues"]
    assert client.get("/api/fx/risk").json().get("empty")
