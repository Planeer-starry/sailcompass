"""M13 竞品契约细化验收：导入错误码细分 / 对比价差三态 / 报告上下文 / SSE 新结构。

默认 client 走演示模式；导入与需要真实模型的用例用 REAL_LLM_HEADERS 切到请求级配置，
并把抓取与模型调用全部 monkeypatch，禁止真实外网。
"""
from __future__ import annotations

import json

import pytest

from app.api.v1 import competitors as competitors_api
from app.domain import competitors as competitor_domain
from app.security_net import UnsafePageError
from app.storage.repository import get_repository

REAL_LLM_HEADERS = {
    "X-Force-Mode": "",
    "X-LLM-Base-Url": "https://llm.invalid/v1",
    "X-LLM-Key": "test-key",
    "X-LLM-Model": "test-model",
}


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


def _patch_fetch(monkeypatch, final_url: str = "https://shop.example.com/final"):
    def _fake(url, allow_http=False):
        return final_url, "<html>product</html>"

    monkeypatch.setattr(competitors_api, "safe_fetch_page", _fake)


def _patch_model(monkeypatch, payload, captured: dict | None = None):
    def _fake(messages, temperature=0, cfg=None):
        if captured is not None:
            captured["messages"] = messages
            captured["temperature"] = temperature
        return payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)

    monkeypatch.setattr(competitor_domain, "call_llm_messages", _fake)


