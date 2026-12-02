"""M11 拍照录入 v1 端点验收测试（C-HTTP-OCR@1 / C-HTTP-TABLE@1 / C-DOMAIN@1 / C-DEMO@1）。

覆盖需求 D：
- 两接口演示模式均返回 demo:true；
- OCR 中英混排、换行与表格行列、型号与认证编号保留；
- 12000 字通过、12001 字 → 422 DOCUMENT_TOO_LONG；
- 无可读文字 → 422 DOCUMENT_TEXT_UNAVAILABLE；
- 无商品表 → 422 PRODUCT_TABLE_UNAVAILABLE；
- 校验顺序：伪造 MIME → 415、空文件/损坏图 → 400、超 20MiB → 413、视觉未配置 → 503；
- 资料表字段白名单、catalog 标准值校验（非标准平台/类目被丢弃）、languages 去重且 ≤3、
  uncertain/evidence 过滤、20 项上限与顺序。

非演示用例使用不带 X-Force-Mode 的 real_client，并 monkeypatch 视觉就绪判定与识别入口，
不访问任何真实模型。
"""
from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.v1 import photo_intake_v1
from app.domain import catalog
from app.domain.photo_intake import ALLOWED_TABLE_FIELDS
from app.main import app

OCR_PATH = "/api/v1/translate/ocr"
TABLE_PATH = "/api/v1/images/analyze-table"

CATEGORY_CODES = {item.code for item in catalog.CATEGORIES}
PLATFORM_CODES = {item.code for item in catalog.PLATFORMS}
MARKET_CODES = {item.code for item in catalog.MARKETS}
LANGUAGE_CODES = {item.code for item in catalog.LANGUAGES}
ALLOWED_FIELDS = set(ALLOWED_TABLE_FIELDS)


@pytest.fixture
def real_client():
    """不带 X-Force-Mode 的客户端：走真实（可被 monkeypatch 的）配置与识别分支。"""
    with TestClient(app) as test_client:
        yield test_client


def _error(response) -> dict:
    body = response.json()
    assert set(body) == {"error"}
    return body["error"]


def _upload(client, path, data, filename="photo.jpg", content_type="image/jpeg"):
    return client.post(path, files={"file": (filename, data, content_type)})


def _jpeg_bytes(size=(16, 16)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (180, 180, 180)).save(buf, format="JPEG")
    return buf.getvalue()


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (210, 210, 210)).save(buf, format="PNG")
    return buf.getvalue()


def _force_vision_ready(monkeypatch, ready: bool = True) -> None:
    """直接替换 llm_config.vision_ready，避免依赖 .env 中的 VISION_* 配置。"""
    monkeypatch.setattr(photo_intake_v1.llm_config, "vision_ready", lambda cfg: ready)


def _stub_ocr(monkeypatch, result: dict) -> None:
    monkeypatch.setattr(
        photo_intake_v1, "recognize_document_text", lambda image_bytes, mime, cfg=None: result
    )


def _stub_table(monkeypatch, result: dict) -> None:
    monkeypatch.setattr(
        photo_intake_v1, "analyze_product_table", lambda image_bytes, mime, cfg=None: result
    )


def _stub_ocr_raises(monkeypatch, exc: Exception) -> None:
    def _raise(image_bytes, mime, cfg=None):
        raise exc

    monkeypatch.setattr(photo_intake_v1, "recognize_document_text", _raise)


def _stub_table_raises(monkeypatch, exc: Exception) -> None:
    def _raise(image_bytes, mime, cfg=None):
        raise exc

    monkeypatch.setattr(photo_intake_v1, "analyze_product_table", _raise)


# ---------------------------------------------------------------- 演示模式 ----

def test_translate_ocr_demo_returns_preset_text(client) -> None:
    response = _upload(client, OCR_PATH, _jpeg_bytes())

    assert response.status_code == 200
    data = response.json()
    assert data["demo"] is True
    # 预置片段需像真实说明书：含型号、计量单位与认证编号
    assert "CM-2000X" in data["text"]
    assert "CE-2024-8891" in data["text"]
    assert "3500mAh" in data["text"]
    assert data["warnings"]
    assert all(isinstance(item, str) and item for item in data["warnings"])


def test_analyze_table_demo_returns_products_with_standard_catalog(client) -> None:
    response = _upload(client, TABLE_PATH, _png_bytes())

    assert response.status_code == 200
    data = response.json()
    assert data["demo"] is True
    assert len(data["products"]) >= 2
    for product in data["products"]:
        fields = product["fields"]
        assert isinstance(product["uncertain"], list)
        assert set(fields) <= ALLOWED_FIELDS
        if "category" in fields:
            assert fields["category"] in CATEGORY_CODES
        if "platform" in fields:
            assert fields["platform"] in PLATFORM_CODES
        if "market" in fields:
            assert fields["market"] in MARKET_CODES
        languages = fields.get("languages", [])
        assert len(languages) <= 3
        assert all(code in LANGUAGE_CODES for code in languages)


