"""M28 v2 去掉 quality 段验收测试（R5 / C-V2-STAGES@1 / C-V2-API@1 / C-OPENAPI@1）。

覆盖删功能验收点：v2 四段流水线与 progress=4、详情无 quality 键、详情 compliance 质检结论
小节（pending/stale 不追加防误导）、流式只推四段、导出 quality 三入口 400、导出 versions
按任务版本段集 effective 匹配、from_stage=quality 400、quality 改写/回退/删除/重算 400、
v1 降级任务五段行为不变、快照段集版本化（初次 + recheck 后四新段，v1 对照旧四段）。

v1 语义按 C-TEST-ADAPT@1 用 update_task(workflow_version=1) 显式降级构造，行为断言不放松。
"""
from __future__ import annotations

import json

import pytest

from app.domain import pipeline
from app.storage import memory as task_manager
from app.storage.repository import get_repository

INFO = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时、316 不锈钢内胆",
    "params": "500ml",
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}

CREATE_BODY = INFO

# M28：v2 快照段集四新段（与 snapshot_sections_for(2) 一致）；v1 旧四段（SECTION_NAMES）
SECTIONS_V2 = ("product", "insight", "listing", "compliance")
SNAPSHOT_SECTIONS_V1 = ("insight", "listing", "compliance", "quality")

EXPORT_400_MESSAGE = "v2 流程没有 quality 段，无法导出该段落"
SECTION_400_MESSAGE = "v2 流程没有 quality 段"


@pytest.fixture(autouse=True)
def _no_demo_delay(monkeypatch):
    """演示流水线每段 0.6s 的模拟耗时对断言无意义，压到 0 让用例快速执行。"""
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)


# ---------------------------------------------------------------------------
# 种子辅助
# ---------------------------------------------------------------------------
def _create(client) -> str:
    """创建 demo 任务（TestClient 同步跑完 v2 四段流水线），返回 task_id。"""
    resp = client.post("/api/v1/tasks", json=CREATE_BODY)
    assert resp.status_code == 200, resp.text
    return resp.json()["task"]["id"]


def _seed_v1_demo_done() -> str:
    """创建 v1 降级任务并跑演示流水线：旧四段（insight/listing/compliance/quality）语义。"""
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO), workflow_version=1)
    pipeline.run_demo_pipeline(task_id)
    return task_id


