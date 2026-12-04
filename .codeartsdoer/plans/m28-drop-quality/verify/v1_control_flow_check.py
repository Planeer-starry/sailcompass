"""验收脚本：v1 任务对照链——quality 段正常 / progress=4 / 导出与重试正常（R1/R3/R4/R5）。

构造方式遵循 C-TEST-ADAPT@1 纪律：进程内 create_task（默认写 2）后立刻
update_task(workflow_version=1) 显式降级——降级先于流水线执行，随后
run_demo_pipeline 按 v1 旧四段（insight/listing/compliance/quality）执行。

覆盖验收点（对照 demo_v2_four_stage_flow.py 的 v2 语义）：
- v1 详情 sections 键集保持现状五键（product 占位 + insight/listing/compliance/quality），
  quality 段正常生成（R1 / v1 路径逐字符不变）
- v1 done progress=4（旧四步 len(steps)=4）
- v1 改写 quality / 重算 quality / 导出选 quality / 导出 versions（旧四段快照匹配）均正常
- v1 retry from_stage=quality 正常（旧白名单含 quality）

用法：python v1_control_flow_check.py（任意工作目录）。
"""
from __future__ import annotations

import sys

from _common import (
    CREATE_BODY,
    DEMO_HEADERS,
    V1_SNAPSHOT_SECTIONS,
    Checker,
    MemoryRepository,
    TestClient,
    app,
    get_repository,
    reset_repository,
    settle_red_yellow_rows,
    set_repository,
)

QUALITY_REWRITE = (
    "## 质检说明\n"
    "- 保温 12 小时表述需实测依据，按平台规则补足来源标注。\n"
    "- 容量与材质参数以详情页标注为准，不添加无依据认证。\n"
)


def main() -> int:
    checker = Checker("v1-control-flow-check")
    set_repository(MemoryRepository())
    try:
        from app.domain.pipeline import run_demo_pipeline

        repo = get_repository()
        task_id = repo.create_task(owner_id="")
        repo.update_task(task_id, info=dict(CREATE_BODY), workflow_version=1)

        stored = repo.get_task(task_id) or {}
        checker.check(
            "C-TEST-ADAPT@1",
            "seed-v1-degraded",
            stored.get("workflow_version") == 1,
            f"update_task(workflow_version=1) 后 get_task -> {stored.get('workflow_version')}",
        )

        # 降级先于流水线：按任务自身版本走旧四段（insight/listing/compliance/quality）
        run_demo_pipeline(task_id)

        with TestClient(app, headers=DEMO_HEADERS) as client:
            detail = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            checker.check(
                "R1",
                "v1-done-progress-4",
                detail.get("status") == "done" and detail.get("progress") == 4,
                f"status={detail.get('status')} progress={detail.get('progress')}（v1 四步 done=4）",
            )

            sections = detail.get("sections") or {}
            keys = list(sections.keys())
            checker.check(
                "R4",
                "v1-sections-keep-quality",
                keys == ["product", "insight", "listing", "compliance", "quality"],
                f"sections_keys={keys}（v1 详情组装与现状逐字符一致，含 quality 键）",
            )
            checker.check(
                "R1",
                "v1-quality-filled",
                bool(sections.get("quality")),
                f"len(quality)={len(sections.get('quality') or '')}（v1 quality 段正常生成）",
            )

            # 红黄行确认后 recheck：快照行携带处理状态，versions 导出才不被快照 pending 拦截
            pending_left = settle_red_yellow_rows(client, task_id)
            checker.check(
                "R5",
                "v1-rows-pending-zero",
                pending_left == 0,
                f"红黄行全部已确认后 pending_count={pending_left}",
            )

            rechecked = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")
            body = rechecked.json() or {}
            checker.check(
                "C-V2-STAGES@1",
                "v1-compliance-recheck-200",
                rechecked.status_code == 200
                and isinstance(body.get("rows"), list)
                and "preserved" in body,
                f"POST compliance/recheck -> {rechecked.status_code}（v1 分支仍用 SECTION_NAMES 旧四段快照）",
            )

            exp_versions = client.post(
                f"/api/v1/tasks/{task_id}/export",
                json={
                    "format": "md",
                    "versions": {"insight": 1, "listing": 1, "compliance": 1, "quality": 1},
                },
            )
            ctype = exp_versions.headers.get("content-type", "")
            checker.check(
                "R3",
                "v1-export-versions-ok",
                exp_versions.status_code == 200 and "markdown" in ctype,
                f"POST export(versions 旧四段) -> {exp_versions.status_code}, content-type={ctype}"
                "（v1 旧四段快照匹配保持 M8c 契约）",
            )

            # ---- v1 quality 改写 / 重算：全部现状 ----
            patched = client.patch(
                f"/api/v1/tasks/{task_id}/sections/quality", json={"content": QUALITY_REWRITE}
            )
            checker.check(
                "R4",
                "v1-patch-quality-200",
                patched.status_code == 200,
                f"PATCH sections/quality -> {patched.status_code}（v1 quality 可改写）",
            )
            qrecheck = client.post(f"/api/v1/tasks/{task_id}/quality/recheck")
            checker.check(
                "R4",
                "v1-quality-recheck-200",
                qrecheck.status_code == 200,
                f"POST quality/recheck -> {qrecheck.status_code}（v1 重算质检正常）",
            )

            exp_q = client.post(
                f"/api/v1/tasks/{task_id}/export",
                json={"format": "md", "sections": ["quality"]},
            )
            ctype = exp_q.headers.get("content-type", "")
            checker.check(
                "R3",
                "v1-export-sections-quality-200",
                exp_q.status_code == 200 and "markdown" in ctype,
                f"POST export(sections=[quality]) -> {exp_q.status_code}, content-type={ctype}"
                "（v1 五段白名单，quality 照旧允许）",
            )

            retried = client.post(
                f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "quality"}
            )
            brief = (retried.json() or {}).get("task") or {}
            checker.check(
                "R1",
                "v1-retry-from-quality-200",
                retried.status_code == 200
                and (retried.json() or {}).get("from_stage") == "quality",
                f"POST retry(from_stage=quality) -> {retried.status_code}, "
                f"from_stage={(retried.json() or {}).get('from_stage')!r}"
                f"（旧白名单含 quality，v1 语义不变）",
            )
            if retried.status_code == 200:
                after_retry = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
                checker.check(
                    "R1",
                    "v1-retry-done-quality-refreshed",
                    after_retry.get("status") == "done"
                    and bool((after_retry.get("sections") or {}).get("quality")),
                    f"重试后 status={after_retry.get('status')}，quality 非空="
                    f"{bool((after_retry.get('sections') or {}).get('quality'))}",
                )

            # C-TEST-ADAPT@1 对照：v1 快照仍为旧四段（与 V1_SNAPSHOT_SECTIONS 一致）
            effective = {
                sec: repo.get_current_version(task_id, sec) for sec in V1_SNAPSHOT_SECTIONS
            }
            snap = repo.get_compliance_snapshot(task_id, effective)
            checker.check(
                "C-TEST-ADAPT@1",
                "v1-snapshot-legacy-sections",
                isinstance(snap, dict)
                and snap.get("section_versions") == effective,
                f"effective={effective} 匹配到快照={isinstance(snap, dict)}"
                f"（v1 recheck 快照段集仍为旧四段）",
            )
        return checker.finish()
    finally:
        reset_repository()


if __name__ == "__main__":
    sys.exit(main())