"""M24a 工作流 v2 API 验收测试：任务四接口返回 workflow_version、v2 四段演示流程、
v1 降级任务行为不变、v2 断点重试校验、导出白名单放开 product、openapi 响应模型。

覆盖 R1/R3/R5 验收点与契约 C-API-TASK-VERSION@1 / C-OPENAPI-SCHEMA@1；
v1 语义用「种子任务显式降级 workflow_version=1」构造（C-TEST-ADAPT@1）。
"""
from __future__ import annotations

from app.main import app
from app.storage import memory as task_manager

CREATE_BODY = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时、316 不锈钢内胆",
    "params": "500ml",
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}

STAGES_V2 = ("product", "insight", "listing", "compliance")

BRIEF_KEYS = {"id", "status", "stage", "progress", "error", "created", "info", "workflow_version"}
LIST_ITEM_KEYS = {"id", "status", "stage", "progress", "created", "info", "error", "demo", "workflow_version"}


def _create(client, product: str = "316 不锈钢保温杯") -> str:
    """创建 demo 任务（后台流水线同步执行完毕），返回 task_id。"""
    resp = client.post("/api/v1/tasks", json=dict(CREATE_BODY, product=product))
    assert resp.status_code == 200, resp.text
    return resp.json()["task"]["id"]


def _snapshot(task_id: str, section: str) -> dict:
    task = task_manager.get_task(task_id) or {}
    return {
        "content": (task.get("result") or {}).get(section),
        "version": (task.get("current_versions") or {}).get(section),
        "time": (task.get("section_times") or {}).get(section),
        "revisions": [dict(item) for item in (task.get("revisions") or {}).get(section) or []],
    }


# ---------- R1：任务接口返回 workflow_version ----------

def test_create_task_returns_workflow_version_two(client):
    # 场景：POST /api/v1/tasks 新任务恒为 v2，响应模型字段精确（TaskBriefOut）
    resp = client.post("/api/v1/tasks", json=CREATE_BODY)

    assert resp.status_code == 200, resp.text
    task = resp.json()["task"]
    assert task["workflow_version"] == 2
    assert set(task) == BRIEF_KEYS


def test_list_tasks_returns_workflow_version(client):
    # 场景：GET /api/v1/tasks 列表项携带 workflow_version 且字段精确（TaskListItemOut）
    task_id = _create(client)

    resp = client.get("/api/v1/tasks")

    assert resp.status_code == 200, resp.text
    items = {item["id"]: item for item in resp.json()["tasks"]}
    assert items[task_id]["workflow_version"] == 2
    assert set(items[task_id]) == LIST_ITEM_KEYS


def test_task_detail_returns_version_and_empty_product_placeholder(client):
    # 场景：GET /api/v1/tasks/{id} 返回 workflow_version 与 product 空段占位（置于 sections 最前）
    task_id = task_manager.create_task()

    resp = client.get(f"/api/v1/tasks/{task_id}")

    assert resp.status_code == 200, resp.text
    task = resp.json()["task"]
    assert task["workflow_version"] == 2
    assert task["sections"]["product"] == ""
    assert list(task["sections"].keys())[0] == "product"


# ---------- R2/R5：演示模式 v2 四段 ----------

def test_v2_demo_run_writes_four_sections_with_progress_four(client):
    # 场景：演示模式新任务走 v2 四段顺序执行，done 时 progress=4，四段均有内容且无 quality 段
    task_id = _create(client)

    detail = client.get(f"/api/v1/tasks/{task_id}").json()["task"]

    assert detail["status"] == "done"
    assert detail["workflow_version"] == 2
    assert detail["progress"] == 4
    for section in STAGES_V2:
        assert detail["sections"][section], f"{section} 段应有演示内容"
    # M28：v2 详情不含 quality 键
    assert "quality" not in detail["sections"]


def test_demo_product_section_meets_min_length(client):
    # 场景：演示 product 段为四节产品分析文本，任意资料下长度 ≥300 字符
    task_id = _create(client)

    product = client.get(f"/api/v1/tasks/{task_id}").json()["task"]["sections"]["product"]

    assert len(product) >= 300


def test_demo_product_marks_missing_materials_pending(client):
    # 场景：用户仅填产品名时，product 段缺失资料写入「待确认项」，不编造资料

    resp = client.post(
        "/api/v1/tasks",
        json=dict(CREATE_BODY, product="只有名字的产品", selling_points="", params="", category="", platform="", market=""),
    )
    assert resp.status_code == 200, resp.text
    task_id = resp.json()["task"]["id"]

    product = client.get(f"/api/v1/tasks/{task_id}").json()["task"]["sections"]["product"]

    for heading in ("## 产品定位", "## 已确认规格", "## 可支持卖点", "## 待确认项"):
        assert heading in product
    assert "待确认" in product


# ---------- R3：v1 降级任务行为不变 ----------

def test_v1_degraded_task_rejects_product_from_stage(client):
    # 场景：v1 任务请求 from_stage="product" 重试 → 400 VALIDATION_ERROR（field=from_stage）
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, workflow_version=1)

    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "product"})

    assert resp.status_code == 400
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "from_stage"


