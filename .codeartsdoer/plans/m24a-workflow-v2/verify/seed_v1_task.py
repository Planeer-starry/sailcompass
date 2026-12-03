"""验收脚本：旧任务降级构造（workflow_version=1）与 v1 行为不变校验（R3 / R5）。

构造方式遵循 C-TEST-ADAPT@1 纪律：进程内 create_task（默认写 2）后立刻
update_task(workflow_version=1) 显式降级——降级先于流水线执行，保证 result
中不含 product 键（真·旧任务形状），随后 run_demo_pipeline 按 v1 四段执行。

覆盖验收点：
- update_task 支持 workflow_version 键、get_task 返回 1（C-STORAGE-VERSION@1）
- v1 四段旧流程正常：done、progress == 4、四段非空（R3 / C-PIPELINE-STAGES@1）
- v1 任务详情 sections.product == ""（R3 / C-API-TASK-VERSION@1）
- v1 任务 from_stage="product" 重试 → 400 VALIDATION_ERROR field=from_stage（R3）

用法：python seed_v1_task.py（任意工作目录）。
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
    set_repository,
)

V1_SECTIONS = ("insight", "listing", "compliance", "quality")


def main() -> int:
    checker = Checker("seed-v1-task")
    set_repository(MemoryRepository())
    try:
        from app.domain.pipeline import run_demo_pipeline

        repo = get_repository()
        task_id = repo.create_task(owner_id="")
        repo.update_task(task_id, info=dict(CREATE_BODY), workflow_version=1)

        stored = repo.get_task(task_id) or {}
        checker.check(
            "C-STORAGE-VERSION@1",
            "seed-v1-degraded",
            stored.get("workflow_version") == 1,
            f"update_task(workflow_version=1) 后 get_task -> workflow_version={stored.get('workflow_version')}",
        )

        # 降级先于流水线：按任务自身版本走旧四段（insight/listing/compliance/quality）
        run_demo_pipeline(task_id)

        with TestClient(app, headers=DEMO_HEADERS) as client:
            detail = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            sections = detail.get("sections") or {}
            four_filled = all(bool(sections.get(name)) for name in V1_SECTIONS)
            checker.check(
                "C-PIPELINE-STAGES@1",
                "v1-four-stages",
                detail.get("status") == "done"
                and detail.get("progress") == 4
                and four_filled,
                f"status={detail.get('status')} progress={detail.get('progress')} 四段非空={four_filled}",
            )
            checker.check(
                "R3",
                "v1-product-empty",
                detail.get("workflow_version") == 1 and sections.get("product") == "",
                f"workflow_version={detail.get('workflow_version')} sections.product={sections.get('product')!r}",
            )

            retry = client.post(
                f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "product"}
            )
            err = retry.json().get("error") or {}
            ok400 = (
                retry.status_code == 400
                and err.get("code") == "VALIDATION_ERROR"
                and (err.get("details") or {}).get("field") == "from_stage"
            )
            checker.check(
                "C-API-TASK-VERSION@1",
                "v1-retry-product-400",
                ok400,
                f"POST retry from_stage=product -> {retry.status_code}, "
                f"code={err.get('code')}, details={err.get('details')}",
            )
        return checker.finish()
    finally:
        reset_repository()


if __name__ == "__main__":
    sys.exit(main())