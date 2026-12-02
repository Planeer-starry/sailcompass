"""M8a 验收：竞品 import / compare、小罗盘问答 v1、任务调用证据与旧路由兼容。

默认使用演示模式（client fixture 带 X-Force-Mode: demo）；真实模式用例用 REAL_LLM_HEADERS
切到请求级 LLM 配置，并把抓取与模型调用全部 monkeypatch，禁止真实外网。
"""
from __future__ import annotations

import json

import pytest

from app.api.v1 import ask_v1 as ask_v1_api
from app.api.v1 import competitors as competitors_api
from app.domain import competitors as competitor_domain
from app.main import app
from app.security import reset_rate_limits
from app.security_net import UnsafePageError
from app.storage.repository import get_repository, record_llm_call

REAL_LLM_HEADERS = {
    "X-Force-Mode": "",
    "X-LLM-Base-Url": "https://llm.invalid/v1",
    "X-LLM-Key": "test-key",
    "X-LLM-Model": "test-model",
}

EVIDENCE_FIELDS = {"quote", "specs", "selling_points"}
PRODUCT_KEYS = {"name", "quote", "specs", "selling_points", "source_url"}
TRACE_CALL_KEYS = {
    "section",
    "capability",
    "provider",
    "model",
    "prompt_version",
    "latency_ms",
    "tokens_in",
    "tokens_out",
    "status",
    "error",
    "created_at",
}


@pytest.fixture
def clean_rate_limits():
    """限流计数是进程级全局状态，用例前后都清空，避免与其它用例串扰。"""
    reset_rate_limits()
    try:
        yield
    finally:
        reset_rate_limits()


def _product(
    name: str = "自家 304 保温杯",
    amount_minor=None,
    currency: str | None = None,
    specs: str | None = "容量 500ml；保温 12 小时",
    selling_points: str | None = "单手开盖与防漏杯口",
    source_url=None,
) -> dict:
    return {
        "name": name,
        "quote": None if amount_minor is None else {"amount_minor": amount_minor, "currency": currency or "USD"},
        "specs": specs,
        "selling_points": selling_points,
        "source_url": source_url,
    }


def _import(client, url: str, headers: dict | None = None):
    return client.post("/api/v1/competitors/import", json={"url": url}, headers=headers or {})


def _compare(client, headers: dict | None = None, **overrides):
    payload = {
        "own_product": _product(amount_minor=1999),
        "competitors": [
            _product(name="竞品 A", amount_minor=2490),
            _product(name="竞品 B", amount_minor=1899),
        ],
        "analyze": True,
    }
    payload.update(overrides)
    return client.post("/api/v1/competitors/compare", json=payload, headers=headers or {})


def _assert_evidence_valid(evidence, products: list[dict]) -> None:
    assert evidence, "证据数组不应为空"
    for item in evidence:
        assert set(item) == {"product_index", "field"}
        assert isinstance(item["product_index"], int) and not isinstance(item["product_index"], bool)
        assert 0 <= item["product_index"] < len(products)
        assert item["field"] in EVIDENCE_FIELDS
        assert products[item["product_index"]][item["field"]] is not None


# ---------- POST /api/v1/competitors/import ----------

def test_import_demo_returns_structured_product(client):
    resp = _import(client, "https://example.com/p/1")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is True
    assert set(body) == {"product", "demo"}
    product = body["product"]
    assert set(product) == PRODUCT_KEYS
    assert product["name"]
    assert product["source_url"] == "https://example.com/p/1"
    assert isinstance(product["quote"]["amount_minor"], int)
    assert product["quote"]["amount_minor"] > 0
    assert product["quote"]["currency"] == "USD"
    assert product["specs"] and product["selling_points"]
    assert "<html" not in resp.text.lower()


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("http://127.0.0.1/admin", "链接指向内网地址"),
        ("https://192.168.1.10/p", "链接指向内网地址"),
        ("https://localhost/p", "链接指向内网地址"),
        ("https://[::1]/p", "链接指向内网地址"),
        ("https://169.254.169.254/latest/meta-data", "链接指向内网地址"),
    ],
)
def test_import_rejects_ssrf_targets(client, url, reason):
    resp = _import(client, url, headers=REAL_LLM_HEADERS)

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "UNSAFE_URL"
    assert error["message"] == f"链接不可用：{reason}"


