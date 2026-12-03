"""M20：市场机会评分五维度改造测试。

覆盖：新提示词（五维度 + recommendation + uncertain）、新五维度 JSON 解析、
recommendation（go / cautious_go / no_go）与 uncertain 解析、缺字段与非法值降级、
score 越界夹取与非法拒绝、演示规则五维度分布、流水线落库 recommendation、
仓储读写与任务详情透出。
"""
from __future__ import annotations

import json

from app.agents import load_prompt
from app.agents.pipeline_agents import _parse_opportunity_score
from app.domain import pipeline
from app.domain.opportunity import demo_opportunity_score
from app.storage.repository import get_repository

DIMENSION_KEYS = {"demand", "competition", "timing", "moat", "unit_economics"}
RECOMMENDATIONS = {"go", "cautious_go", "no_go"}


def _payload(**overrides) -> str:
    data = {
        "score": 4,
        "recommendation": "cautious_go",
        "reason": "需求明确但竞争待确认",
        "dimensions": {"demand": 4, "competition": 3, "timing": 4, "moat": 3, "unit_economics": 3},
        "uncertain": ["竞品价格待确认", "认证适用性待确认"],
    }
    data.update(overrides)
    return json.dumps(data, ensure_ascii=False)


def _stub_agents(monkeypatch, score_impl):
    # M24a：v2 流水线新增 product 段，stub 按契约补 product_analysis 与 product 关键字默认参数
    def product_analysis(info, cfg=None):
        return "产品分析正文"

    def market_insight(info, cfg=None, product: str = ""):
        return "\n".join("- 需求增长机会" for _ in range(6))

    def localize_listing(info, insight, cfg=None):
        return "上架文案正文"

    def compliance_check(info, listing, cfg=None, word_result=None, review_context=None):
        rows = [{"item": "CE 认证", "risk_level": "红", "basis": "b", "action": "a"}]
        # M27：v2 初次生成按 C-REVIEW-GEN@1 三元组签名返回（checks 不含 version）；旧路径二元组不变
        if review_context is not None:
            checks = {
                sec: {"status": "manual_review", "summary": "测试桩无核验依据，需人工核验"}
                for sec in ("product", "insight", "listing")
            }
            return rows, "raw", checks
        return rows, "raw"

    def quality_check(info, insight, listing, rows, cfg=None):
        return "质检正文"

    def opportunity_score(insight, info, cfg=None):
        return score_impl(insight, info, cfg)

    monkeypatch.setattr(pipeline, "product_analysis", product_analysis)
    monkeypatch.setattr(pipeline, "market_insight", market_insight)
    monkeypatch.setattr(pipeline, "localize_listing", localize_listing)
    monkeypatch.setattr(pipeline, "compliance_check", compliance_check)
    monkeypatch.setattr(pipeline, "quality_check", quality_check)
    monkeypatch.setattr(pipeline, "opportunity_score", opportunity_score)


# ---------------------------------------------------------------------------
# 提示词
# ---------------------------------------------------------------------------
def test_prompt_declares_five_dimensions_and_recommendation():
    text = load_prompt("opportunity_score")
    for key in DIMENSION_KEYS:
        assert key in text
    assert "recommendation" in text
    assert "cautious_go" in text and "no_go" in text
    assert "uncertain" in text


# ---------------------------------------------------------------------------
# 解析：新维度 / recommendation / uncertain
# ---------------------------------------------------------------------------
def test_parse_new_dimensions_and_recommendation():
    result = _parse_opportunity_score(_payload())
    assert result is not None
    assert result["score"] == 4
    assert set(result["dimensions"]) == DIMENSION_KEYS
    assert result["recommendation"] == "cautious_go"
    assert result["uncertain"] == ["竞品价格待确认", "认证适用性待确认"]


def test_parse_recommendation_accepts_all_valid_values():
    for rec in RECOMMENDATIONS:
        result = _parse_opportunity_score(_payload(recommendation=rec))
        assert result is not None and result["recommendation"] == rec


def test_parse_invalid_recommendation_degrades_to_none():
    result = _parse_opportunity_score(_payload(recommendation="maybe"))
    assert result is not None
    assert result["recommendation"] is None


def test_parse_missing_recommendation_degrades_to_none():
    data = json.loads(_payload())
    data.pop("recommendation")
    result = _parse_opportunity_score(json.dumps(data, ensure_ascii=False))
    assert result is not None and result["recommendation"] is None