# ------------------------------------------------------- 上传校验与错误码 ----

def test_ocr_missing_file_returns_400(real_client) -> None:
    response = real_client.post(OCR_PATH)

    assert response.status_code == 400
    error = _error(response)
    assert error["code"] == "VALIDATION_ERROR"
    assert "图片" in error["message"]


def test_analyze_table_missing_file_returns_400(real_client) -> None:
    response = real_client.post(TABLE_PATH)

    assert response.status_code == 400
    error = _error(response)
    assert error["code"] == "VALIDATION_ERROR"
    assert "图片" in error["message"]


def test_ocr_empty_file_returns_400(real_client) -> None:
    response = _upload(real_client, OCR_PATH, b"")

    assert response.status_code == 400
    assert _error(response)["code"] == "VALIDATION_ERROR"


def test_ocr_forged_mime_returns_415(real_client) -> None:
    # 内容是 GIF 头，但按 JPEG 文件名/Content-Type 上传：必须按魔数判 415
    response = _upload(real_client, OCR_PATH, b"GIF89a" + b"\x00" * 20)

    assert response.status_code == 415
    error = _error(response)
    assert error["code"] == "UNSUPPORTED_MEDIA_TYPE"
    assert "JPG" in error["message"]


def test_analyze_table_forged_mime_returns_415(real_client) -> None:
    response = _upload(real_client, TABLE_PATH, b"GIF89a" + b"\x00" * 20)

    assert response.status_code == 415
    assert _error(response)["code"] == "UNSUPPORTED_MEDIA_TYPE"


def test_ocr_oversized_file_returns_413(real_client) -> None:
    # 魔数合法但总字节超过 20MiB：应在解码前以 413 拦截
    payload = b"\xff\xd8\xff" + b"\x00" * (20 * 1024 * 1024)
    response = _upload(real_client, OCR_PATH, payload)

    assert response.status_code == 413
    error = _error(response)
    assert error["code"] == "PAYLOAD_TOO_LARGE"
    assert "20MB" in error["message"]


def test_ocr_corrupted_image_returns_400(real_client) -> None:
    # 魔数像 JPEG 但内容无法解码
    response = _upload(real_client, OCR_PATH, b"\xff\xd8\xff" + b"garbage" * 4)

    assert response.status_code == 400
    assert _error(response)["code"] == "VALIDATION_ERROR"


def test_analyze_table_corrupted_image_returns_400(real_client) -> None:
    response = _upload(real_client, TABLE_PATH, b"\xff\xd8\xff" + b"garbage" * 4)

    assert response.status_code == 400
    assert _error(response)["code"] == "VALIDATION_ERROR"


def test_ocr_vision_not_configured_returns_503(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, False)

    response = _upload(real_client, OCR_PATH, _jpeg_bytes())

    assert response.status_code == 503
    error = _error(response)
    assert error["code"] == "VISION_UNAVAILABLE"
    assert "识图" in error["message"]


def test_analyze_table_vision_not_configured_returns_503(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, False)

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 503
    assert _error(response)["code"] == "VISION_UNAVAILABLE"


# --------------------------------------------------------- OCR 正常与边界 ----