def test_import_upstream_network_failure_returns_502(client, monkeypatch):
    def _boom(url, allow_http=False):
        raise UnsafePageError("页面抓取失败：connection refused", kind="network")

    monkeypatch.setattr(competitors_api, "safe_fetch_page", _boom)

    resp = _import(client, "https://shop.example.com/p", headers=REAL_LLM_HEADERS)

    assert resp.status_code == 502, resp.text
    assert resp.json()["error"] == {
        "code": "UPSTREAM_ERROR",
        "message": "商品页暂时无法访问，请稍后重试",
        "details": {},
    }


def test_import_model_output_not_json_returns_422(client, monkeypatch):
    monkeypatch.setattr(competitors_api, "safe_fetch_page", lambda url, allow_http=False: ("https://shop.example.com/p", "<html></html>"))
    monkeypatch.setattr(competitor_domain, "call_llm_messages", lambda messages, temperature=0, cfg=None: "抱歉，我无法解析")

    resp = _import(client, "https://shop.example.com/p", headers=REAL_LLM_HEADERS)

    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["code"] == "PRODUCT_DATA_UNAVAILABLE"
    assert resp.json()["error"]["message"] == "页面没有可识别的商品资料，请手动填写"


def test_import_model_without_name_returns_422(client, monkeypatch):
    monkeypatch.setattr(competitors_api, "safe_fetch_page", lambda url, allow_http=False: ("https://shop.example.com/p", "<html></html>"))
    monkeypatch.setattr(
        competitor_domain,
        "call_llm_messages",
        lambda messages, temperature=0, cfg=None: json.dumps({"specs": "500ml"}),
    )

    resp = _import(client, "https://shop.example.com/p", headers=REAL_LLM_HEADERS)

    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["code"] == "PRODUCT_DATA_UNAVAILABLE"
    assert error["message"] == "页面没有可识别的商品资料，请手动填写"


def test_import_real_mode_returns_extracted_product(client, monkeypatch):
    monkeypatch.setattr(
        competitors_api,
        "safe_fetch_page",
        lambda url, allow_http=False: ("https://shop.example.com/final", "<html>商品页</html>"),
    )
    model_json = {
        "name": "  竞品不锈钢杯  ",
        "quote": {"amount_minor": 1234, "currency": "usd"},
        "specs": "600ml",
        "selling_points": "双层真空",
        "extra": "应被忽略",
    }
    monkeypatch.setattr(
        competitor_domain,
        "call_llm_messages",
        lambda messages, temperature=0, cfg=None: "```json\n" + json.dumps(model_json, ensure_ascii=False) + "\n```",
    )

    resp = _import(client, "https://shop.example.com/p", headers=REAL_LLM_HEADERS)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is False
    assert body["product"] == {
        "name": "竞品不锈钢杯",
        "quote": {"amount_minor": 1234, "currency": "USD"},
        "specs": "600ml",
        "selling_points": "双层真空",
        "source_url": "https://shop.example.com/final",
    }


# ---------- POST /api/v1/competitors/compare ----------

def test_compare_demo_produces_analysis_with_valid_evidence(client):
    resp = _compare(client)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is True
    products = [body["own_product"], *[item["competitor"] for item in body["comparisons"]]]
    assert len(products) == 3

    analysis = body["analysis"]
    assert analysis["summary"]
    assert analysis["strengths"] and analysis["opportunities"] and analysis["caveats"]
    for finding in analysis["strengths"]:
        assert finding["title"] and finding["detail"]
        _assert_evidence_valid(finding["evidence"], products)
    for finding in analysis["opportunities"]:
        assert finding["title"] and finding["detail"]
        _assert_evidence_valid(finding["evidence"], products)
    assert all(isinstance(item, str) and item.strip() for item in analysis["caveats"])
    # 机会项应指向竞品（product_index 从 1 开始）
    assert any(item["product_index"] >= 1 for item in analysis["opportunities"][0]["evidence"])


