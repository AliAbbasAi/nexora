"""The four-file data flow: plain guide, sample files, positive-amount currency items."""


def _upload(client, kind, text):
    return client.post(f"/api/import/{kind}", files={"file": ("f.csv", text.encode(), "text/csv")})


def test_data_guide_lists_four_files_in_order(client):
    g = client.get("/api/data-guide").json()
    assert [f["kind"] for f in g["files"]] == ["bank_accounts", "cash_flows", "payments", "fx_items"]
    for f in g["files"]:
        assert all(c in f["columns"] for c in f["column_order"]), f["kind"]  # every column explained
        assert all(len(row) == len(f["column_order"]) for row in f["example"]), f["kind"]


def test_every_template_imports_cleanly(client):
    client.post("/api/data/clear-user?dataset=all")
    for kind in ["bank_accounts", "cash_flows", "payments", "fx_items"]:
        tpl = client.get(f"/api/templates/{kind}.csv").text
        r = _upload(client, kind, tpl)
        assert r.status_code == 200, (kind, r.text)
    client.post("/api/data/clear-user?dataset=all")


def test_fx_items_take_positive_amounts_and_set_direction(client):
    client.post("/api/data/clear-user?dataset=all")
    r = _upload(client, "fx_items", "currency,amount,type\nEUR,1000,receivable\nCNY,2000,payable\nEUR,400,hedge_sell\nMXN,50,expected_payment\n")
    assert r.status_code == 200 and r.json()["imported"] == 4
    d = client.get("/api/fx/exposures").json()
    mine = {(i["currency"], i["category"]): i["amount"] for i in d["items"] if i["source"] == "user"}
    assert mine[("EUR", "receivable")] == 1000 and mine[("CNY", "payable")] == -2000 and mine[("MXN", "forecast_payment")] == -50
    assert [h["amount"] for h in d["hedges"] if h["source"] == "user"] == [-400]
    bad = _upload(client, "fx_items", "currency,amount,type\nEUR,10,owed\n")
    assert bad.status_code == 422 and "type" in bad.json()["detail"]["problems"][0]
    client.post("/api/data/clear-user?dataset=all")


def test_payment_to_unapproved_account_is_flagged(client):
    client.post("/api/data/clear-user?dataset=all")
    rows = ["supplier,payment_date,amount,currency,invoice_number,paid_to_account,supplier_bank_account"]
    rows.append("Test Supplier,2026-10-01,500,USD,T-1,ACC-OTHER,ACC-APPROVED")
    assert _upload(client, "payments", "\n".join(rows) + "\n").status_code == 200
    items = client.get("/api/payments/list?level=all&status=all&q=Test%20Supplier").json()["items"]
    assert any("differs from the supplier's master record" in r for r in items[0]["reasons"])
    client.post("/api/data/clear-user?dataset=all")


def test_sample_files_reimport(client, demo):
    for kind in ["bank_accounts", "payments", "fx_items"]:
        r = client.get(f"/api/samples/{kind}.csv")
        assert r.status_code == 200 and r.text.count("\n") > 3, kind
    client.post("/api/demo/clear")
    assert client.get("/api/samples/payments.csv").status_code == 409