def test_parse_missing_dimensions_degrades_to_empty():
    data = json.loads(_payload())
    data.pop("dimensions")
    result = _parse_opportunity_score(json.dumps(data, ensure_ascii=False))
    assert result is not None and result["dimensions"] == {}


def test_parse_uncertain_non_list_degrades_to_empty():
    result = _parse_opportunity_score(_payload(uncertain="oops"))
    assert result is not None and result["uncertain"] == []


def test_parse_invalid_score_returns_none():
    assert _parse_opportunity_score(_payload(score="abc")) is None
    assert _parse_opportunity_score(_payload(score=True)) is None
    data = json.loads(_payload())
    data.pop("score")
    assert _parse_opportunity_score(json.dumps(data, ensure_ascii=False)) is None


def test_parse_clamps_out_of_range_score():
    assert _parse_opportunity_score(_payload(score=9))["score"] == 5
    assert _parse_opportunity_score(_payload(score=0))["score"] == 1


# ---------------------------------------------------------------------------
# 演示规则
# ---------------------------------------------------------------------------
def test_demo_rule_has_five_dimensions_and_valid_recommendation():
    text = "\n".join([
        "- 需求：目标用户有明确使用场景、复购与痛点，人群增长",
        "- 竞争：对手定价偏高，差异化空间在细分人群与价格带",
        "- 时机：现在政策变化带来窗口，趋势正在上升",
        "- 壁垒：供应链与品牌形成护城河，专利阻止抄袭",
        "- 单位经济：成本可控、定价有空间、毛利较高",
    ])
    result = demo_opportunity_score(text)
    assert set(result["dimensions"]) == DIMENSION_KEYS
    assert result["score"] == 5
    assert result["recommendation"] in RECOMMENDATIONS


def test_demo_rule_empty_is_low_score():
    result = demo_opportunity_score("")
    assert result["score"] == 1
    assert result["recommendation"] == "no_go"


# ---------------------------------------------------------------------------
# 落库与透出
# ---------------------------------------------------------------------------
def test_demo_pipeline_writes_recommendation(monkeypatch):
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    repo = get_repository()
    task_id = repo.create_task()
    pipeline.run_demo_pipeline(task_id)
    task = repo.get_task(task_id)
    assert task["status"] == "done"
    assert task["opportunity_recommendation"] in RECOMMENDATIONS


def test_run_pipeline_writes_recommendation(monkeypatch):
    _stub_agents(monkeypatch, lambda insight, info, cfg: {
        "score": 4,
        "reason": "需求与单位经济成立",
        "recommendation": "go",
        "dimensions": {"demand": 4, "competition": 3, "timing": 4, "moat": 3, "unit_economics": 4},
        "uncertain": [],
    })
    repo = get_repository()
    task_id = repo.create_task()
    pipeline.run_pipeline(task_id, {"product": "保温杯"})
    task = repo.get_task(task_id)
    assert task["status"] == "done"
    assert task["opportunity_score"] == 4
    assert task["opportunity_recommendation"] == "go"


def test_run_pipeline_score_failure_clears_recommendation(monkeypatch):
    def broken(insight, info, cfg):
        raise RuntimeError("模型不可用")

    _stub_agents(monkeypatch, broken)
    repo = get_repository()
    task_id = repo.create_task()
    pipeline.run_pipeline(task_id, {"product": "保温杯"})
    task = repo.get_task(task_id)
    assert task["status"] == "done"
    assert task["opportunity_score"] is None
    assert task["opportunity_recommendation"] == ""


def test_repository_stores_and_reads_recommendation():
    repo = get_repository()
    task_id = repo.create_task()
    repo.update_task(
        task_id,
        opportunity_score=4,
        opportunity_reason="r",
        opportunity_recommendation="go",
    )
    task = repo.get_task(task_id)
    assert task["opportunity_score"] == 4
    assert task["opportunity_recommendation"] == "go"


def test_task_detail_exposes_recommendation(client):
    repo = get_repository()
    task_id = repo.create_task(owner_id="visitor")
    repo.update_task(
        task_id,
        opportunity_score=4,
        opportunity_reason="r",
        opportunity_recommendation="cautious_go",
    )
    resp = client.get(f"/api/v1/tasks/{task_id}")
    assert resp.status_code == 200
    assert resp.json()["task"]["opportunity_recommendation"] == "cautious_go"