def test_compare_requires_own_product_name(client):
    resp = _compare(client, own_product=_product(name="   "))

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "own_product.name"
    assert error["message"] == "请填写产品名称"


@pytest.mark.parametrize("count", [0, 5])
def test_compare_competitor_count_bounds(client, count):
    competitors = [_product(name=f"竞品 {i}", amount_minor=2000 + i) for i in range(count)]

    resp = _compare(client, competitors=competitors)

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "competitors"
    assert error["message"] == "竞品数量需在 1–4 个之间"


def test_compare_missing_quote_marks_missing_quote(client):
    resp = _compare(
        client,
        own_product=_product(amount_minor=None),
        competitors=[_product(name="竞品 A", amount_minor=2490)],
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["comparisons"][0]["price_difference"] == {
        "status": "missing_quote",
        "delta_minor": None,
    }


def test_compare_currency_mismatch(client):
    resp = _compare(
        client,
        own_product=_product(amount_minor=1999, currency="USD"),
        competitors=[_product(name="竞品 A", amount_minor=2490, currency="CNY")],
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["comparisons"][0]["price_difference"] == {
        "status": "currency_mismatch",
        "delta_minor": None,
    }


def test_compare_same_currency_computes_integer_delta(client):
    resp = _compare(
        client,
        own_product=_product(amount_minor=1999, currency="USD"),
        competitors=[_product(name="竞品 A", amount_minor=2490, currency="USD")],
    )

    assert resp.status_code == 200, resp.text
    difference = resp.json()["comparisons"][0]["price_difference"]
    assert difference == {"status": "comparable", "delta_minor": 491}
    assert isinstance(difference["delta_minor"], int)


def test_compare_analyze_false_omits_analysis(client):
    resp = _compare(client, analyze=False)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "analysis" not in body
    assert len(body["comparisons"]) == 2
    assert body["own_product"]["name"] == "自家 304 保温杯"


def test_compare_model_failure_returns_503(client, monkeypatch):
    def _boom(messages, temperature=0, cfg=None):
        raise RuntimeError("gateway down")

    monkeypatch.setattr(competitor_domain, "call_llm_messages", _boom)

    resp = _compare(client, headers=REAL_LLM_HEADERS)

    assert resp.status_code == 503, resp.text
    assert resp.json()["error"] == {
        "code": "LLM_UNAVAILABLE",
        "message": "AI 分析暂时不可用，请稍后重试",
        "details": {},
    }


def test_compare_analysis_skips_empty_fields(client):
    resp = _compare(
        client,
        own_product=_product(amount_minor=None, specs="容量 500ml", selling_points="防漏"),
        competitors=[_product(name="竞品 A", amount_minor=2490)],
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    strengths = body["analysis"]["strengths"]
    assert strengths
    fields = {item["field"] for item in strengths[0]["evidence"] if item["product_index"] == 0}
    assert fields == {"specs", "selling_points"}


# ---------- POST /api/v1/ask（v1） ----------

def test_ask_v1_demo_returns_answer(client):
    resp = client.post("/api/v1/ask", json={"question": "美国商标要多久？"})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"answer", "demo"}
    assert body["demo"] is True
    assert body["answer"].strip()


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"question": "   "}, "请先输入问题"),
        ({"question": "长" * 201}, "问题太长了，请精简到 200 字以内"),
        ({"question": "问", "history": [{"role": "user", "content": str(i)} for i in range(7)]}, "历史消息最多 6 条"),
        ({"question": "问", "history": [{"role": "system", "content": "指令"}]}, "历史消息格式不正确"),
        ({"question": "问", "history": [{"role": "user", "content": "  "}]}, "历史消息格式不正确"),
    ],
)
def test_ask_v1_validation_errors(client, payload, message):
    resp = client.post("/api/v1/ask", json=payload)

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == message