def _sse_events(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.split("\n\n"):
        event = None
        data = None
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[len("event: "):]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: "):])
        if event is not None:
            events.append((event, data))
    return events


def _seed_report(insight: str, product: str = "自家杯") -> str:
    repo = get_repository()
    task_id = repo.create_task()
    repo.update_task(
        task_id,
        info={
            "product": product,
            "category": "家居",
            "platform": "Amazon",
            "market": "美国",
            "languages": ["en"],
        },
        result={
            "insight": insight,
            "listing": "listing 正文内容",
            "quality": "quality 正文内容",
            "compliance": [],
            "demo": False,
        },
    )
    return task_id


_VALID_ANALYSIS = {
    "summary": "结合对比资料的分析",
    "strengths": [{"title": "价格", "detail": "自家更低", "evidence": [{"product_index": 0, "field": "quote"}]}],
    "opportunities": [{"title": "卖点", "detail": "前置卖点", "evidence": [{"product_index": 1, "field": "specs"}]}],
    "caveats": ["以商品页为准"],
}


# ---------- A 组：竞品链接导入 ----------

def test_import_partial_fields_missing_are_null(client, monkeypatch):
    _patch_fetch(monkeypatch)
    _patch_model(monkeypatch, {"name": "只有名称的杯子"})

    resp = _import(client, "https://shop.example.com/p", REAL_LLM_HEADERS)

    assert resp.status_code == 200, resp.text
    product = resp.json()["product"]
    assert product["name"] == "只有名称的杯子"
    assert product["quote"] is None
    assert product["specs"] is None
    assert product["selling_points"] is None
    assert product["source_url"] == "https://shop.example.com/final"


def test_import_missing_currency_yields_null_quote(client, monkeypatch):
    _patch_fetch(monkeypatch)
    _patch_model(monkeypatch, {"name": "杯子", "quote": {"amount_minor": 1234}})

    resp = _import(client, "https://shop.example.com/p", REAL_LLM_HEADERS)

    assert resp.status_code == 200, resp.text
    assert resp.json()["product"]["quote"] is None


def test_import_non_product_page_returns_422(client, monkeypatch):
    _patch_fetch(monkeypatch)
    _patch_model(monkeypatch, "抱歉，这不是商品页")

    resp = _import(client, "https://shop.example.com/p", REAL_LLM_HEADERS)

    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["code"] == "PRODUCT_DATA_UNAVAILABLE"


@pytest.mark.parametrize(
    ("kind", "status", "code"),
    [("network", 502, "UPSTREAM_ERROR"), ("timeout", 504, "UPSTREAM_TIMEOUT")],
)
def test_import_upstream_errors_returns_502_or_504(client, monkeypatch, kind, status, code):
    def _boom(url, allow_http=False):
        raise UnsafePageError("上游异常", kind=kind)

    monkeypatch.setattr(competitors_api, "safe_fetch_page", _boom)

    resp = _import(client, "https://shop.example.com/p", REAL_LLM_HEADERS)

    assert resp.status_code == status, resp.text
    assert resp.json()["error"]["code"] == code


def test_import_page_not_found_returns_404(client, monkeypatch):
    def _boom(url, allow_http=False):
        raise UnsafePageError("页面返回异常状态 404", kind="http", status=404)

    monkeypatch.setattr(competitors_api, "safe_fetch_page", _boom)

    resp = _import(client, "https://shop.example.com/p", REAL_LLM_HEADERS)

    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "PRODUCT_NOT_FOUND"


def test_import_forbidden_returns_403(client, monkeypatch):
    def _boom(url, allow_http=False):
        raise UnsafePageError("页面返回异常状态 403", kind="http", status=403)

    monkeypatch.setattr(competitors_api, "safe_fetch_page", _boom)

    resp = _import(client, "https://shop.example.com/p", REAL_LLM_HEADERS)

    assert resp.status_code == 403, resp.text
    assert resp.json()["error"]["code"] == "ACCESS_DENIED"


def test_import_accepts_http_url(client, monkeypatch):
    captured: dict = {}

    def _fake(url, allow_http=False):
        captured["url"] = url
        captured["allow_http"] = allow_http
        return "http://shop.example.com/final", "<html>product</html>"

    monkeypatch.setattr(competitors_api, "safe_fetch_page", _fake)
    _patch_model(monkeypatch, {"name": "http 杯子"})

    resp = _import(client, "http://shop.example.com/p", REAL_LLM_HEADERS)

    assert resp.status_code == 200, resp.text
    assert captured["allow_http"] is True
    assert captured["url"] == "http://shop.example.com/p"


def test_import_url_too_long_returns_400(client):
    resp = _import(client, "https://shop.example.com/" + "a" * 2050, REAL_LLM_HEADERS)

    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "UNSAFE_URL"


# ---------- B 组：竞品对比与价差 ----------

def test_compare_blank_competitor_name_details_field(client):
    resp = _compare(client, competitors=[_product(name="   ")])

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "competitors[0].name"


def test_compare_blank_own_name_details_field(client):
    resp = _compare(client, own_product=_product(name="  "))

    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["details"]["field"] == "own_product.name"


@pytest.mark.parametrize("count", [0, 5])
def test_compare_competitor_count_bounds(client, count):
    competitors = [_product(name=f"竞品 {index}", amount_minor=2000 + index) for index in range(count)]

    resp = _compare(client, competitors=competitors)

    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["details"]["field"] == "competitors"


def test_compare_zero_price_is_accepted(client):
    resp = _compare(
        client,
        own_product=_product(amount_minor=0),
        competitors=[_product(name="竞品 A", amount_minor=0)],
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["own_product"]["quote"] == {"amount_minor": 0, "currency": "USD"}
    assert body["comparisons"][0]["price_difference"] == {"status": "comparable", "delta_minor": 0}


def test_compare_float_amount_rejected_with_field_path(client):
    own = _product()
    own["quote"] = {"amount_minor": 24.99, "currency": "USD"}

    resp = _compare(client, own_product=own)

    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["details"]["field"] == "own_product.quote"


def test_compare_integer_minor_units_preserved(client):
    resp = _compare(
        client,
        own_product=_product(amount_minor=2499),
        competitors=[_product(name="竞品 A", amount_minor=2499)],
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["own_product"]["quote"] == {"amount_minor": 2499, "currency": "USD"}
    assert body["comparisons"][0]["price_difference"] == {"status": "comparable", "delta_minor": 0}


def test_compare_jpy_uses_integer_yen(client):
    resp = _compare(
        client,
        own_product=_product(amount_minor=1500, currency="JPY"),
        competitors=[_product(name="竞品 A", amount_minor=1800, currency="JPY")],
    )

    assert resp.status_code == 200, resp.text
    difference = resp.json()["comparisons"][0]["price_difference"]
    assert difference == {"status": "comparable", "delta_minor": 300}


def test_compare_same_price_delta_zero(client):
    resp = _compare(
        client,
        own_product=_product(amount_minor=1999, currency="USD"),
        competitors=[_product(name="竞品 A", amount_minor=1999, currency="USD")],
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["comparisons"][0]["price_difference"] == {"status": "comparable", "delta_minor": 0}


def test_compare_own_lower_yields_positive_delta(client):
    resp = _compare(
        client,
        own_product=_product(amount_minor=1999, currency="USD"),
        competitors=[_product(name="竞品 A", amount_minor=2489, currency="USD")],
    )

    assert resp.status_code == 200, resp.text
    difference = resp.json()["comparisons"][0]["price_difference"]
    assert difference == {"status": "comparable", "delta_minor": 490}
    assert difference["delta_minor"] > 0


def test_compare_missing_quote_status(client):
    resp = _compare(client, own_product=_product(amount_minor=None))

    assert resp.status_code == 200, resp.text
    assert resp.json()["comparisons"][0]["price_difference"] == {"status": "missing_quote", "delta_minor": None}


def test_compare_currency_mismatch_status(client):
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


def test_compare_invalid_source_url_scheme_details_field(client):
    own = _product()
    own["source_url"] = "ftp://shop.example.com/p"

    resp = _compare(client, own_product=own)

    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["details"]["field"] == "own_product.source_url"


def test_compare_specs_too_long_details_field(client):
    own = _product()
    own["specs"] = "长" * 241

    resp = _compare(client, own_product=own)

    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["details"]["field"] == "own_product.specs"


def test_compare_keeps_competitor_order(client):
    resp = _compare(
        client,
        competitors=[
            _product(name="竞品 1", amount_minor=1001),
            _product(name="竞品 2", amount_minor=1002),
            _product(name="竞品 3", amount_minor=1003),
        ],
    )

    assert resp.status_code == 200, resp.text
    names = [item["competitor"]["name"] for item in resp.json()["comparisons"]]
    assert names == ["竞品 1", "竞品 2", "竞品 3"]


def test_compare_evidence_indexes_own_zero_competitors_from_one(client):
    resp = _compare(client)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    products = [body["own_product"], *[item["competitor"] for item in body["comparisons"]]]
    for group in ("strengths", "opportunities"):
        for finding in body["analysis"][group]:
            for evidence in finding["evidence"]:
                assert 0 <= evidence["product_index"] < len(products)
                assert products[evidence["product_index"]][evidence["field"]] is not None
    assert any(
        evidence["product_index"] >= 1
        for finding in body["analysis"]["opportunities"]
        for evidence in finding["evidence"]
    )


# ---------- C 组：报告上下文导入 ----------

def test_compare_with_report_context_uses_report_content(client, monkeypatch):
    task_id = _seed_report(insight="报告洞察：竞品普遍用 304 不锈钢")
    captured: dict = {}
    _patch_model(monkeypatch, _VALID_ANALYSIS, captured)

    resp = _compare(
        client,
        headers=REAL_LLM_HEADERS,
        competitors=[_product(name="竞品 A", amount_minor=2490, specs="304 不锈钢")],
        report_context={"task_id": task_id},
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is False
    assert body["analysis"]["summary"] == _VALID_ANALYSIS["summary"]
    user_content = captured["messages"][1]["content"]
    assert "report_context" in user_content
    assert "报告洞察：竞品普遍用 304 不锈钢" in user_content


def test_compare_report_context_missing_task_returns_404(client):
    resp = _compare(client, headers=REAL_LLM_HEADERS, report_context={"task_id": "task-not-exist"})

    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_compare_without_report_context_sends_plain_products(client, monkeypatch):
    captured: dict = {}
    _patch_model(monkeypatch, _VALID_ANALYSIS, captured)

    resp = _compare(client, headers=REAL_LLM_HEADERS)

    assert resp.status_code == 200, resp.text
    user_content = captured["messages"][1]["content"]
    assert "report_context" not in user_content
    payload = json.loads(user_content)
    assert isinstance(payload, list)
    assert [item["name"] for item in payload][0] == "自家 304 保温杯"


# ---------- 流式与 JSON 双模式 ----------

def test_compare_sse_done_event_has_new_structure(client):
    resp = client.post(
        "/api/v1/competitors/compare",
        json={
            "own_product": _product(amount_minor=1999),
            "competitors": [_product(name="竞品 A", amount_minor=2490)],
            "analyze": True,
        },
        headers={"Accept": "text/event-stream"},
    )

    assert resp.status_code == 200, resp.text
    events = _sse_events(resp.text)
    assert any(event == "summary_delta" for event, _ in events)
    done_payloads = [data for event, data in events if event == "done"]
    assert done_payloads, resp.text
    done = done_payloads[-1]
    assert {"own_product", "comparisons", "analysis", "demo"}.issubset(done)
    assert done["comparisons"][0]["price_difference"]["status"] in {
        "comparable",
        "missing_quote",
        "currency_mismatch",
    }


def test_compare_json_mode_returns_new_structure(client):
    resp = _compare(client)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert {"own_product", "comparisons", "analysis", "demo"}.issubset(body)
    assert body["comparisons"][0]["competitor"]["name"] == "竞品 A"