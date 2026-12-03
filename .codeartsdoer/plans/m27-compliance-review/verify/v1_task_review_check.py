"""验收脚本：v1 任务对照——compliance_review 全链路不受影响（R1/R3/R4/R5）。

构造方式遵循 C-TEST-ADAPT@1 纪律：进程内 create_task（默认写 2）后立刻
update_task(workflow_version=1) 显式降级——降级先于流水线执行，随后
run_demo_pipeline 按 v1 四段执行。

覆盖验收点：
- v1 任务详情 compliance_review 为 None（R1 / C-REVIEW-API@1）
- v1 改写 listing 成功且不写 review（R3 / C-REVIEW-STALE@1 幂等不写）
- v1 导出 200 不受新门槛影响（R5 / C-REVIEW-API@1）
- v1 recheck 200 且 review 仍 None、快照 checks 缺省 None（R4 / C-REVIEW-STORE@1）

用法：python v1_task_review_check.py（任意工作目录）。
"""
from __future__ import annotations

import sys

from _common import (
    CREATE_BODY,
    DEMO_HEADERS,
    Checker,
    MemoryRepository,
    TestClient,
    app,
    get_repository,
    reset_repository,
    settle_red_yellow_rows,
    set_repository,
)

LISTING_REWRITE = (
    "## 中文上架文案\n"
    "\n"
    "### 标题\n"
    "316 不锈钢保温杯 500ml｜长效保温 12 小时\n"
    "\n"
    "### 五点描述\n"
    "- 316 不锈钢内胆，保温 12 小时，以实测说明为准。\n"
    "- 500ml 容量，参数以详情页标注为准。\n"
    "- 按平台规则写清发货、退换与响应时间。\n"
    "\n"
    "### 详情描述\n"
    "参数、材质与容量以实际产品为准，未确认的信息标注待确认。\n"
)


def main() -> int:
    checker = Checker("v1-task-review-check")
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
                "C-REVIEW-API@1",
                "v1-review-null",
                detail.get("status") == "done" and detail.get("compliance_review") is None,
                f"status={detail.get('status')} compliance_review={detail.get('compliance_review')!r}",
            )

            revised = client.patch(
                f"/api/v1/tasks/{task_id}/sections/listing",
                json={"content": LISTING_REWRITE},
            )
            after_revise = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            checker.check(
                "C-REVIEW-STALE@1",
                "v1-revise-no-review",
                revised.status_code == 200 and after_revise.get("compliance_review") is None,
                f"PATCH sections/listing -> {revised.status_code}, "
                f"review={after_revise.get('compliance_review')!r}（v1 不写 review）",
            )

            pending_left = settle_red_yellow_rows(client, task_id)
            checker.check(
                "R5",
                "v1-rows-pending-zero",
                pending_left == 0,
                f"红黄行全部已确认后 pending_count={pending_left}",
            )
            exp = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})
            ctype = exp.headers.get("content-type", "")
            checker.check(
                "C-REVIEW-API@1",
                "v1-export-200",
                exp.status_code == 200 and "markdown" in ctype,
                f"POST export -> {exp.status_code}, content-type={ctype}（v1 无新门槛）",
            )

            recheck = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")
            recheck_body = recheck.json() or {}
            after_recheck = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            checker.check(
                "C-REVIEW-RECHECK@1",
                "v1-recheck-no-review",
                recheck.status_code == 200
                and isinstance(recheck_body.get("rows"), list)
                and "preserved" in recheck_body
                and after_recheck.get("compliance_review") is None,
                f"POST recheck -> {recheck.status_code}, 响应形状 rows/preserved 齐={isinstance(recheck_body.get('rows'), list)}, "
                f"review={after_recheck.get('compliance_review')!r}",
            )

            # C-REVIEW-STORE@1：get_compliance_snapshot 返回 dict 加键 checks，v1 路径缺省 None
            effective = {
                sec: repo.get_current_version(task_id, sec)
                for sec in ("insight", "listing", "compliance", "quality")
            }
            snap = repo.get_compliance_snapshot(task_id, effective)
            checker.check(
                "C-REVIEW-STORE@1",
                "v1-snapshot-checks-none",
                isinstance(snap, dict) and "checks" in snap and snap.get("checks") is None,
                f"快照存在={isinstance(snap, dict)}，checks={snap.get('checks') if isinstance(snap, dict) else 'N/A'}（v1 缺省 None）",
            )
        return checker.finish()
    finally:
        reset_repository()


if __name__ == "__main__":
    sys.exit(main())