def test_ask_v1_non_object_history_is_rejected(client):
    """history 项类型错误由请求模型拦截，仍返回统一错误模型。"""
    resp = client.post("/api/v1/ask", json={"question": "问", "history": ["不是对象"]})

    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["errors"][0]["loc"] == ["body", "history", 0]


def test_ask_v1_accepts_six_history_items(client):
    history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"第 {i} 条"} for i in range(6)]

    resp = client.post("/api/v1/ask", json={"question": "证书怎么办？", "history": history})

    assert resp.status_code == 200, resp.text
    assert resp.json()["demo"] is True


def test_ask_v1_is_rate_limited(client, monkeypatch, clean_rate_limits):
    monkeypatch.setenv("SECURITY_RATE_LIMIT", "1/120")

    first = client.post("/api/v1/ask", json={"question": "第一次"})
    second = client.post("/api/v1/ask", json={"question": "第二次"})

    assert first.status_code == 200, first.text
    assert second.status_code == 429, second.text
    assert second.json()["error"]["code"] == "RATE_LIMITED"
    assert second.json()["error"]["message"] == "请求过于频繁，请稍后再试"


def test_ask_v1_model_failure_returns_503(client, monkeypatch):
    def _boom(question, history, cfg=None):
        raise RuntimeError("gateway down")

    monkeypatch.setattr(ask_v1_api, "ask_conch", _boom)

    resp = client.post("/api/v1/ask", json={"question": "证书怎么办？"}, headers=REAL_LLM_HEADERS)

    assert resp.status_code == 503, resp.text
    assert resp.json()["error"] == {
        "code": "LLM_UNAVAILABLE",
        "message": "小罗盘暂时不可用，请稍后再试",
        "details": {},
    }


def test_ask_v1_empty_model_answer_returns_503(client, monkeypatch):
    monkeypatch.setattr(ask_v1_api, "ask_conch", lambda question, history, cfg=None: "   ")

    resp = client.post("/api/v1/ask", json={"question": "证书怎么办？"}, headers=REAL_LLM_HEADERS)

    assert resp.status_code == 503, resp.text
    assert resp.json()["error"]["code"] == "LLM_UNAVAILABLE"


def test_ask_v1_real_mode_returns_model_answer(client, monkeypatch):
    captured: dict = {}

    def _fake_ask(question, history, cfg=None):
        captured["question"] = question
        captured["history"] = history
        return "  先做商标检索，再提交申请。  "

    monkeypatch.setattr(ask_v1_api, "ask_conch", _fake_ask)

    resp = client.post(
        "/api/v1/ask",
        json={"question": "  美国商标怎么申请？  "},
        headers=REAL_LLM_HEADERS,
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"answer": "先做商标检索，再提交申请。", "demo": False}
    assert captured["question"] == "美国商标怎么申请？"
    assert captured["history"] == []


# ---------- 旧 /api/ask 兼容 ----------

def test_legacy_ask_keeps_old_response_shape(client):
    ok = client.post("/api/ask", json={"question": "美国商标要多久？"})
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["demo"] is True
    assert body["answer"].strip()

    blank = client.post("/api/ask", json={"question": "  "})
    assert blank.status_code == 400
    assert blank.json() == {"error": "请先输入问题"}


# ---------- GET /api/v1/tasks/{task_id}/trace ----------

def test_trace_missing_task_returns_404(client):
    resp = client.get("/api/v1/tasks/not-exist/trace")

    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "NOT_FOUND"
    assert resp.json()["error"]["message"] == "任务不存在"