def _detail(client, task_id: str) -> dict:
    resp = client.get(f"/api/v1/tasks/{task_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()["task"]


def _resolve_pending(client, task_id: str) -> None:
    """把当前版所有红黄待处理合规行逐条确认为「已确认」。"""
    rows = _detail(client, task_id)["compliance_rows"]
    for row in rows:
        if row["risk_level"] in ("红", "黄") and row["action_status"] == "待处理":
            resp = client.patch(
                f"/api/v1/tasks/{task_id}/compliance/{row['row_key']}",
                json={"status": "已确认"},
            )
            assert resp.status_code == 200, resp.text


def _parse_events(body: str) -> list[tuple[str, dict]]:
    """解析 SSE 文本，忽略心跳注释行。"""
    events: list[tuple[str, dict]] = []
    for block in body.split("\n\n"):
        if not block.strip() or block.lstrip().startswith(":"):
            continue
        name = ""
        data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data = line.split(":", 1)[1].strip()
        if name:
            events.append((name, json.loads(data)))
    return events


# ---------------------------------------------------------------------------
# R1：v2 四段流水线与 progress=4
# ---------------------------------------------------------------------------
def test_v2_demo_pipeline_writes_four_sections_and_progress_four(client):
    # 场景：v2 演示流水线只写四段（product/insight/listing/compliance），done 时 progress=4，
    # result 与版本历史均无 quality 段
    task_id = _create(client)

    detail = _detail(client, task_id)

    assert detail["status"] == "done"
    assert detail["progress"] == 4
    for section in SECTIONS_V2:
        assert detail["sections"][section], f"{section} 段应有演示内容"
    task = task_manager.get_task(task_id)
    assert "quality" not in (task["result"] or {})
    assert "quality" not in (task["revisions"] or {})


# ---------------------------------------------------------------------------
# R4：v2 详情 sections 无 quality 键（v1 对照含 quality）
# ---------------------------------------------------------------------------
def test_v2_detail_sections_exclude_quality_key_and_v1_includes_it(client):
    # 场景：v2 详情 sections 恰四键不含 quality；v1 降级任务详情仍含 quality 且有内容
    v2_task_id = _create(client)
    v1_task_id = _seed_v1_demo_done()

    v2_sections = _detail(client, v2_task_id)["sections"]
    v1_sections = _detail(client, v1_task_id)["sections"]

    assert set(v2_sections) == set(SECTIONS_V2)
    assert "quality" not in v2_sections
    # v1 五键行为不变（product 空占位 + 旧四段），quality 段内容照常返回
    assert set(v1_sections) == {"product", *SNAPSHOT_SECTIONS_V1}
    assert v1_sections["quality"], "v1 任务 quality 段应有内容"


# ---------------------------------------------------------------------------
# R2：compliance 正文承载质检结论小节
# ---------------------------------------------------------------------------
def test_v2_detail_compliance_markdown_includes_review_conclusion(client):
    # 场景：v2 任务 review=current 时详情 compliance 正文末尾含质检结论小节，
    # 三检查汇总行使用中文标签（product=pass → 未发现风险）
    task_id = _create(client)

    compliance = _detail(client, task_id)["sections"]["compliance"]

    assert "## 质检结论（合规末段核验）" in compliance
    assert "- 产品分析：未发现风险——" in compliance
    assert "- 市场洞察：需人工核验——" in compliance
    assert "- 上架文案：需人工核验——" in compliance


def test_v2_pending_and_stale_review_detail_has_no_conclusion(client):
    # 场景：review 为 pending（未核验）或 stale（核验结论过期）时，详情 compliance 只出风险表格，
    # 不追加质检结论小节（旧版本结论防误导）
    pending_id = task_manager.create_task()
    stale_id = _create(client)
    resp = client.patch(
        f"/api/v1/tasks/{stale_id}/sections/listing",
        json={"instruction": "再强调一下保温时长"},
    )
    assert resp.status_code == 200, resp.text

    pending_compliance = _detail(client, pending_id)["sections"]["compliance"]
    stale_task = _detail(client, stale_id)
    stale_compliance = stale_task["sections"]["compliance"]

    assert "质检结论" not in pending_compliance
    assert stale_task["compliance_review"]["state"] == "stale"
    assert "质检结论" not in stale_compliance


# ---------------------------------------------------------------------------
# R4：SSE stream 只按版本段集推 section 事件
# ---------------------------------------------------------------------------
def test_v2_stream_emits_four_section_events(client):
    # 场景：v2 任务流式只推四段 section 事件（按 stages_for(2)），quality 不出现
    task_id = _create(client)

    events = _parse_events(client.get(f"/api/v1/tasks/{task_id}/stream").text)

    names = [name for name, _ in events]
    sections = [data["section"] for name, data in events if name == "section"]

    assert names[0] == "status"
    assert names[-1] == "done"
    assert sections == list(SECTIONS_V2)
    assert "quality" not in sections


# ---------------------------------------------------------------------------
# R3：v2 导出 quality 三入口 400
# ---------------------------------------------------------------------------
def test_v2_export_rejects_quality_in_sections(client):
    # 场景：v2 任务导出 sections 含 quality → 400 VALIDATION_ERROR（field=sections.quality + 固定文案）
    task_id = _create(client)

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "sections": ["insight", "quality"]},
    )

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == EXPORT_400_MESSAGE
    assert error["details"] == {"field": "sections.quality"}


def test_v2_export_rejects_quality_in_versions_before_section_check(client):
    # 场景：v2 任务导出 versions 含 quality → 400 field=sections.quality；
    # versions 的 quality 校验先于既有段合法性校验（否则会报 versions.quality）
    task_id = _create(client)

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"quality": 1}},
    )

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == EXPORT_400_MESSAGE
    assert error["details"] == {"field": "sections.quality"}


def test_v2_export_rejects_quality_in_contents(client):
    # 场景：v2 任务导出 contents 含 quality → 400 VALIDATION_ERROR（field=sections.quality）
    task_id = _create(client)

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "contents": {"quality": "手填质检正文"}},
    )

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == EXPORT_400_MESSAGE
    assert error["details"] == {"field": "sections.quality"}


# ---------------------------------------------------------------------------
# R3：导出 versions 按任务版本段集组装 effective 匹配快照
# ---------------------------------------------------------------------------
def test_v2_export_versions_matches_v2_snapshot_sections(client):
    # 场景：v2 任务确认红黄后 recheck，按 versions 指定历史版导出——
    # effective 按四新段组装并与 recheck 快照精确匹配 → 200
    task_id = _create(client)
    _resolve_pending(client, task_id)
    resp = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")
    assert resp.status_code == 200, resp.text

    exported = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"listing": 1}},
    )

    assert exported.status_code == 200, exported.text
    assert "text/markdown" in exported.headers["content-type"]


def test_v1_export_versions_keeps_legacy_snapshot_sections(client):
    # 场景：v1 降级任务确认红黄后 recheck（旧四段快照），versions 导出 effective 仍按旧四段匹配 → 200
    #（M8c 契约不漂移）
    task_id = _seed_v1_demo_done()
    _resolve_pending(client, task_id)
    resp = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")
    assert resp.status_code == 200, resp.text

    exported = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"listing": 1}},
    )

    assert exported.status_code == 200, exported.text
    assert "text/markdown" in exported.headers["content-type"]


