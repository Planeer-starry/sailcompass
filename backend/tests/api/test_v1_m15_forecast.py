"""M15 第3轮：销量预测（演示版）测试。

覆盖：demo/limitations/sources/estimate 的诚实约束、decision 仅 watch|hold、
candidates 结构与类目规范值、别名映射、输入校验、无匹配返回空数组。
"""
import pytest
from fastapi.testclient import TestClient

from app.domain.catalog import CATEGORIES
from app.main import app

PATH = "/api/v1/sales-forecasts/analyze"
CATEGORY_CODES = {item.code for item in CATEGORIES}


def _client() -> TestClient:
    return TestClient(app, base_url="http://testserver")


def _body(**overrides) -> dict:
    data = {"market": "美国", "platform": "Amazon", "horizon_days": 30, "query": ""}
    data.update(overrides)
    return data


def test_demo_true_and_limitations_present():
    with _client() as client:
        resp = client.post(PATH, json=_body())
    body = resp.json()
    assert resp.status_code == 200
    assert body["demo"] is True
    assert body["limitations"]
    assert any("无店铺授权成交数据源" in item for item in body["limitations"])


def test_sources_empty_and_no_fake_url():
    with _client() as client:
        resp = client.post(PATH, json=_body())
    assert resp.json()["sources"] == []


def test_candidates_structure_and_decisions():
    with _client() as client:
        resp = client.post(PATH, json=_body())
    candidates = resp.json()["candidates"]
    assert 0 < len(candidates) <= 8
    for item in candidates:
        assert set(item) == {
            "id", "product", "category", "decision", "reason", "risk",
            "next_step", "source_ids", "estimate",
        }
        assert item["decision"] in ("watch", "hold")
        assert item["estimate"] is None
        assert item["source_ids"] == []
        assert item["category"] in CATEGORY_CODES
        assert item["reason"] and item["risk"] and item["next_step"]


def test_window_and_scope():
    with _client() as client:
        resp = client.post(PATH, json=_body(horizon_days=60))
    body = resp.json()
    assert body["scope"] == {"market": "美国", "platform": "Amazon"}
    assert set(body["window"]) == {"from", "to"}
    assert body["window"]["from"] < body["window"]["to"]


def test_alias_mapping_to_catalog_values():
    with _client() as client:
        resp = client.post(PATH, json=_body(market="US", platform="亚马逊", horizon_days=90))
    body = resp.json()
    assert resp.status_code == 200
    assert body["scope"] == {"market": "美国", "platform": "Amazon"}


@pytest.mark.parametrize(
    "payload",
    [
        {"market": "", "platform": "Amazon", "horizon_days": 30},
        {"market": "美国", "platform": "", "horizon_days": 30},
        {"market": "美国", "platform": "Amazon", "horizon_days": 14},
        {"market": "美国", "platform": "Amazon", "horizon_days": 30, "query": "x" * 121},
    ],
)
def test_invalid_input_returns_400(payload):
    with _client() as client:
        resp = client.post(PATH, json=payload)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_unknown_market_rejected():
    with _client() as client:
        resp = client.post(PATH, json=_body(market="火星站"))
    assert resp.status_code == 400


def test_no_match_returns_empty_candidates():
    with _client() as client:
        resp = client.post(PATH, json=_body(query="完全不存在的关键词xyz"))
    assert resp.status_code == 200
    assert resp.json()["candidates"] == []