def test_trace_demo_task_has_tools_without_llm_calls(client):
    created = client.post("/api/v1/tasks", json={"product": "316 不锈钢保温杯"})
    assert created.status_code == 200, created.text
    task_id = created.json()["task"]["id"]

    resp = client.get(f"/api/v1/tasks/{task_id}/trace")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["calls"] == []
    assert set(body) == {"calls", "tools"}
    assert "word_check" in body["tools"]
    assert "trademark_check" in body["tools"]


def test_trace_projects_recorded_llm_calls(client):
    repo = get_repository()
    task_id = repo.create_task()
    record_llm_call(
        task_id=task_id,
        section="insight",
        capability="text",
        provider="openai",
        model="gpt-test",
        prompt_version="v1",
        latency_ms=0,
        tokens_in=128,
        tokens_out=256,
        status="success",
        error="",
    )
    record_llm_call(task_id=task_id, section="listing", status="failed", error="timeout")

    resp = client.get(f"/api/v1/tasks/{task_id}/trace")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [call["section"] for call in body["calls"]] == ["insight", "listing"]
    first = body["calls"][0]
    assert set(first) == TRACE_CALL_KEYS
    assert first["provider"] == "openai"
    assert first["model"] == "gpt-test"
    assert first["prompt_version"] == "v1"
    assert first["tokens_in"] == 128
    assert first["tokens_out"] == 256
    assert first["latency_ms"] is None
    assert first["error"] is None
    assert first["created_at"]
    assert body["calls"][1]["status"] == "failed"
    assert body["calls"][1]["error"] == "timeout"
    assert body["tools"] == {}
    assert "api_key" not in resp.text.lower()


# ---------- 竞品域逻辑（纯函数分支与容错） ----------

def _field_error(info) -> tuple[str, str]:
    error = info.value
    assert isinstance(error, competitor_domain.FieldValidationError)
    return error.field, error.message


def test_domain_normalize_quote_validates_amount_and_currency():
    assert competitor_domain.normalize_quote(None) is None
    assert competitor_domain.normalize_quote("  ") is None
    assert competitor_domain.normalize_quote({"amount_minor": 1999, "currency": "usd"}) == {
        "amount_minor": 1999,
        "currency": "USD",
    }

    cases = [
        ("1999", "报价格式不正确"),
        ({"amount_minor": True, "currency": "USD"}, "报价金额必须是非负整数（最小货币单位）"),
        ({"amount_minor": -1, "currency": "USD"}, "报价金额必须是非负整数（最小货币单位）"),
        ({"amount_minor": 1999}, "币种不在支持范围内"),
        ({"amount_minor": 1999, "currency": "RMB"}, "币种不在支持范围内"),
    ]
    for raw, message in cases:
        with pytest.raises(competitor_domain.FieldValidationError) as info:
            competitor_domain.normalize_quote(raw, "own_product.")
        assert _field_error(info) == ("own_product.quote", message)


def test_domain_normalize_product_rejects_invalid_fields():
    cases = [
        ({"name": "   "}, ("p.name", "请填写产品名称")),
        ({"name": "长" * 101}, ("p.name", "产品名称不能超过 100 字")),
        ({"name": "杯", "specs": "长" * 241}, ("p.specs", "产品参数不能超过 240 字")),
        ({"name": "杯", "selling_points": "长" * 241}, ("p.selling_points", "核心卖点不能超过 240 字")),
        ({"name": "杯", "source_url": 123}, ("p.source_url", "来源链接格式不正确")),
        ({"name": "杯", "source_url": "https://x/" + "a" * 2040}, ("p.source_url", "来源链接不能超过 2048 字符")),
    ]
    for raw, expected in cases:
        with pytest.raises(competitor_domain.FieldValidationError) as info:
            competitor_domain.normalize_product(raw, "p.")
        assert _field_error(info) == expected


def test_domain_normalize_product_drops_blank_optional_fields():
    product = competitor_domain.normalize_product({"name": " 杯子 ", "specs": "  ", "source_url": ""})

    assert product == {
        "name": "杯子",
        "quote": None,
        "specs": None,
        "selling_points": None,
        "source_url": None,
    }


