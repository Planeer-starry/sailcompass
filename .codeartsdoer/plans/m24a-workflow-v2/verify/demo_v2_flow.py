"""验收脚本：演示模式 v2 全流程（R5 / design.md §1）。

真实执行路径：POST /api/v1/tasks（X-Force-Mode: demo）创建任务 → 服务端
run_demo_pipeline 演示五段 → GET 列表 / 详情读取并断言。演示模式走
demo/builder.py 内置样例，不调用 LLM，无需外部服务。

覆盖验收点：
- 创建响应 workflow_version == 2（R1 / C-STORAGE-VERSION@1）
- 列表、详情返回 workflow_version == 2（R1 / C-API-TASK-VERSION@1）
- 五段有内容且 product 置于 sections 最前、progress == 5（R2 / C-PIPELINE-STAGES@1）
- product 段 ≥300 字符且含四节标题（R2 / C-AGENT-PRODUCT@1）

用法：python demo_v2_flow.py（任意工作目录；判定行 CHECK ... PASS/FAIL 供解析）。
"""
from __future__ import annotations

import sys

from _common import (
    CREATE_BODY,
    DEMO_HEADERS,
    PRODUCT_SECTIONS,
    Checker,
    MemoryRepository,
    TestClient,
    app,
    reset_repository,
    set_repository,
)

V2_SECTIONS = ("product", "insight", "listing", "compliance", "quality")


def main() -> int:
    checker = Checker("demo-v2-flow")
    set_repository(MemoryRepository())
    try:
        with TestClient(app, headers=DEMO_HEADERS) as client:
            created = client.post("/api/v1/tasks", json=CREATE_BODY)
            task_id = (created.json().get("task") or {}).get("id", "")
            version = (created.json().get("task") or {}).get("workflow_version")
            checker.check(
                "C-STORAGE-VERSION@1",
                "create-v2",
                created.status_code == 200 and version == 2,
                f"POST /api/v1/tasks -> {created.status_code}, workflow_version={version}",
            )
            if not task_id:
                checker.check("R5", "demo-flow-aborted", False, "创建失败，后续检查跳过")
                return checker.finish()

            listing = client.get("/api/v1/tasks", params={"limit": 10}).json()
            item = next(
                (t for t in listing.get("tasks", []) if t.get("id") == task_id), {}
            )
            checker.check(
                "C-API-TASK-VERSION@1",
                "list-v2",
                item.get("workflow_version") == 2,
                f"GET /api/v1/tasks -> 列表项 workflow_version={item.get('workflow_version')}",
            )

            detail = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            sections = detail.get("sections") or {}
            keys = list(sections.keys())
            five_filled = all(bool(sections.get(name)) for name in V2_SECTIONS)
            checker.check(
                "C-API-TASK-VERSION@1",
                "detail-v2",
                detail.get("workflow_version") == 2,
                f"GET /api/v1/tasks/{task_id} -> workflow_version={detail.get('workflow_version')}",
            )
            checker.check(
                "C-PIPELINE-STAGES@1",
                "demo-v2-five-stages",
                detail.get("status") == "done"
                and detail.get("progress") == 5
                and five_filled
                and keys[:1] == ["product"],
                f"status={detail.get('status')} progress={detail.get('progress')} "
                f"sections_keys={keys} 五段非空={five_filled}",
            )

            product = sections.get("product") or ""
            checker.check(
                "C-AGENT-PRODUCT@1",
                "demo-product-length",
                len(product) >= 300,
                f"len(product)={len(product)}（要求 >=300）",
            )
            missing = [h for h in PRODUCT_SECTIONS if h not in product]
            checker.check(
                "C-AGENT-PRODUCT@1",
                "demo-product-four-sections",
                not missing,
                "四节标题齐备" if not missing else f"缺失节标题: {missing}",
            )
        return checker.finish()
    finally:
        reset_repository()


if __name__ == "__main__":
    sys.exit(main())