def test_v1_degraded_task_retry_keeps_legacy_stages(client):
    # 场景：v1 任务缺省重试回退旧四段首段 insight，响应带 workflow_version=1（TaskRetryOut）
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, workflow_version=1)

    resp = client.post(f"/api/v1/tasks/{task_id}/retry")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["from_stage"] == "insight"
    assert body["task"]["workflow_version"] == 1


def test_v1_degraded_detail_keeps_empty_product(client):
    # 场景：v1 任务详情 product 段为空串（product 段不存在），已有旧段内容正常读出
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, workflow_version=1, result={"insight": "旧洞察正文"})

    detail = client.get(f"/api/v1/tasks/{task_id}").json()["task"]

    assert detail["workflow_version"] == 1
    assert detail["sections"]["product"] == ""
    assert detail["sections"]["insight"] == "旧洞察正文"


# ---------- R3/R5：v2 断点重试校验 ----------

def test_v2_retry_missing_product_returns_409(client):
    # 场景：v2 空任务从 insight 断点重试 → 409 MISSING_PREREQUISITE，缺失前置仅为 product
    task_id = task_manager.create_task()

    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "insight"})

    assert resp.status_code == 409
    error = resp.json()["error"]
    assert error["code"] == "MISSING_PREREQUISITE"
    assert error["details"]["stage"] == "insight"
    assert error["details"]["missing"] == ["product"]


def test_v2_breakpoint_retry_from_listing_preserves_product_and_insight(client):
    # 场景：v2 任务从 listing 断点重试，product/insight 的内容、版本、时间、历史均保留
    task_id = _create(client)
    before_product = _snapshot(task_id, "product")
    before_insight = _snapshot(task_id, "insight")

    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "listing"})

    assert resp.status_code == 200, resp.text
    assert resp.json()["from_stage"] == "listing"
    assert client.get(f"/api/v1/tasks/{task_id}").json()["task"]["status"] == "done"
    assert _snapshot(task_id, "product") == before_product
    assert _snapshot(task_id, "insight") == before_insight


# ---------- R1：旧 /api 入口与导出配套 ----------

def test_legacy_api_create_writes_workflow_version_two(client):
    # 场景：旧 /api/generate 演示入口创建的任务同样写 v2 并跑四段演示流水线
    resp = client.post("/api/generate", json={"product": "保温杯"})

    assert resp.status_code == 200, resp.text
    task_id = resp.json()["task_id"]
    task = task_manager.get_task(task_id)
    assert task["workflow_version"] == 2
    assert task["status"] == "done"
    assert task["result"].get("product")


def test_export_accepts_product_in_versions_whitelist(client):
    # 场景：versions 携带 product 不再报「不支持的段落」，进入历史正文校验（无版本 → 422）
    task_id = task_manager.create_task()

    resp = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md", "versions": {"product": 1}})

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VERSION_NOT_FOUND"


def test_markdown_export_renders_product_first(client):
    # 场景：md 导出 selected 含 product 且正文非空时，在最前渲染「## 产品分析」节（不编号），四段编号顺序不变
    # （契约语义为 selected 含 product 才渲染；DEFAULT_SECTIONS 仍为旧四段，v2 全导由调用方显式传 sections）
    # M27（C-TEST-ADAPT@1）：本用例测渲染行为而非 review 门槛；种子显式降级 v1 避开 v2 导出新门槛
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, status="done", info={"product": "保温杯"}, workflow_version=1)
    task_manager.append_result(
        task_id,
        product="## 产品定位\n- 保温杯，只复述用户资料。",
        insight="洞察正文",
        listing="文案正文",
        compliance=[{"item": "标签", "risk_level": "绿", "basis": "b", "action": "a"}],
        quality="质检正文",
    )

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "sections": ["product", "insight", "listing", "compliance", "quality"]},
    )

    assert resp.status_code == 200, resp.text
    text = resp.text
    assert "## 产品分析" in text
    assert "保温杯，只复述用户资料。" in text
    assert text.index("## 产品分析") < text.index("## 一、市场洞察")
    assert text.index("## 一、市场洞察") < text.index("## 二、上架文案（中文）")


def test_markdown_export_skips_missing_product_section(client):
    # 场景：v1 任务无 product 内容，sections 携带 product 时该节自动跳过，导出成功不报错
    # M27（C-TEST-ADAPT@1）：被测语义即 v1 任务；新任务默认 v2，种子显式降级保持行为断言不变
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, status="done", info={"product": "保温杯"}, workflow_version=1)
    task_manager.append_result(task_id, insight="洞察正文")

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "sections": ["product", "insight"]},
    )

    assert resp.status_code == 200, resp.text
    assert "## 产品分析" not in resp.text
    assert "## 一、市场洞察" in resp.text


# ---------- R1：openapi 响应模型 ----------

def test_openapi_task_schemas_include_workflow_version():
    # 场景：app.openapi() 的 components/schemas 含六个新任务响应模型，TaskBriefOut 带 workflow_version
    schema = app.openapi()

    expected = {"TaskBriefOut", "TaskCreateOut", "TaskRetryOut", "TaskListItemOut", "TaskListOut", "TaskDetailOut"}
    assert expected <= set(schema["components"]["schemas"])
    props = schema["components"]["schemas"]["TaskBriefOut"]["properties"]
    assert "workflow_version" in props