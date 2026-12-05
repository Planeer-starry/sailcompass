from datetime import date, datetime, timedelta
from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app
from app.domain.sales_forecast import BUSINESS_TZ


def _extract(name, content):
    return TestClient(app).post("/api/v1/files/extract", files={"file": (name, content)})


def test_inventory_workbook_retains_sheet_names_dates_and_padded_sku():
    workbook = Workbook()
    stock = workbook.active
    stock.title = "库存"
    stock.append(["SKU", "盘点日期", "账面库存"])
    stock.append([42, date(2026, 11, 3), 30])
    stock["A2"].number_format = "0000"
    sales = workbook.create_sheet("成交")
    sales.append(["日期", "销量"])
    sales.append([date(2026, 11, 4), 0])
    data = BytesIO()
    workbook.save(data)

    result = _extract("仓库.xlsx", data.getvalue())
    assert result.status_code == 200
    assert result.json()["tables"] == [
        {"name": "库存", "rows": [["SKU", "盘点日期", "账面库存"], ["0042", "2026-11-03", "30"]]},
        {"name": "成交", "rows": [["日期", "销量"], ["2026-11-04", "0"]]},
    ]


def test_reads_gb18030_csv_with_quoted_commas_and_word_content():
    result = _extract("库存.csv", 'SKU,商品名称\n003,"保温杯, 500毫升"'.encode("gb18030"))
    assert result.status_code == 200
    assert result.json()["tables"][0]["rows"][1] == ["003", "保温杯, 500毫升"]

    doc = Document()
    doc.add_paragraph("产品说明书")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "型号"
    table.cell(0, 1).text = "X-42"
    target = BytesIO()
    doc.save(target)
    extracted = _extract("说明书.docx", target.getvalue())
    assert extracted.status_code == 200
    assert extracted.json()["text"] == "产品说明书\n型号\tX-42"


def test_invalid_attachments_and_demo_ask_does_not_claim_to_analyze():
    assert _extract("库存.xls", b"data").status_code == 415
    assert _extract("库存.xlsx", b"not a workbook").status_code == 400
    assert _extract("空表.csv", b"").status_code == 400
    result = TestClient(app).post("/api/v1/ask", headers={"X-Force-Mode": "demo"}, json={
        "question": "如何分析？", "attachment_text": "附件测试",
    })
    assert result.status_code == 200
    assert result.json()["demo"] is True
    assert "附件分析需要配置文本模型" in result.json()["answer"]


def test_history_forecast_and_warehouse_preview_use_uploaded_numbers():
    today = datetime.now(BUSINESS_TZ).date()
    sales = [{"day": (today - timedelta(days=offset)).isoformat(), "units": 5} for offset in range(14, 0, -1)]
    client = TestClient(app)
    history = client.post("/api/v1/sales-forecasts/history-preview", json={"sales": sales, "horizon_days": 30})
    assert history.status_code == 200
    assert history.json()["units_high"] == 150

    preview = client.post("/api/v1/warehouse/demo/preview", json={
        "stock": {
            "warehouse": "测试仓", "sku": "0001", "product": "保温杯", "market": "美国",
            "platform": "Amazon", "stock_as_of": today.isoformat(), "on_hand": 30, "lead_days": 10,
        },
        "sales": sales,
    })
    assert preview.status_code == 200
    assert preview.json()["coverage_days"] == 6
    assert preview.json()["suggested_replenishment"] == 55
