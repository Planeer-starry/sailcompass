"""M27 合规核验（compliance_review）v1 API 测试。

覆盖契约 C-REVIEW-STORE@1 / C-REVIEW-GEN@1 / C-REVIEW-RECHECK@1 / C-REVIEW-STALE@1 /
C-REVIEW-API@1 的验收点：初次 pending、完成后 current、三 checks 结构、改写三段各自置
stale、回退置 stale、重试重算置 stale、recheck 恢复 current、recheck 期间版本变化 409
零写入、跨段矛盾入风险明细、导出 pending/stale 422 正确 message、current+红黄未处理 422、
v1 任务不受影响、演示模式有 review、product 段改写放开。

v1 语义按 C-TEST-ADAPT@1 用 update_task(workflow_version=1) 显式降级构造。
"""
from __future__ import annotations

import pytest

from app.domain import compliance as compliance_domain
from app.domain import pipeline
from app.demo.builder import demo_compliance_review as builder_demo_review
from app.storage import memory as task_manager
from app.storage.repository import get_repository

INFO = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时",
    "params": "500ml",
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}

CLEAN_ROWS = [
    {"item": "标签", "risk_level": "绿", "basis": "b", "action": "a", "need_verify": "否", "action_status": "待处理"},
]


@pytest.fixture(autouse=True)
def _no_demo_delay(monkeypatch):
    """演示流水线每段 0.6s 的模拟耗时对断言无意义，压到 0 让用例快速执行。"""
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)


# ---------------------------------------------------------------------------
# 种子辅助
# ---------------------------------------------------------------------------
def _seed_demo_done() -> str:
    """创建 v2 任务并同步跑完演示流水线：done、五段齐全、review=current。"""
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO))
    pipeline.run_demo_pipeline(task_id)
    return task_id


def _seed_v1_clean_done() -> str:
    """创建 v1 降级任务：四段齐全、合规行全绿（pending==0），review 为 None。"""
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO), workflow_version=1)
    task_manager.update_task(task_id, status="done")
    task_manager.append_result(
        task_id,
        insight="洞察正文",
        listing="文案正文",
        compliance=CLEAN_ROWS,
        quality="质检正文",
    )
    for section in ("insight", "listing", "compliance", "quality"):
        task_manager.set_current_version(task_id, section, 1)
    return task_id


