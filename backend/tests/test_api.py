import json
from pathlib import Path

import openpyxl
from conftest import SAMPLES


def test_login_rules(client, signup):
    signup("a@example.com")
    bad = client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-password"})
    none = client.post("/api/auth/login", json={"email": "no@example.com", "password": "wrong-password"})
    assert bad.status_code == none.status_code == 401 and bad.json() == none.json()
    assert client.post("/api/auth/register", json={"name": "Aa", "email": "A@example.com", "password": "12345678"}).status_code == 409
    short = client.post("/api/auth/register", json={"name": "Aa", "email": "b@example.com", "password": "secret"})
    assert short.status_code == 422 and "secret" not in short.text
    assert client.get("/api/datasets").status_code == 401
    assert client.get("/api/datasets", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_users_cannot_see_each_other(client, signup, ready):
    owner, i, *_ = ready("3_us_store.csv")
    assert client.post(f"/api/reports/export/{i}/pdf", headers=owner, json={}).status_code == 200
    report = client.get("/api/reports", headers=owner).json()[0]["id"]
    other = signup("thief@example.com")
    for method, url in (("get", f"/api/datasets/{i}"), ("get", f"/api/datasets/{i}/prepare"), ("delete", f"/api/datasets/{i}"),
                        ("get", f"/api/analytics/{i}"), ("get", f"/api/ai/copilot/{i}/history"), ("get", f"/api/reports/{report}"),
                        ("delete", f"/api/reports/{report}")):
        assert getattr(client, method)(url, headers=other).status_code == 404, url
    for url in (f"/api/analytics/{i}/generate", f"/api/ai/insights/{i}", f"/api/reports/export/{i}/pdf", f"/api/reports/export/{i}/csv"):
        assert client.post(url, headers=other, json={}).status_code == 404, url
    assert client.post(f"/api/ai/copilot/{i}", headers=other, json={"question": "total revenue"}).status_code == 404
    assert client.get("/api/datasets", headers=other).json() == []


def test_clean_file_totals_match_the_spreadsheet(client, ready):
    h, i, p, _ = ready("1_clean_retail_sales.xlsx")
    assert len(p["mapping"]) == 11
    ws = openpyxl.load_workbook(SAMPLES / "1_clean_retail_sales.xlsx")["Sales"]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    d = client.post(f"/api/analytics/{i}/generate", headers=h, json={"year": 2026, "region": ["Pune"]}).json()
    want = sum(r[9] for r in rows if r[0].year == 2026 and r[4] == "Pune")
    assert d["kpis"][0]["value"] == want == sum(m["revenue"] for m in d["monthly"])
    assert d["kpis"][0]["change"] is not None


def test_messy_file(client, ready):
    h, i, p, result = ready("2_messy_register.xlsx")
    assert p["mapping"] == {"order_id": "Bill No", "date": "Bill Dt", "product": "Item", "category": "Item Group", "region": "City",
                            "quantity": "Qty Sold", "unit_price": "Rate (₹)", "revenue": "Total Amt"}
    assert result["rows"] == 420  # 9 repeats and the total line are gone
    ws = openpyxl.load_workbook(SAMPLES / "2_messy_register.xlsx").active
    total = int(str(ws.cell(ws.max_row, 8).value).replace("₹", "").replace(",", ""))
    d = client.post(f"/api/analytics/{i}/generate", headers=h, json={}).json()
    assert d["kpis"][0]["value"] == total


def test_us_file(client, ready):
    h, i, p, _ = ready("3_us_store.csv")
    assert p["currency"] == "USD" and p["quality"]["date_order"] == "mdy"
    d = client.post(f"/api/analytics/{i}/generate", headers=h, json={}).json()
    assert [m["label"] for m in d["monthly"]] == ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    assert "profit" not in {k["key"] for k in d["kpis"]} and d["heatmap"] is None


def test_mapping_is_remembered(client, ready):
    h, i, p, _ = ready("3_us_store.csv", "memory@example.com")
    m = {k: v for k, v in p["mapping"].items() if k != "region"}
    client.post(f"/api/datasets/{i}/process", headers=h, json={"sheet": "CSV", "mapping": m, "date_order": "mdy", "currency": "USD"})
    up = client.post("/api/datasets/upload", headers=h, files={"file": ("again.csv", (SAMPLES / "3_us_store.csv").read_bytes())}).json()
    again = client.get(f"/api/datasets/{up['id']}/prepare", headers=h).json()
    assert again["remembered"] and again["mapping"] == m


def test_chat_history_reports_exports_and_delete(client, ready):
    h, i, *_ = ready("2_messy_register.xlsx", "full@example.com")
    client.post(f"/api/ai/copilot/{i}", headers=h, json={"question": "top 3 products"})
    client.post(f"/api/ai/copilot/{i}", headers=h, json={"question": "and for Hyderabad?"})
    chat = client.get(f"/api/ai/copilot/{i}/history", headers=h).json()
    assert len(chat) == 2 and "for Hyderabad" in chat[1]["answer"]["text"]
    board = {"title": "Diwali Review", "theme": "royal-blue", "filters": {"category": ["Electronics"]}}
    assert client.put(f"/api/analytics/{i}", headers=h, json=board).status_code == 200
    saved = client.get(f"/api/analytics/{i}", headers=h).json()
    assert (saved["title"], saved["theme"], saved["filters"]) == ("Diwali Review", "royal-blue", {"category": ["Electronics"]})
    pdf = client.post(f"/api/reports/export/{i}/pdf", headers=h, json=board)
    assert pdf.content.startswith(b"%PDF")
    r = client.get("/api/reports", headers=h).json()[0]
    assert client.get(f"/api/reports/{r['id']}", headers=h).content == pdf.content
    text = client.post(f"/api/reports/export/{i}/csv", headers=h, json=board).content.decode("utf-8-sig")
    assert "Electronics" in text and "Furniture" not in text
    assert client.post(f"/api/reports/export/{i}/xlsx", headers=h, json=board).content.startswith(b"PK")
    assert client.delete(f"/api/datasets/{i}", headers=h).status_code == 204
    assert client.get("/api/reports", headers=h).json() == [] and client.get(f"/api/datasets/{i}", headers=h).status_code == 404


def test_bad_uploads(client, signup):
    h = signup("bad@example.com")
    for name, data in (("x.pdf", b"%PDF"), ("x.xlsx", b"PK junk"), ("x.csv", b"Date,Amount\n")):
        r = client.post("/api/datasets/upload", headers=h, files={"file": (name, data)})
        assert r.status_code == 422 and isinstance(r.json()["detail"], str)


def test_both_theme_files_match():
    root = Path(__file__).parents[2]
    a, b = (json.loads((root / p).read_text(encoding="utf-8")) for p in ("backend/app/themes.json", "frontend/src/lib/themes.json"))
    assert a == b