# ---------------------------------------------------------------------------
# R4：v2 的 quality 相关请求一律 400 零写入
# ---------------------------------------------------------------------------
def test_v2_retry_from_quality_stage_rejected_400(client):
    # 场景：v2 任务 from_stage=quality 重试 → 400 VALIDATION_ERROR（field=from_stage），任务零写入
    task_id = _create(client)

    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "quality"})

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "from_stage"
    assert "quality" in error["message"]
    # 零写入：任务状态与已有段落不受影响
    task = task_manager.get_task(task_id)
    assert task["status"] == "done"
    assert "quality" not in (task["result"] or {})


def test_v2_quality_revision_endpoints_rejected_400(client):
    # 场景：v2 任务对 quality 段的改写/回退/删除版本一律 400 VALIDATION_ERROR（field=section）
    task_id = _create(client)

    patched = client.patch(
        f"/api/v1/tasks/{task_id}/sections/quality", json={"instruction": "改一下"}
    )
    assert patched.status_code == 400, patched.text
    assert patched.json()["error"]["details"] == {"field": "section"}
    assert patched.json()["error"]["message"] == SECTION_400_MESSAGE

    restored = client.post(f"/api/v1/tasks/{task_id}/sections/quality/revisions/1/restore")
    assert restored.status_code == 400, restored.text
    assert restored.json()["error"]["details"] == {"field": "section"}

    deleted = client.request(
        "DELETE", f"/api/v1/tasks/{task_id}/sections/quality/revisions", json={"versions": [1]},
    )
    assert deleted.status_code == 400, deleted.text
    assert deleted.json()["error"]["details"] == {"field": "section"}


def test_v2_quality_recheck_endpoint_rejected_400(client):
    # 场景：v2 任务 POST quality/recheck → 400 VALIDATION_ERROR，零写入（不产生 quality 内容）
    task_id = _create(client)

    resp = client.post(f"/api/v1/tasks/{task_id}/quality/recheck")

    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == SECTION_400_MESSAGE
    assert "quality" not in (task_manager.get_task(task_id)["result"] or {})


# ---------------------------------------------------------------------------
# R5：v1 降级任务五段行为不变
# ---------------------------------------------------------------------------
def test_v1_degraded_demo_pipeline_keeps_legacy_four_stage_flow(client):
    # 场景：v1 降级任务跑演示流水线——旧四段（insight/listing/compliance/quality）progress=4，
    # 详情五键（product 空占位 + 四段）且 quality 有内容；quality/recheck 与 from_stage=quality
    # 重试均保持旧行为可用
    task_id = _seed_v1_demo_done()

    detail = _detail(client, task_id)
    assert detail["status"] == "done"
    assert detail["progress"] == 4
    assert detail["compliance_review"] is None
    assert set(detail["sections"]) == {"product", *SNAPSHOT_SECTIONS_V1}
    assert detail["sections"]["quality"]

    rechecked = client.post(f"/api/v1/tasks/{task_id}/quality/recheck")
    assert rechecked.status_code == 200, rechecked.text
    assert rechecked.json()["quality"]
    assert rechecked.json()["demo"] is True

    retried = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "quality"})
    assert retried.status_code == 200, retried.text
    assert retried.json()["from_stage"] == "quality"
    assert task_manager.get_task(task_id)["status"] == "done"


# ---------------------------------------------------------------------------
# R3：快照段集版本化（recheck 后快照按版本选段集）
# ---------------------------------------------------------------------------
def test_v2_recheck_appends_snapshot_with_v2_sections(client):
    # 场景：v2 任务改写置 stale 后 recheck——新快照段集为四新段（与 snapshot_sections_for(2) 一致）
    task_id = _create(client)
    resp = client.patch(
        f"/api/v1/tasks/{task_id}/sections/listing",
        json={"instruction": "再强调一下保温时长"},
    )
    assert resp.status_code == 200, resp.text

    rechecked = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")
    assert rechecked.status_code == 200, rechecked.text

    snaps = get_repository().list_compliance_snapshots(task_id)
    assert snaps
    assert set(snaps[-1]["section_versions"]) == set(SECTIONS_V2)
    assert "quality" not in snaps[-1]["section_versions"]


def test_v1_recheck_keeps_legacy_snapshot_sections(client):
    # 场景：v1 降级任务 recheck——新快照段集仍为旧四段（M8c 契约不漂移）
    task_id = _seed_v1_demo_done()

    rechecked = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")
    assert rechecked.status_code == 200, rechecked.text

    snaps = get_repository().list_compliance_snapshots(task_id)
    assert snaps
    assert set(snaps[-1]["section_versions"]) == set(SNAPSHOT_SECTIONS_V1)