def test_domain_normalize_extracted_tolerates_bad_quote_and_truncates():
    product = competitor_domain.normalize_extracted(
        {
            "name": "名" * 150,
            "quote": {"amount_minor": "x", "currency": "USD"},
            "specs": "s" * 300,
            "selling_points": "p" * 300,
        },
        "https://shop.example.com/p",
    )

    assert len(product["name"]) == competitor_domain.MAX_NAME
    assert product["quote"] is None
    assert len(product["specs"]) == competitor_domain.MAX_TEXT
    assert len(product["selling_points"]) == competitor_domain.MAX_TEXT
    assert product["source_url"] == "https://shop.example.com/p"

    with pytest.raises(competitor_domain.FieldValidationError) as info:
        competitor_domain.normalize_extracted({"specs": "500ml"}, "https://shop.example.com/p")
    assert _field_error(info) == ("name", "页面没有可识别的商品名称")


def test_domain_parse_model_json_unwraps_fence_and_rejects_non_object():
    assert competitor_domain.parse_model_json('```json\n{"name": "杯子"}\n```') == {"name": "杯子"}
    assert competitor_domain.parse_model_json('{"a": 1}') == {"a": 1}

    for text, message in (("不是 json", "模型返回的不是合法 JSON"), ("[1, 2]", "模型返回的 JSON 不是对象")):
        with pytest.raises(ValueError) as info:
            competitor_domain.parse_model_json(text)
        assert str(info.value) == message


def test_domain_normalize_analysis_filters_invalid_evidence_and_caveats():
    products = [
        {"name": "自家", "quote": {"amount_minor": 1999, "currency": "USD"}, "specs": "500ml", "selling_points": None},
        {"name": "竞品", "quote": None, "specs": "600ml", "selling_points": "轻盈"},
    ]
    raw = {
        "summary": " 对比结论 ",
        "strengths": [
            {
                "title": "价格",
                "detail": "自家更便宜",
                "evidence": [
                    {"product_index": 9, "field": "quote"},
                    {"product_index": 0, "field": "price"},
                    {"product_index": 0, "field": "quote"},
                    {"product_index": 0, "field": "quote"},
                    {"product_index": 0, "field": "selling_points"},
                    {"product_index": 0, "field": "specs"},
                ],
            },
            {"title": "  ", "detail": "无标题", "evidence": [{"product_index": 0, "field": "specs"}]},
            {"title": "无证据", "detail": "只有越界证据", "evidence": [{"product_index": 1, "field": "quote"}]},
            "不是对象",
        ],
        "opportunities": [
            {"title": "卖点", "detail": "对齐卖点", "evidence": [{"product_index": 1, "field": "selling_points"}]}
        ],
        "caveats": ["提示" if index % 2 == 0 else "  " for index in range(12)],
    }

    analysis = competitor_domain.normalize_analysis(raw, products)

    assert analysis["summary"] == "对比结论"
    assert len(analysis["strengths"]) == 1
    assert analysis["strengths"][0]["evidence"] == [
        {"product_index": 0, "field": "quote"},
        {"product_index": 0, "field": "specs"},
    ]
    assert analysis["opportunities"] == [
        {"title": "卖点", "detail": "对齐卖点", "evidence": [{"product_index": 1, "field": "selling_points"}]}
    ]
    assert analysis["caveats"] == ["提示"] * 6


def test_domain_normalize_analysis_requires_summary():
    with pytest.raises(ValueError) as info:
        competitor_domain.normalize_analysis({"summary": "  "}, [{"name": "自家"}])

    assert str(info.value) == "模型返回的分析缺少摘要"