def _mark_stale_by_revise(client, task_id: str, section: str = "listing") -> dict:
    """通过演示改写把 review 从 current 置为 stale（同时推进该段版本）。"""
    resp = client.patch(
        f"/api/v1/tasks/{task_id}/sections/{section}",
        json={"instruction": "再强调一下保温时长"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _resolve_all_pending(client, task_id: str) -> None:
    """把当前版所有红黄待处理合规行逐条确认为「已确认」。"""
    rows = client.get(f"/api/v1/tasks/{task_id}").json()["task"]["compliance_rows"]
    for row in rows:
        if row["risk_level"] in ("红", "黄") and row["action_status"] == "待处理":
            resp = client.patch(
                f"/api/v1/tasks/{task_id}/compliance/{row['row_key']}",
                json={"status": "已确认"},
            )
            assert resp.status_code == 200, resp.text


def _stub_real_agents(monkeypatch, checks: dict, capture: dict | None = None, rows: list | None = None):
    """真实流水线五段与评分全部 stub；compliance 段按 review_context 返回三元组/二元组。"""

    def product_analysis(info, cfg=None):
        return "产品分析正文"

    def market_insight(info, cfg=None, product: str = ""):
        return "洞察正文"

    def localize_listing(info, insight, cfg=None):
        return "文案正文"

    def compliance_check(info, listing, cfg=None, word_result=None, review_context=None):
        if capture is not None:
            capture["review_context"] = review_context
        compliance_rows = rows if rows is not None else [
            {"item": "标签", "risk_level": "绿", "basis": "b", "action": "a"},
        ]
        if review_context is not None:
            # M27：v2 初次生成按 C-REVIEW-GEN@1 三元组签名返回（checks 不含 version）
            return compliance_rows, "raw", checks
        return compliance_rows, "raw"

    def quality_check(info, insight, listing, rows_value, cfg=None):
        return "质检正文"

    def opportunity_score(insight, info, cfg=None):
        return {"score": 3, "reason": "需求成立", "recommendation": "cautious_go"}

    monkeypatch.setattr(pipeline, "product_analysis", product_analysis)
    monkeypatch.setattr(pipeline, "market_insight", market_insight)
    monkeypatch.setattr(pipeline, "localize_listing", localize_listing)
    monkeypatch.setattr(pipeline, "compliance_check", compliance_check)
    monkeypatch.setattr(pipeline, "quality_check", quality_check)
    monkeypatch.setattr(pipeline, "opportunity_score", opportunity_score)


def _default_checks(status_by_section: dict | None = None) -> dict:
    """构造不含 version 的三检查（status 由用例覆盖，默认与演示规则一致）。"""
    base = {"product": "pass", "insight": "manual_review", "listing": "manual_review"}
    base.update(status_by_section or {})
    return {sec: {"status": status, "summary": "核验摘要"} for sec, status in base.items()}


def _detail(client, task_id: str) -> dict:
    resp = client.get(f"/api/v1/tasks/{task_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()["task"]


# ---------------------------------------------------------------------------
# R1：详情返回 compliance_review 数据结构
# ---------------------------------------------------------------------------
def test_detail_review_pending_before_any_check(client):
    # 场景：v2 任务创建且尚未核验 → 详情返回 state="pending"、checks={}（C-REVIEW-API@1）
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO))

    task = _detail(client, task_id)

    assert task["workflow_version"] == 2
    assert task["compliance_review"] == {"state": "pending", "checks": {}}


def test_v1_task_detail_review_is_null(client):
    # 场景：v1 降级任务详情 compliance_review 为 null（C-REVIEW-API@1 / R1）
    task_id = _seed_v1_clean_done()

    task = _detail(client, task_id)

    assert task["workflow_version"] == 1
    assert task["compliance_review"] is None


# ---------------------------------------------------------------------------
# R2：核验生成（演示规则 + 真实三元组）
# ---------------------------------------------------------------------------
def test_demo_done_review_current_with_three_checks(client):
    # 场景：演示流水线完成后 review 置 current，checks 三段齐全且每段含 status/summary/version
    task_id = _seed_demo_done()

    task = _detail(client, task_id)
    review = task["compliance_review"]

    assert task["status"] == "done"
    assert review["state"] == "current"
    assert set(review["checks"]) == {"product", "insight", "listing"}
    for check in review["checks"].values():
        assert set(check) == {"status", "summary", "version"}
        assert check["status"] in ("pass", "risk", "manual_review")
        assert check["summary"].strip()


def test_demo_review_statuses_follow_demo_rules(client):
    # 场景：演示规则核验结论——product=pass、insight/listing=manual_review，不编造 pass
    task_id = _seed_demo_done()

    checks = _detail(client, task_id)["compliance_review"]["checks"]

    assert checks["product"]["status"] == "pass"
    assert "保温杯" in checks["product"]["summary"]
    assert checks["insight"]["status"] == "manual_review"
    assert checks["listing"]["status"] == "manual_review"


def test_demo_review_versions_match_section_versions(client):
    # 场景：三 checks 的 version 与各段当前版本一致（demo 初次均为 1）
    task_id = _seed_demo_done()
    repo = get_repository()

    checks = _detail(client, task_id)["compliance_review"]["checks"]

    for section in ("product", "insight", "listing"):
        assert checks[section]["version"] == repo.get_current_version(task_id, section)


def test_demo_snapshot_carries_checks(client):
    # 场景：演示流水线写快照时附带三检查（checks_json），与任务 review.checks 一致（C-REVIEW-STORE@1）
    # M28（C-TEST-ADAPT@1）：快照段集按任务版本——v2 任务为四新段，改用 snapshot_sections_for(2)
    task_id = _seed_demo_done()
    repo = get_repository()

    review = _detail(client, task_id)["compliance_review"]
    snap = repo.get_compliance_snapshot(
        task_id,
        {sec: repo.get_current_version(task_id, sec) for sec in pipeline.snapshot_sections_for(2)},
    )

    assert snap is not None
    assert snap["checks"] == review["checks"]


def test_real_pipeline_writes_current_review(monkeypatch):
    # 场景：真实流水线 v2 初次生成以三元组签名调用 compliance_check 并写 current review（C-REVIEW-GEN@1）
    checks = _default_checks()
    _stub_real_agents(monkeypatch, checks)
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO))

    pipeline.run_pipeline(task_id, dict(INFO))

    task = task_manager.get_task(task_id)
    assert task["status"] == "done"
    review = task["compliance_review"]
    assert review["state"] == "current"
    for section in ("product", "insight", "listing"):
        assert review["checks"][section]["status"] == checks[section]["status"]
        assert review["checks"][section]["version"] == task_manager.get_current_version(task_id, section)
    # 快照同样携带该次核验的三检查（M28：段集按任务版本，v2 为四新段）
    snap = get_repository().get_compliance_snapshot(
        task_id,
        {sec: task_manager.get_current_version(task_id, sec) for sec in pipeline.snapshot_sections_for(2)},
    )
    assert snap["checks"] == review["checks"]


