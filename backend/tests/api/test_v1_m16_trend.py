"""M16：市场机会评分与市场机会指数聚合测试。

覆盖：评分专用列读写、演示规则给分范围、演示/真实流水线完成期落库与只算一次、
模型失败置空不阻塞、趋势「均值×20」与缺测 null / 全空数组、demo_overview 同公式、
任务详情暴露 opportunity_score，以及运行时提示词可读。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from app.agents import load_prompt
from app.domain import dashboard, pipeline
from app.domain.dashboard import BUSINESS_TZ, TREND_LABEL, TREND_UNIT
from app.domain.opportunity import demo_opportunity_score
from app.storage.repository import get_repository

# M24a：list_tasks 投影新增 workflow_version 键，轻量列表契约随之演进
LIST_KEYS = {"id", "status", "stage", "progress", "created", "info", "error", "demo", "workflow_version"}


def _day_ts(days_ago: int = 0) -> float:
    """业务时区某自然日 00:00 的时间戳。"""
    today = datetime.now(tz=BUSINESS_TZ).date()
    date = today - timedelta(days=days_ago)
    return datetime.combine(date, datetime.min.time(), tzinfo=BUSINESS_TZ).timestamp()


def _stub_agents(monkeypatch, score_impl, calls: list | None = None):
    """真实流水线各段与评分全部 stub，避免测试触达外部模型。"""

    # M24a：v2 流水线新增 product 段，stub 按契约补 product 关键字默认参数，v1 调用点不受影响
    def product_analysis(info, cfg=None):
        if calls is not None:
            calls.append("product")
        return "产品分析正文"

    def market_insight(info, cfg=None, product: str = ""):
        if calls is not None:
            calls.append("insight")
        return "\n".join("- 需求增长机会" for _ in range(6))

    def localize_listing(info, insight, cfg=None):
        if calls is not None:
            calls.append("listing")
        return "上架文案正文"

    def compliance_check(info, listing, cfg=None, word_result=None, review_context=None):
        if calls is not None:
            calls.append("compliance")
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
        if calls is not None:
            calls.append("quality")
        return "质检正文"

    def opportunity_score(insight, info, cfg=None):
        if calls is not None:
            calls.append("score")
        return score_impl(insight, info, cfg)

    monkeypatch.setattr(pipeline, "product_analysis", product_analysis)
    monkeypatch.setattr(pipeline, "market_insight", market_insight)
    monkeypatch.setattr(pipeline, "localize_listing", localize_listing)
    monkeypatch.setattr(pipeline, "compliance_check", compliance_check)
    monkeypatch.setattr(pipeline, "quality_check", quality_check)
    monkeypatch.setattr(pipeline, "opportunity_score", opportunity_score)


# ---------------------------------------------------------------------------
# 提示词与存储
# ---------------------------------------------------------------------------
def test_opportunity_prompt_is_readable():
    text = load_prompt("opportunity_score")
    assert isinstance(text, str) and text.strip()
    assert "JSON" in text.upper()


def test_repository_stores_score_in_dedicated_columns():
    repo = get_repository()
    task_id = repo.create_task()
    repo.update_task(task_id, opportunity_score=4, opportunity_reason="需求信号明确")

    task = repo.get_task(task_id)
    assert task["opportunity_score"] == 4
    assert task["opportunity_reason"] == "需求信号明确"
    assert "opportunity_score" not in task["result"]
    assert "opportunity_reason" not in task["result"]
    assert set(repo.list_tasks()[0]) == LIST_KEYS


# ---------------------------------------------------------------------------
# 演示规则评分
# ---------------------------------------------------------------------------
def test_demo_rule_score_bounds_and_shape():
    empty = demo_opportunity_score("")
    assert empty["demo"] is True
    assert isinstance(empty["score"], int) and 1 <= empty["score"] <= 5
    assert "演示" in empty["reason"]
    assert set(empty["dimensions"]) == {"demand", "competition", "timing", "moat", "unit_economics"}
    assert empty["recommendation"] in ("go", "cautious_go", "no_go")

    strong = "\n".join([
        "- 需求：目标用户有明确使用场景、复购与痛点，人群增长",
        "- 竞争：对手定价偏高，差异化空间在细分人群与价格带",
        "- 时机：现在政策变化带来窗口，趋势正在上升",
        "- 壁垒：供应链与品牌形成护城河，专利阻止抄袭",
        "- 单位经济：成本可控、定价有空间、毛利较高",
    ])
    strong_result = demo_opportunity_score(strong)
    assert strong_result["score"] == 5
    assert strong_result["recommendation"] == "go"
    assert all(value >= 4 for value in strong_result["dimensions"].values())

    mid = "\n".join("- 普通要点" for _ in range(3))
    assert demo_opportunity_score(mid)["score"] <= 2


# ---------------------------------------------------------------------------
# 完成期落库
# ---------------------------------------------------------------------------
def test_run_demo_pipeline_writes_score_once(monkeypatch):
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    calls: list[str] = []
    real_score = demo_opportunity_score

    def counting_score(insight):
        calls.append(insight)
        return real_score(insight)

    monkeypatch.setattr(pipeline, "demo_opportunity_score", counting_score)
    repo = get_repository()
    task_id = repo.create_task()

    pipeline.run_demo_pipeline(task_id)
    first = repo.get_task(task_id)
    assert first["status"] == "done"
    assert isinstance(first["opportunity_score"], int)
    assert 1 <= first["opportunity_score"] <= 5
    assert "演示" in first["opportunity_reason"]

    pipeline.run_demo_pipeline(task_id)
    assert len(calls) == 1
    assert repo.get_task(task_id)["opportunity_score"] == first["opportunity_score"]


def test_run_pipeline_writes_model_score(monkeypatch):
    _stub_agents(monkeypatch, lambda insight, info, cfg: {"score": 4, "reason": "竞争空间大"})
    repo = get_repository()
    task_id = repo.create_task()

    pipeline.run_pipeline(task_id, {"product": "保温杯"})

    task = repo.get_task(task_id)
    assert task["status"] == "done"
    assert task["opportunity_score"] == 4
    assert task["opportunity_reason"] == "竞争空间大"


def test_run_pipeline_score_failure_does_not_block_done(monkeypatch):
    def broken(insight, info, cfg):
        raise RuntimeError("模型不可用")

    _stub_agents(monkeypatch, broken)
    repo = get_repository()
    task_id = repo.create_task()

    pipeline.run_pipeline(task_id, {"product": "保温杯"})

    task = repo.get_task(task_id)
    assert task["status"] == "done"
    assert task["opportunity_score"] is None
    assert task["opportunity_reason"] == ""
    assert task["error"] == ""


def test_run_pipeline_skips_when_score_already_present(monkeypatch):
    repo = get_repository()
    task_id = repo.create_task()
    repo.update_task(task_id, opportunity_score=3, opportunity_reason="已有评分")

    def should_not_call(insight, info, cfg):
        raise AssertionError("已有评分不应重算")

    _stub_agents(monkeypatch, should_not_call)
    pipeline.run_pipeline(task_id, {"product": "保温杯"})

    task = repo.get_task(task_id)
    assert task["status"] == "done"
    assert task["opportunity_score"] == 3
    assert task["opportunity_reason"] == "已有评分"


# ---------------------------------------------------------------------------
# 市场机会指数聚合
# ---------------------------------------------------------------------------
def test_trend_averages_scores_and_scales_by_twenty():
    points = dashboard._build_trend(
        [
            {"created": _day_ts(0), "opportunity_score": 4},
            {"created": _day_ts(0), "opportunity_score": 3},
            {"created": _day_ts(0), "opportunity_score": 5},
        ],
        7,
    )
    assert len(points) == 7
    assert points[-1]["value"] == 80
    assert len({point["date"] for point in points}) == 7


def test_trend_missing_days_are_null():
    points = dashboard._build_trend(
        [
            {"created": _day_ts(0), "opportunity_score": 5},
            {"created": _day_ts(2), "opportunity_score": 1},
        ],
        7,
    )
    assert points[-1]["value"] == 100
    assert points[-3]["value"] == 20
    assert sum(1 for point in points if point["value"] is not None) == 2
    assert all(point["value"] is None for point in points[:-1] if point is not points[-3])


def test_trend_without_scores_is_empty():
    assert dashboard._build_trend(
        [
            {"created": _day_ts(0), "opportunity_score": None},
            {"created": _day_ts(1), "opportunity_score": 6},
        ],
        7,
    ) == []
    assert dashboard._build_trend([], 30) == []


def test_demo_overview_uses_same_formula():
    body = dashboard.demo_overview(7)
    expected = [
        demo_opportunity_score(dashboard._demo_insight(offset))["score"] * 20
        for offset in range(6, -1, -1)
    ]
    assert body["trend"]["label"] == TREND_LABEL
    assert body["trend"]["unit"] == TREND_UNIT
    assert [point["value"] for point in body["trend"]["points"]] == expected
    assert all(point["value"] is not None for point in body["trend"]["points"])


# ---------------------------------------------------------------------------
# 任务详情
# ---------------------------------------------------------------------------
def test_task_detail_exposes_opportunity_score(client):
    repo = get_repository()
    task_id = repo.create_task(owner_id="visitor")
    repo.update_task(task_id, opportunity_score=5, opportunity_reason="验证充分")

    resp = client.get(f"/api/v1/tasks/{task_id}")

    assert resp.status_code == 200
    assert resp.json()["task"]["opportunity_score"] == 5