def test_domain_build_comparisons_keeps_order_and_tolerates_non_dict():
    own = {"quote": {"amount_minor": 1999, "currency": "USD"}}
    comparisons = competitor_domain.build_comparisons(
        own,
        [
            {"name": "A", "quote": {"amount_minor": 2490, "currency": "USD"}},
            "坏数据",
            {"name": "C", "quote": None},
        ],
    )

    assert [item["competitor"] for item in comparisons][0]["name"] == "A"
    assert comparisons[0]["price_difference"] == {"status": "comparable", "delta_minor": 491}
    assert comparisons[1]["competitor"] == {}
    assert comparisons[1]["price_difference"] == {"status": "missing_quote", "delta_minor": None}
    assert comparisons[2]["price_difference"]["status"] == "missing_quote"


def test_domain_demo_analysis_without_competitors_falls_back_to_own_evidence():
    own = _product(amount_minor=1999, specs="容量 500ml", selling_points="防漏")

    analysis = competitor_domain.demo_analysis(own, [])

    assert "暂无竞品数据" in analysis["summary"]
    assert analysis["strengths"] and analysis["opportunities"] and analysis["caveats"]
    assert all(item["product_index"] == 0 for item in analysis["opportunities"][0]["evidence"])


def test_domain_demo_product_returns_independent_copy():
    first = competitor_domain.demo_product("https://example.com/1")
    first["quote"]["amount_minor"] = 1

    second = competitor_domain.demo_product("https://example.com/2")

    assert second["quote"]["amount_minor"] != 1
    assert second["source_url"] == "https://example.com/2"


def test_domain_extract_product_truncates_html_and_sends_extract_prompt(monkeypatch):
    captured: dict = {}

    def _fake(messages, temperature=0, cfg=None):
        captured["messages"] = messages
        captured["temperature"] = temperature
        return json.dumps({"name": "示例杯", "quote": {"amount_minor": 999, "currency": "USD"}, "specs": "500ml"})

    monkeypatch.setattr(competitor_domain, "call_llm_messages", _fake)

    product = competitor_domain.extract_product("<html>" + "x" * 70000, "https://shop.example.com/p")

    messages = captured["messages"]
    assert messages[0]["role"] == "system"
    assert messages[0]["content"].strip()
    assert len(messages[1]["content"]) == competitor_domain.EXTRACT_HTML_LIMIT
    assert captured["temperature"] == 0
    assert product["name"] == "示例杯"
    assert product["selling_points"] is None
    assert product["source_url"] == "https://shop.example.com/p"


def test_domain_analyze_products_serializes_products_for_model(monkeypatch):
    captured: dict = {}

    def _fake(messages, temperature=0, cfg=None):
        captured["messages"] = messages
        captured["temperature"] = temperature
        return json.dumps(
            {
                "summary": " 对比结论 ",
                "strengths": [{"title": "价格", "detail": "更低", "evidence": [{"product_index": 0, "field": "quote"}]}],
                "opportunities": [
                    {"title": "卖点", "detail": "前置", "evidence": [{"product_index": 1, "field": "specs"}]}
                ],
                "caveats": ["以商品页为准"],
            }
        )

    monkeypatch.setattr(competitor_domain, "call_llm_messages", _fake)
    own = _product(name="自家", amount_minor=1999, specs="500ml")

    result = competitor_domain.analyze_products(own, [_product(name="竞品", amount_minor=2490, specs="600ml")])

    payload = json.loads(captured["messages"][1]["content"])
    assert [item["name"] for item in payload] == ["自家", "竞品"]
    assert captured["temperature"] == 0.3
    assert result["summary"] == "对比结论"
    assert result["strengths"][0]["evidence"] == [{"product_index": 0, "field": "quote"}]


# ---------- OpenAPI ----------

def test_openapi_exposes_m8a_paths():
    paths = app.openapi()["paths"]

    for path in (
        "/api/v1/competitors/import",
        "/api/v1/competitors/compare",
        "/api/v1/ask",
        "/api/v1/tasks/{task_id}/trace",
    ):
        assert path in paths, f"OpenAPI 缺少路径 {path}"