def test_real_pipeline_review_context_receives_section_texts(monkeypatch):
    # 场景：真实流水线核验时把 product/insight 实际正文传入 review_context（listing 经 listing 参数已有）
    capture: dict = {}
    _stub_real_agents(monkeypatch, _default_checks(), capture=capture)
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO))

    pipeline.run_pipeline(task_id, dict(INFO))

    assert capture["review_context"] == {"product": "产品分析正文", "insight": "洞察正文"}


def test_cross_section_contradiction_in_rows_and_check_risk(monkeypatch):
    # 场景：跨段矛盾写入风险明细（rows 含矛盾行），对应段 check 置 risk、state 保持 current
    contradiction_row = [{
        "item": "跨段矛盾：卖点承诺与洞察结论不一致",
        "risk_level": "红",
        "basis": "listing 承诺「保温 24 小时」，insight 仅支持「保温 12 小时」",
        "action": "统一口径后再导出",
        "need_verify": "是",
    }]
    checks = _default_checks({"listing": "risk"})
    _stub_real_agents(monkeypatch, checks, rows=contradiction_row)
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO))

    pipeline.run_pipeline(task_id, dict(INFO))

    task = task_manager.get_task(task_id)
    review = task["compliance_review"]
    items = [row["item"] for row in get_repository().get_compliance_rows(task_id)]
    assert "跨段矛盾：卖点承诺与洞察结论不一致" in items
    assert review["state"] == "current"
    assert review["checks"]["listing"]["status"] == "risk"


# ---------------------------------------------------------------------------
# R3：改写/回退/重试置 stale（幂等）与 product 改写放开
# ---------------------------------------------------------------------------
def test_revise_product_marks_stale(client):
    # 场景：改写 product 段（M27 放开）→ review 置 stale、checks 保留、下游段并入 needs_review
    task_id = _seed_demo_done()
    original_checks = _detail(client, task_id)["compliance_review"]["checks"]

    body = _mark_stale_by_revise(client, task_id, "product")

    assert body["section"] == "product"
    assert body["revision"] == 2
    review = _detail(client, task_id)["compliance_review"]
    assert review["state"] == "stale"
    assert review["checks"] == original_checks
    # M28：v2 任务无 quality 段，改写 product 的下游待复核只含三段
    assert set(task_manager.get_task(task_id)["needs_review"]) == {"insight", "listing", "compliance"}


def test_revise_insight_marks_stale(client):
    # 场景：改写 insight 段 → stale、checks 保留
    task_id = _seed_demo_done()
    original_checks = _detail(client, task_id)["compliance_review"]["checks"]

    _mark_stale_by_revise(client, task_id, "insight")

    review = _detail(client, task_id)["compliance_review"]
    assert review["state"] == "stale"
    assert review["checks"] == original_checks


def test_revise_listing_marks_stale(client):
    # 场景：改写 listing 段 → stale、checks 保留
    task_id = _seed_demo_done()
    original_checks = _detail(client, task_id)["compliance_review"]["checks"]

    _mark_stale_by_revise(client, task_id, "listing")

    review = _detail(client, task_id)["compliance_review"]
    assert review["state"] == "stale"
    assert review["checks"] == original_checks


def test_revise_stale_is_idempotent_keeps_checks(client):
    # 场景：连续两次改写仍是 stale（current→stale 单向幂等），checks 保持原值不降级不重写
    task_id = _seed_demo_done()
    original_checks = _detail(client, task_id)["compliance_review"]["checks"]

    _mark_stale_by_revise(client, task_id, "listing")
    _mark_stale_by_revise(client, task_id, "listing")

    review = _detail(client, task_id)["compliance_review"]
    assert review["state"] == "stale"
    assert review["checks"] == original_checks


def test_restore_marks_stale_keeps_checks(client):
    # 场景：回退 listing 到历史版本 → review 置 stale、checks 保留（回退也是内容变化）
    task_id = _seed_demo_done()
    _mark_stale_by_revise(client, task_id, "listing")   # current → stale（listing=2）
    resp = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")
    assert resp.status_code == 200, resp.text            # recheck 恢复 current
    original_checks = _detail(client, task_id)["compliance_review"]["checks"]

    restore = client.post(f"/api/v1/tasks/{task_id}/sections/listing/revisions/1/restore")
    assert restore.status_code == 200, restore.text

    review = _detail(client, task_id)["compliance_review"]
    assert review["state"] == "stale"
    assert review["checks"] == original_checks


