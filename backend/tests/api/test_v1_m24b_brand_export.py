"""M24b 品牌运营方案导出（POST /api/v1/agents/brand-operations/export）测试。

覆盖：权限四态（visitor 200 / 失效会话 401 SESSION_EXPIRED / machine 与 legacy 403 / user、admin 200）、
docx 与 pdf 成功导出（Content-Type、RFC 5987 中文文件名、二进制魔数）、排版元素（标题分级、真加粗、
列表、表格、换行、HTML 与远程图片整行忽略、PDF 粗体字体子集化与自动分页）、demo 示例方案标注、
参数校验 422（空正文 / 超 16000 UTF-16 单元 / product 超 120 / format 非法）、渲染失败
EXPORT_RENDER_FAILED 可追踪错误码、导出全程不产生 llm_call 记录（不调用模型）。
"""
import io
import time
from urllib.parse import unquote

import fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient

from app import auth
from app.exporters import docx as docx_exporter
from app.exporters import pdf as pdf_exporter
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"
EXPORT = "/api/v1/agents/brand-operations/export"
PRODUCT = "不锈钢保温杯"

PLAN_MARKDOWN = (
    "# 品牌定位\n\n"
    "面向**年轻通勤族**的中端保温杯，主打 500mL 便携容量。\n\n"
    "## 渠道内容栏目\n\n"
    "- 短视频：办公室场景开箱\n"
    "- 图文笔记：保温实测数据\n"
    "1. 第一周：投放种草内容\n\n"
    "| 渠道 | 预算 | KPI |\n"
    "| --- | --- | --- |\n"
    "| TikTok | $300 | 曝光 5 万 |\n\n"
    "<img src=\"https://evil.example/logo.png\">\n"
)