def test_ocr_success_preserves_model_cert_and_cleans_warnings(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    raw = {
        "text": "便携式咖啡杯说明书\n型号：CM-2000X\n认证编号：CE-2024-8891\n额定电压：DC 5V",
        "warnings": ["  右下角批次号不清楚  ", "   ", ""],
    }
    _stub_ocr(monkeypatch, raw)

    response = _upload(real_client, OCR_PATH, _jpeg_bytes())

    assert response.status_code == 200
    data = response.json()
    assert data["demo"] is False
    assert "CM-2000X" in data["text"]
    assert "CE-2024-8891" in data["text"]
    assert "DC 5V" in data["text"]
    # 只保留非空字符串提醒，且去首尾空白
    assert data["warnings"] == ["右下角批次号不清楚"]


def test_ocr_success_preserves_table_layout(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    text = "序号\t名称\t数量\n1\t保温杯\t2\n2\t折叠椅\t1"
    _stub_ocr(monkeypatch, {"text": text, "warnings": []})

    response = _upload(real_client, OCR_PATH, _jpeg_bytes())

    assert response.status_code == 200
    assert response.json()["text"] == text


def test_ocr_accepts_png_signature(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    _stub_ocr(monkeypatch, {"text": "PNG 图片识别成功", "warnings": []})

    response = _upload(real_client, OCR_PATH, _png_bytes(), filename="photo.png", content_type="image/png")

    assert response.status_code == 200
    assert response.json()["text"] == "PNG 图片识别成功"


def test_ocr_accepts_exactly_12000_chars(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    _stub_ocr(monkeypatch, {"text": "字" * 12000, "warnings": []})

    response = _upload(real_client, OCR_PATH, _jpeg_bytes())

    assert response.status_code == 200
    assert len(response.json()["text"]) == 12000


def test_ocr_rejects_12001_chars_with_document_too_long(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    _stub_ocr(monkeypatch, {"text": "字" * 12001, "warnings": []})

    response = _upload(real_client, OCR_PATH, _jpeg_bytes())

    assert response.status_code == 422
    error = _error(response)
    assert error["code"] == "DOCUMENT_TOO_LONG"
    assert "分开拍摄" in error["message"]


def test_ocr_unreadable_text_returns_document_text_unavailable(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    _stub_ocr(monkeypatch, {"text": "   \n  ", "warnings": []})

    response = _upload(real_client, OCR_PATH, _jpeg_bytes())

    assert response.status_code == 422
    error = _error(response)
    assert error["code"] == "DOCUMENT_TEXT_UNAVAILABLE"
    assert "反光" in error["message"]


def test_ocr_recognizer_error_returns_500(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    _stub_ocr(monkeypatch, {"error": "模型返回为空"})

    response = _upload(real_client, OCR_PATH, _jpeg_bytes())

    assert response.status_code == 500
    error = _error(response)
    assert error["code"] == "DOCUMENT_OCR_FAILED"
    assert "模型返回为空" in error["message"]


# ------------------------------------------------------- 资料表归一化与边界 ----

def test_analyze_table_success_normalizes_fields(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    raw = {
        "products": [
            {
                "label": "第 2 行 · SC-120 保温杯",
                "fields": {
                    "product": "SC-120 保温杯",
                    "params": "容量：500 mL\n材质：316 不锈钢",
                    "platform": "Amazon",
                    "languages": ["English"],
                },
                "uncertain": ["platform"],
                "evidence": {"product": "产品名称：SC-120 保温杯"},
            }
        ],
        "warnings": [],
    }
    _stub_table(monkeypatch, raw)

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 200
    data = response.json()
    assert data["demo"] is False
    product = data["products"][0]
    assert product["label"] == "第 2 行 · SC-120 保温杯"
    assert product["fields"]["product"] == "SC-120 保温杯"
    assert product["fields"]["platform"] == "Amazon"
    assert product["fields"]["languages"] == ["English"]
    assert product["uncertain"] == ["platform"]
    assert product["evidence"] == {"product": "产品名称：SC-120 保温杯"}
    assert set(product["fields"]) <= ALLOWED_FIELDS


def test_analyze_table_drops_non_catalog_values(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    raw = {
        "products": [
            {
                "label": "第 1 行",
                "fields": {
                    "product": "真空保温杯",
                    "category": "不存在的类目",
                    "platform": "Amazon",
                    "market": "火星市场",
                    "selling_points": "   ",
                },
            }
        ],
        "warnings": [],
    }
    _stub_table(monkeypatch, raw)

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 200
    fields = response.json()["products"][0]["fields"]
    # 非标准 catalog 值必须被丢弃；空字符串字段被丢弃；标准值保留
    assert "category" not in fields
    assert "market" not in fields
    assert "selling_points" not in fields
    assert fields == {"product": "真空保温杯", "platform": "Amazon"}


def test_analyze_table_languages_dedup_and_capped_at_three(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    raw = {
        "products": [
            {
                "label": "第 1 行",
                "fields": {
                    "product": "多语言商品",
                    "languages": ["English", "English", "不存在的语言", "Deutsch", "Français", "日本語"],
                },
            }
        ],
        "warnings": [],
    }
    _stub_table(monkeypatch, raw)

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 200
    languages = response.json()["products"][0]["fields"]["languages"]
    assert languages == ["English", "Deutsch", "Français"]
    assert len(languages) == 3


def test_analyze_table_caps_at_20_products_with_warning(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    products = [
        {"label": f"第 {index + 1} 行", "fields": {"product": f"商品{index + 1}"}}
        for index in range(21)
    ]
    _stub_table(monkeypatch, {"products": products, "warnings": []})

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 200
    data = response.json()
    assert len(data["products"]) == 20
    assert data["products"][0]["fields"]["product"] == "商品1"
    assert data["products"][-1]["fields"]["product"] == "商品20"
    assert any("20" in warning for warning in data["warnings"])


def test_analyze_table_empty_products_returns_product_table_unavailable(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    _stub_table(monkeypatch, {"products": [], "warnings": []})

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 422
    error = _error(response)
    assert error["code"] == "PRODUCT_TABLE_UNAVAILABLE"
    assert "反光" in error["message"]


def test_analyze_table_all_invalid_fields_dropped_yields_unavailable(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    # 唯一的字段是非标准类目，归一化后该项无字段而被丢弃 → 无可用商品表
    _stub_table(
        monkeypatch,
        {"products": [{"label": "第 1 行", "fields": {"category": "不存在的类目"}}], "warnings": []},
    )

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 422
    assert _error(response)["code"] == "PRODUCT_TABLE_UNAVAILABLE"


def test_analyze_table_filters_uncertain_and_evidence(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    raw = {
        "products": [
            {
                "label": "第 1 行",
                "fields": {"product": "示例商品"},
                "uncertain": ["product", "非法字段", "product"],
                "evidence": {"product": "产品名称：示例商品", "非法字段": "x", "params": "   "},
            }
        ],
        "warnings": [],
    }
    _stub_table(monkeypatch, raw)

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 200
    product = response.json()["products"][0]
    # uncertain 只保留白名单字段并去重
    assert product["uncertain"] == ["product"]
    # evidence 只保留白名单字段且值为非空字符串
    assert product["evidence"] == {"product": "产品名称：示例商品"}


def test_analyze_table_missing_label_defaults_to_row_number(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    raw = {
        "products": [
            {"fields": {"product": "无标签商品"}},
            {"label": "  ", "fields": {"product": "第二个商品"}},
        ],
        "warnings": [],
    }
    _stub_table(monkeypatch, raw)

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 200
    labels = [product["label"] for product in response.json()["products"]]
    assert labels == ["第 1 行", "第 2 行"]


def test_analyze_table_preserves_row_order(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    raw = {
        "products": [
            {"label": "A", "fields": {"product": "商品A"}},
            {"label": "B", "fields": {"product": "商品B"}},
            {"label": "C", "fields": {"product": "商品C"}},
        ],
        "warnings": [],
    }
    _stub_table(monkeypatch, raw)

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 200
    assert [product["label"] for product in response.json()["products"]] == ["A", "B", "C"]


def test_analyze_table_recognizer_error_returns_500(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    _stub_table(monkeypatch, {"error": "表格识别失败"})

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 500
    error = _error(response)
    assert error["code"] == "PRODUCT_TABLE_ANALYZE_FAILED"
    assert "表格识别失败" in error["message"]

# --------------------------------------------- 识别入口异常到错误码映射 ----

def test_ocr_runtime_error_from_recognizer_returns_503(real_client, monkeypatch) -> None:
    # vision_ready 为真但识别入口内部抛出「识图未配置」：应映射 503 而非 500
    _force_vision_ready(monkeypatch, True)
    _stub_ocr_raises(monkeypatch, RuntimeError("识图未配置"))

    response = _upload(real_client, OCR_PATH, _jpeg_bytes())

    assert response.status_code == 503
    assert _error(response)["code"] == "VISION_UNAVAILABLE"


def test_ocr_upstream_exception_masks_api_key(real_client, monkeypatch) -> None:
    # R4：上游异常信息里的视觉密钥不得原样返回前端，应按掩码替换
    _force_vision_ready(monkeypatch, True)
    monkeypatch.setenv("VISION_API_KEY", "sk-secret-m11-key")
    _stub_ocr_raises(monkeypatch, Exception("upstream 500，key=sk-secret-m11-key 无效"))

    response = _upload(real_client, OCR_PATH, _jpeg_bytes())

    assert response.status_code == 500
    error = _error(response)
    assert error["code"] == "DOCUMENT_OCR_FAILED"
    assert "文档识别失败" in error["message"]
    assert "sk-secret-m11-key" not in error["message"]


def test_analyze_table_runtime_error_from_recognizer_returns_503(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    _stub_table_raises(monkeypatch, RuntimeError("识图未配置"))

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 503
    assert _error(response)["code"] == "VISION_UNAVAILABLE"


def test_analyze_table_upstream_exception_returns_500(real_client, monkeypatch) -> None:
    _force_vision_ready(monkeypatch, True)
    _stub_table_raises(monkeypatch, Exception("上游解析失败"))

    response = _upload(real_client, TABLE_PATH, _jpeg_bytes())

    assert response.status_code == 500
    error = _error(response)
    assert error["code"] == "PRODUCT_TABLE_ANALYZE_FAILED"
    assert "上游解析失败" in error["message"]