def test_retry_from_listing_rechecks_new_revision(client):
    # 重试重新写入 Listing 版本，末段重新核验实际正文。
    task_id = _seed_demo_done()
    original_checks = _detail(client, task_id)["compliance_review"]["checks"]

    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "listing"})
    assert resp.status_code == 200, resp.text

    task = _detail(client, task_id)
    assert task["status"] == "done"
    review = task["compliance_review"]
    assert review["state"] == "current"
    assert review["checks"]["listing"]["version"] > original_checks["listing"]["version"]
    assert review["checks"]["product"] == original_checks["product"]


def test_pending_task_revise_keeps_pending(client):
    # 场景：pending 任务（尚无核验可失效）改写 → review 保持 pending，幂等不写 stale
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO))
    task_manager.update_task(task_id, status="done")
    task_manager.append_result(
        task_id,
        product="产品正文", insight="洞察正文", listing="文案正文", quality="质检正文",
        compliance=CLEAN_ROWS,
    )
    for section in ("product", "insight", "listing", "quality"):
        task_manager.set_current_version(task_id, section, 1)

    _mark_stale_by_revise(client, task_id, "listing")

    assert _detail(client, task_id)["compliance_review"] == {"state": "pending", "checks": {}}


def test_product_section_rewrite_allowed(client):
    # 场景：v2 product 段改写放开——PATCH sections/product 返回 200 且版本推进（C-REVIEW-STALE@1）
    task_id = _seed_demo_done()

    body = _mark_stale_by_revise(client, task_id, "product")

    assert body["section"] == "product"
    assert body["previous"] == 1
    assert body["revision"] == 2
    assert "产品正文" in body["content"] or body["content"]


def test_v1_revise_keeps_review_null(client):
    # 场景：v1 任务改写不产生任何 review 写入（详情 compliance_review 仍为 null）
    task_id = _seed_v1_clean_done()

    _mark_stale_by_revise(client, task_id, "listing")

    task = _detail(client, task_id)
    assert task["compliance_review"] is None


# ---------------------------------------------------------------------------
# R4：recheck 改造（恢复 current / 409 冲突 / 前三段 400 / v1 现状）
# ---------------------------------------------------------------------------
def test_recheck_restores_current_and_shape(client):
    # 场景：stale 后 recheck → state 恢复 current，响应保持 {rows, preserved} 形状
    task_id = _seed_demo_done()
    _mark_stale_by_revise(client, task_id, "listing")
    assert _detail(client, task_id)["compliance_review"]["state"] == "stale"

    resp = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")

    assert resp.status_code == 200, resp.text
    assert set(resp.json()) == {"rows", "preserved"}
    review = _detail(client, task_id)["compliance_review"]
    assert review["state"] == "current"
    assert set(review["checks"]) == {"product", "insight", "listing"}
    # recheck 成功后清除 compliance 待复核标记
    assert "compliance" not in (task_manager.get_task(task_id)["needs_review"] or [])


def test_recheck_requires_three_sections(client):
    # 场景：v2 任务缺 product 段 → recheck 返回 400（product 缺失也拦截，C-REVIEW-RECHECK@1）
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO))
    task_manager.update_task(task_id, status="done")
    task_manager.append_result(task_id, insight="洞察正文", listing="文案正文")

    resp = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert "前三段" in error["message"]


def test_recheck_conflict_409_zero_write(client, monkeypatch):
    # 场景：核验生成期间前三段版本变化 → 409 COMPLIANCE_RECHECK_CONFLICT、零写入、review 保持 stale
    task_id = _seed_demo_done()
    _mark_stale_by_revise(client, task_id, "listing")
    repo = get_repository()
    rows_before = repo.get_compliance_rows(task_id)
    snaps_before = len(repo.list_compliance_snapshots(task_id))
    needs_before = list(task_manager.get_task(task_id)["needs_review"] or [])

    real_review = builder_demo_review(dict(INFO))

    def conflict_demo_review(info):
        # 核验生成期间模拟并发改写：insight 版本推进，使 v_after != v_before
        task_manager.set_current_version(task_id, "insight", 2)
        return real_review

    monkeypatch.setattr(compliance_domain, "demo_compliance_review", conflict_demo_review)

    resp = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")

    assert resp.status_code == 409, resp.text
    error = resp.json()["error"]
    assert error["code"] == "COMPLIANCE_RECHECK_CONFLICT"
    assert error["message"] == "核验期间前三段内容已变化，请重试"
    assert set(error["details"]["versions"]) == {"product", "insight", "listing"}
    # 零写入：review 保持 stale、合规行/快照/needs_review 均未变化
    review = _detail(client, task_id)["compliance_review"]
    assert review["state"] == "stale"
    assert repo.get_compliance_rows(task_id) == rows_before
    assert len(repo.list_compliance_snapshots(task_id)) == snaps_before
    assert list(task_manager.get_task(task_id)["needs_review"] or []) == needs_before