@pytest.fixture
def env(monkeypatch):
    """启用账号系统并清空机器 App-Key / 限流（与 M15 隔离测试同款）。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    return monkeypatch


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _payload(**overrides) -> dict:
    data = {"format": "docx", "product": PRODUCT, "plan_markdown": PLAN_MARKDOWN, "demo": False}
    data.update(overrides)
    return data


def _export(client: TestClient, headers: dict | None = None, **overrides):
    """导出请求统一带 Origin：带会话 Cookie 的 POST 会被 OriginGuard 做同源校验。"""
    return client.post(EXPORT, json=_payload(**overrides), headers={"Origin": ORIGIN, **(headers or {})})


def _login(client: TestClient, username: str, password: str):
    return client.post(
        "/api/v1/auth/session",
        json={"username": username, "password": password},
        headers={"Origin": ORIGIN},
    )


def _decode_filename(resp) -> str:
    return unquote(resp.headers["Content-Disposition"].split("''", 1)[1])


# ---------------------------------------------------------------------------
# 权限四态（折中口径：访客与账号会话可导出；失效会话 401；机器 / legacy 403）
# ---------------------------------------------------------------------------
def test_visitor_without_cookie_can_export(env):
    with _client() as client:
        resp = _export(client)
    assert resp.status_code == 200


def test_user_and_admin_can_export(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        assert _login(client, "alice", "pw123").status_code == 200
        assert _export(client).status_code == 200
    with _client() as client:
        assert _login(client, "admin", "secret").status_code == 200
        assert _export(client).status_code == 200


def test_stale_session_returns_401_session_expired(env):
    admin = auth.ensure_admin_seeded()
    token = "stale-token"
    get_repository().create_session(
        token_hash=auth.hash_token(token),
        user_id=admin["id"],
        created_at=time.time() - 100,
        expires_at=time.time() - 1,
    )
    with _client() as client:
        resp = _export(client, headers={"Cookie": f"{auth.SESSION_COOKIE_NAME}={token}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "SESSION_EXPIRED"


def test_machine_app_key_returns_403(env):
    env.setenv("SECURITY_APP_KEY", "machine-key")
    with _client() as client:
        resp = _export(client, headers={"X-App-Key": "machine-key"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_legacy_without_auth_returns_403(monkeypatch):
    monkeypatch.delenv("SAILCOMPASS_ADMIN_PASSWORD", raising=False)
    with _client() as client:
        resp = _export(client)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


# ---------------------------------------------------------------------------
# 参数校验（422 VALIDATION_ERROR）
# ---------------------------------------------------------------------------
def test_empty_plan_markdown_returns_422(env):
    with _client() as client:
        resp = _export(client, plan_markdown="   \n\t ")
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "plan_markdown" in body["error"]["details"]


def test_plan_markdown_over_16000_returns_422(env):
    with _client() as client:
        resp = _export(client, plan_markdown="中" * 16001)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_plan_markdown_at_16000_succeeds(env):
    with _client() as client:
        resp = _export(client, plan_markdown="中" * 16000)
    assert resp.status_code == 200


def test_product_over_120_returns_422(env):
    with _client() as client:
        resp = _export(client, product="产" * 121)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_invalid_format_returns_422(env):
    with _client() as client:
        resp = _export(client, format="xlsx")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# 导出成功：头部、魔数、中文文件名（RFC 5987）
# ---------------------------------------------------------------------------
def test_export_docx_success_with_headers(env):
    with _client() as client:
        resp = _export(client)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == docx_exporter.DOCX_MIME
    assert len(resp.content) > 0
    assert resp.content[:2] == b"PK"
    assert resp.headers["content-disposition"].startswith("attachment; filename*=UTF-8''")
    assert _decode_filename(resp) == "不锈钢保温杯-品牌运营方案.docx"


def test_export_pdf_success_with_headers(env):
    with _client() as client:
        resp = _export(client, format="pdf")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == pdf_exporter.PDF_MIME
    assert resp.content[:5] == b"%PDF-"
    assert resp.headers["content-disposition"].startswith("attachment; filename*=UTF-8''")
    assert _decode_filename(resp) == "不锈钢保温杯-品牌运营方案.pdf"


def test_filename_default_when_product_empty(env):
    with _client() as client:
        resp = _export(client, product="")
    assert _decode_filename(resp) == "品牌运营方案.docx"


def test_filename_sanitizes_illegal_chars(env):
    with _client() as client:
        resp = _export(client, product="a/b\\c:d*e")
    name = _decode_filename(resp)
    assert "/" not in name and "\\" not in name
    assert name == "a_b_c_d_e-品牌运营方案.docx"


# ---------------------------------------------------------------------------
# 排版元素：标题分级 / 真加粗 / 列表 / 表格 / HTML 与远程图片忽略 / 分页
# ---------------------------------------------------------------------------
def test_docx_layout_elements(env):
    with _client() as client:
        resp = _export(client)
    doc = Document(io.BytesIO(resp.content))
    joined = "\n".join(p.text for p in doc.paragraphs)
    assert "品牌运营方案" in joined
    assert "品牌定位" in joined and "渠道内容栏目" in joined
    assert "不锈钢保温杯" in joined
    bold_texts = [r.text for p in doc.paragraphs for r in p.runs if r.bold]
    assert "年轻通勤族" in bold_texts
    styles = [p.style.name for p in doc.paragraphs]
    assert "List Bullet" in styles and "List Number" in styles
    assert len(doc.tables) == 1
    assert len(doc.tables[0].rows) == 2 and len(doc.tables[0].columns) == 3
    assert doc.tables[0].rows[1].cells[0].text == "TikTok"
    assert "evil.example" not in joined
    assert "示例方案" not in joined


def test_pdf_layout_elements_and_pagination(env):
    long_plan = PLAN_MARKDOWN + ("这是用于验证自动分页的正文内容。" * 400)
    with _client() as client:
        resp = _export(client, format="pdf", plan_markdown=long_plan)
    assert resp.status_code == 200
    assert len(resp.content) < 5 * 1024 * 1024
    with fitz.open(stream=resp.content, filetype="pdf") as back:
        text = "".join(page.get_text() for page in back)
        pages = back.page_count
    assert pages > 1
    assert "品牌定位" in text and "渠道内容栏目" in text
    assert "年轻通勤族" in text
    assert "短视频：办公室场景开箱" in text
    assert "TikTok" in text and "曝光 5 万" in text
    assert "evil.example" not in text


def test_demo_true_marks_document(env):
    with _client() as client:
        docx_resp = _export(client, demo=True)
        pdf_resp = _export(client, format="pdf", demo=True)
    docx_text = "\n".join(p.text for p in Document(io.BytesIO(docx_resp.content)).paragraphs)
    with fitz.open(stream=pdf_resp.content, filetype="pdf") as back:
        pdf_text = "".join(page.get_text() for page in back)
    assert "示例方案" in docx_text
    assert "示例方案" in pdf_text


# ---------------------------------------------------------------------------
# 失败路径与副作用约束
# ---------------------------------------------------------------------------
def test_render_failure_returns_traceable_code(env, monkeypatch):
    def boom(plan_markdown, product, demo=False):
        raise RuntimeError("render exploded")

    monkeypatch.setattr(docx_exporter, "build_plan_docx", boom)
    with _client() as client:
        resp = _export(client)
    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "EXPORT_RENDER_FAILED"


def test_export_records_no_llm_call(env):
    with _client() as client:
        assert _export(client).status_code == 200
        assert client.post(EXPORT, json=_payload(format="pdf")).status_code == 200
    assert get_repository().llm_calls == []


def test_openapi_contains_export_path():
    assert "/api/v1/agents/brand-operations/export" in app.openapi()["paths"]


@pytest.mark.parametrize("subset_available", [True, False], ids=["subset", "fallback"])
def test_multilingual_plan_round_trip_without_system_fonts(env, subset_available):
    """中文字重、拉丁重音与日韩文本均可查找；子集化不可用时也不能嵌入整套系统 TTC。"""
    if not subset_available:
        def unavailable(*_args, **_kwargs):
            raise RuntimeError("font subsetting unavailable")

        env.setattr(fitz.Document, "subset_fonts", unavailable)

    line = "SC-500｜**便携容量** · 日本語のボトル · 한국어 보온병 · café / não"
    plan = (line + "\n") * 80 + "末页签名：信风队 Tradewind"
    with _client() as client:
        response = _export(client, format="pdf", plan_markdown=plan, demo=True)
    assert response.status_code == 200
    assert len(response.content) < 5 * 1024 * 1024
    with fitz.open(stream=response.content, filetype="pdf") as doc:
        assert doc.page_count > 1
        pages = [page.get_text() for page in doc]
        assert "示例方案" in pages[0]
        assert "末页签名：信风队 Tradewind" in pages[-1]
        text = "".join(pages)
        for sample in ("SC-500", "便携容量", "日本語のボトル", "한국어 보온병", "café", "não"):
            assert text.count(sample) == 80
