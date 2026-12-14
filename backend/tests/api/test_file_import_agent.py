from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.agents import file_import_agent, vision
from app.api.v1 import file_intake
from app.main import app


def _preview(name, content, profile="warehouse", **flags):
    return TestClient(app).post("/api/v1/files/import-preview", files={"file": (name, content)},
                                data={"profile": profile, **flags})


def test_workbook_classifies_sheets_and_preserves_physical_positions():
    book = Workbook()
    stock = book.active
    stock.title = "库存"
    stock.append(["供应商台账"])
    stock.append([])
    stock.append(["仓库", "SKU", "备货量", "在途量"])
    stock.append(["加拿大仓", "00042", "35", "8"])
    sales = book.create_sheet("日销量")
    sales.append(["SKU", "日期", "销量"])
    sales.append(["00042", "2026-12-01", "0"])
    sales.append(["00042", "2026-12-03", "4"])
    raw = BytesIO()
    book.save(raw)
    response = _preview("库存.xlsx", raw.getvalue())
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["kinds"] == ["stock", "sales"]
    stock_section = data["sections"][0]
    assert stock_section["positions"] == [1, 3, 4]
    assert stock_section["columns"][2]["field"] is None
    assert stock_section["records"][0]["fields"]["sku"] == {"value": "00042", "line": 4, "column": 2}
    assert any("日期不连续" in issue for issue in data["issues"])
    assert any("在途量样例 8" in item["text"] for item in data["highlights"])

    client = TestClient(app)
    payload = {"profile": "warehouse", "source": data["source"],
               "overrides": [{"table": 0, "columns": [{"column": 2, "field": "on_hand"}]}]}
    reviewed = client.post("/api/v1/files/import-resolve", json=payload)
    assert reviewed.status_code == 200, reviewed.text
    fields = reviewed.json()["sections"][0]["records"][0]["fields"]
    assert fields["on_hand"] == {"value": "35", "line": 4, "column": 3}
    assert "reserved" not in fields

    payload["overrides"][0]["columns"].append({"column": 3, "field": "on_hand"})
    assert client.post("/api/v1/files/import-resolve", json=payload).status_code == 400
    payload["overrides"][0]["columns"].pop(0)
    blocked = client.post("/api/v1/files/import-resolve", json=payload)
    assert blocked.status_code == 400 and "不能当作账面" in blocked.json()["error"]["message"]


def test_stock_duplicate_headers_are_not_applied_without_review():
    response = _preview("库存.csv", "仓库,SKU,账面库存,现有库存\n加拿大仓,00001,42,50".encode())
    data = response.json()
    assert "on_hand" not in data["sections"][0]["records"][0]["fields"]
    assert [column["method"] for column in data["sections"][0]["columns"][-2:]] == ["conflict", "conflict"]


def test_ai_can_only_propose_existing_quotes_and_falls_back(monkeypatch):
    monkeypatch.setattr(file_intake, "demo_for", lambda *_: False)
    monkeypatch.setattr(file_import_agent, "call_llm", lambda *_args, **_kw:
        '{"highlights":["p0-1"],"product_fields":{"product":{"id":"p0-1","quote":"通勤保温杯"},'
        '"params":{"id":"p0-1","quote":"800mL"},"private":{"id":"p0-1","quote":"通勤保温杯"}}}')
    result = _preview("产品.txt", "这款通勤保温杯有双层结构。".encode(), "product", ai_assist="true").json()
    assert result["ai_status"] == "assisted"
    assert list(result["proposals"]) == ["product"] and result["proposals"]["product"]["value"] == "通勤保温杯"
    assert result["sections"] == []

    monkeypatch.setattr(file_import_agent, "call_llm", lambda *_args, **_kw: "broken")
    fallback = _preview("产品.txt", "商品名称：保温杯".encode(), "product", ai_assist="true").json()
    assert fallback["ai_status"] == "unavailable"
    assert fallback["sections"][0]["records"][0]["fields"]["product"]["value"] == "保温杯"


def test_ocr_is_opt_in_and_its_columns_need_confirmation(monkeypatch):
    monkeypatch.setattr(file_intake, "demo_for", lambda *_: False)
    monkeypatch.setattr(file_intake, "decode_image", lambda raw: raw)
    calls = []

    def transcribe(raw, cfg=None):
        calls.append(raw)
        return {"tables": [{"rows": [["商品名称", "规格"], ["保温杯", "500 mL"]]}]}

    monkeypatch.setattr(vision, "transcribe_import", transcribe)
    image = b"\x89PNG\r\n\x1a\n"
    no_permission = _preview("产品.png", image, "product")
    assert no_permission.json()["error"]["code"] == "OCR_REQUIRED"
    assert calls == []
    verified = _preview("产品.png", image, "product", allow_ocr="true")
    assert verified.status_code == 200, verified.text
    section = verified.json()["sections"][0]
    assert section["ocr"] and not section["records"]
    assert section["columns"][0]["candidates"] == ["product"]
    assert len(calls) == 1