def test_recheck_v1_keeps_legacy(client):
    # 场景：v1 降级任务 recheck 行为与现状一致——响应形状不变、快照不带 checks、不写 review
    task_id = _seed_v1_clean_done()
    repo = get_repository()

    resp = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")

    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert set(payload) == {"rows", "preserved"}
    assert payload["rows"]
    snap = repo.get_compliance_snapshot(
        task_id, {sec: repo.get_current_version(task_id, sec) for sec in ("insight", "listing", "compliance", "quality")}
    )
    assert snap is not None
    assert snap["checks"] is None
    assert _detail(client, task_id)["compliance_review"] is None


# ---------------------------------------------------------------------------
# R5：导出门槛
# ---------------------------------------------------------------------------
def test_export_pending_blocked_with_message(client):
    # 场景：v2 任务 review=pending 时当前版导出 → 422 COMPLIANCE_REVIEW_PENDING + 固定文案
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO), status="done")

    resp = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})

    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["code"] == "COMPLIANCE_REVIEW_PENDING"
    assert error["message"] == "等待合规检测完成对前三步的核验"
    assert error["details"] == {"state": "pending"}


def test_export_stale_blocked_with_message(client):
    # 场景：v2 任务改写置 stale 后导出 → 422 COMPLIANCE_REVIEW_STALE + 固定文案
    task_id = _seed_demo_done()
    _resolve_all_pending(client, task_id)
    _mark_stale_by_revise(client, task_id, "listing")

    resp = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})

    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["code"] == "COMPLIANCE_REVIEW_STALE"
    assert error["message"] == "前三步内容已更新，请重新核验后导出"
    assert error["details"] == {"state": "stale"}


def test_export_stale_gate_precedes_red_yellow_gate(client):
    # 场景：stale 且红黄未处理 → 先报 review 门槛（stale 码），验证门槛顺序先于红黄待处理
    task_id = _seed_demo_done()
    # 不处理红黄（demo 任务自带红黄待处理行），直接改写置 stale
    _mark_stale_by_revise(client, task_id, "listing")
    assert get_repository().pending_compliance_count(task_id) > 0

    resp = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})

    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["code"] == "COMPLIANCE_REVIEW_STALE"


def test_export_current_passes_review_then_red_yellow_gate(client):
    # 场景：current 放行 review 门槛后，红黄未处理仍被既有 COMPLIANCE_PENDING 拦截；处理完导出 200
    task_id = _seed_demo_done()
    assert _detail(client, task_id)["compliance_review"]["state"] == "current"

    blocked = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})
    assert blocked.status_code == 422, blocked.text
    error = blocked.json()["error"]
    assert error["code"] == "COMPLIANCE_PENDING"
    assert error["details"]["pending"] > 0

    _resolve_all_pending(client, task_id)

    exported = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})
    assert exported.status_code == 200, exported.text
    assert "text/markdown" in exported.headers["content-type"]
    assert "出海罗盘" in exported.content.decode("utf-8")


def test_export_versions_branch_skips_state_gate(client):
    # 场景：stale 任务按 versions 指定历史版导出不加 state 门槛（快照 clean 即 200）
    task_id = _seed_demo_done()
    _resolve_all_pending(client, task_id)
    # recheck 生成继承当前处理状态的新快照（versions 分支按快照 rows 校验红黄，C-REVIEW-API@1）
    resp = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")
    assert resp.status_code == 200, resp.text
    _mark_stale_by_revise(client, task_id, "listing")
    assert _detail(client, task_id)["compliance_review"]["state"] == "stale"

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"listing": 1}},
    )

    assert resp.status_code == 200, resp.text


def test_v1_export_unaffected(client):
    # 场景：v1 任务导出行为与现状一致——review 为 null 不加新门槛，clean 当前版导出 200
    task_id = _seed_v1_clean_done()

    resp = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})

    assert resp.status_code == 200, resp.text
    assert "text/markdown" in resp.headers["content-type"]
