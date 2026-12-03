"""验收脚本：v2 任务断点重试（R5 / C-API-TASK-VERSION@1）。

真实执行路径：演示模式创建 v2 任务跑完全流程 → 从 listing 断点重试
（前置段只读复用）→ 断言 product/insight 逐字符保留、后续段重跑完成；
另验证 v2 重试白名单含 product（版本化白名单行为）。

覆盖验收点：
- v2 任务 from_stage=listing 重试被接受（200，from_stage=listing）
- 重试后 product/insight 保留、workflow_version 保持 2（R5）
- listing/compliance/quality 重跑完成（done）（C-PIPELINE-STAGES@1）
- v2 白名单含 product：from_stage=product 不被 400 拒绝（C-API-TASK-VERSION@1）

用法：python retry_v2_breakpoint.py（任意工作目录）。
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
    reset_repository,
    set_repository,
)

POST_STAGES = ("listing", "compliance", "quality")


def main() -> int:
    checker = Checker("retry-v2-breakpoint")
    set_repository(MemoryRepository())
    try:
        with TestClient(app, headers=DEMO_HEADERS) as client:
            created = client.post("/api/v1/tasks", json=CREATE_BODY)
            task_id = (created.json().get("task") or {}).get("id", "")
            if not task_id:
                checker.check("R5", "retry-flow-aborted", False, "创建失败，后续检查跳过")
                return checker.finish()

            detail = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            sections = detail.get("sections") or {}
            before_product = sections.get("product") or ""
            before_insight = sections.get("insight") or ""

            retry = client.post(
                f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "listing"}
            )
            checker.check(
                "C-API-TASK-VERSION@1",
                "v2-retry-listing-accepted",
                retry.status_code == 200 and retry.json().get("from_stage") == "listing",
                f"POST retry from_stage=listing -> {retry.status_code}, "
                f"from_stage={retry.json().get('from_stage')}",
            )

            detail = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            sections = detail.get("sections") or {}
            preserved = (
                (sections.get("product") or "") == before_product
                and (sections.get("insight") or "") == before_insight
            )
            checker.check(
                "R5",
                "v2-retry-preserve",
                preserved and detail.get("workflow_version") == 2,
                f"product/insight 保留={preserved}, workflow_version={detail.get('workflow_version')}",
            )

            rest_filled = all(bool(sections.get(name)) for name in POST_STAGES)
            checker.check(
                "C-PIPELINE-STAGES@1",
                "v2-retry-refinish",
                detail.get("status") == "done" and rest_filled,
                f"status={detail.get('status')} listing/compliance/quality 非空={rest_filled}",
            )

            # v2 白名单含 product（stages_for(2)），前置 () 恒满足，应 200 而非 400
            retry = client.post(
                f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "product"}
            )
            code = (retry.json().get("error") or {}).get("code")
            checker.check(
                "C-API-TASK-VERSION@1",
                "v2-retry-product-whitelisted",
                retry.status_code == 200 and code != "VALIDATION_ERROR",
                f"POST retry from_stage=product -> {retry.status_code}（v2 白名单含 product）",
            )
        return checker.finish()
    finally:
        reset_repository()


if __name__ == "__main__":
    sys.exit(main())