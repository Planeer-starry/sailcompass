"""M8c 验收：按版本导出 + 合规快照校验（C-M8C-TESTS@1）。

覆盖 7 类验收场景与非法输入：历史版拦截、缺快照、版本不存在、跨任务拒绝、
历史版成功导出（断言正文为该版本内容）、快照红黄待处理、旧客户端行为不变，
以及非法段名 / 非法版本值的 400、任务不存在 404。

数据直接用 conftest 注入的 MemoryRepository 搭建（不触发后台流水线）：
create_task → append_result 四段 → 每段 add_revision v1 + set_current_version，
再追加 listing v2 作为当前版，并按需调用 add_compliance_snapshot 造历史快照。
"""
from __future__ import annotations

from app.storage.repository import get_repository

INFO = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时",
    "params": "500ml",
    "category": "家居",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["en"],
}

# 当前版合规：无红黄待处理（用于“当前版合规通过”的前提）
CLEAN_ROWS = [
    {
        "item": "包装标识",
        "risk_level": "绿",
        "basis": "已符合要求",
        "action": "",
        "need_verify": "否",
        "action_status": "已确认",
    },
]

# 历史快照里的红黄待处理行
PENDING_ROWS = [
    {
        "item": "虚假宣传：100% 防水",
        "risk_level": "红",
        "basis": "跨境电商广告法禁止绝对化用语",
        "action": "删除“100% 防水”表述",
        "need_verify": "是",
        "action_status": "待处理",
    },
    {
        "item": "材质标注缺失",
        "risk_level": "黄",
        "basis": "部分平台要求标注材质",
        "action": "补充材质说明",
        "need_verify": "否",
        "action_status": "待处理",
    },
]

FULL_V1 = {"insight": 1, "listing": 1, "compliance": 1, "quality": 1}

LISTING_V1 = "文案历史版A：采用食品级不锈钢"
LISTING_V2 = "文案当前版B：全面升级，久用如新"


def _seed(repo, *, current_rows, with_listing_v1=True):
    """搭建一个四段齐全、listing 有 v1/v2 两个版本的任务，返回 task_id。

    M27（C-TEST-ADAPT@1）：本文件测的是 M8c 既有导出门槛语义；新任务默认 v2 会
    触发 compliance_review 新门槛，种子显式降级 v1 保持被测行为不变。
    """
    task_id = repo.create_task()
    repo.update_task(task_id, info=INFO, workflow_version=1)
    repo.append_result(
        task_id,
        insight="洞察当前版",
        listing=LISTING_V2,
        compliance=current_rows,
        quality="质检当前版",
    )
    repo.add_revision(task_id, "insight", "洞察当前版", "首次直出", version=1)
    repo.add_revision(task_id, "compliance", "合规体检当前版", "首次直出", version=1)
    repo.add_revision(task_id, "quality", "质检当前版", "首次直出", version=1)
    for section in ("insight", "compliance", "quality"):
        repo.set_current_version(task_id, section, 1)
    if with_listing_v1:
        repo.add_revision(task_id, "listing", LISTING_V1, "首次直出", version=1)
    repo.add_revision(task_id, "listing", LISTING_V2, "改写", version=2)
    repo.set_current_version(task_id, "listing", 2)
    return task_id


def _error(resp) -> dict:
    return resp.json()["error"]


# ---------- 场景 1：当前版合规通过，历史版未通过 → 拦截 ----------

def test_historic_version_blocked_when_current_clean_but_snapshot_pending(client):
    repo = get_repository()
    task_id = _seed(repo, current_rows=CLEAN_ROWS)
    # 历史快照（listing=1 那一次校验）里存在红黄待处理
    repo.add_compliance_snapshot(task_id, FULL_V1, PENDING_ROWS)

    # 前提：当前版合规通过（pending == 0）
    assert repo.pending_compliance_count(task_id) == 0

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"listing": 1}},
    )

    assert resp.status_code == 422, resp.text
    error = _error(resp)
    assert error["code"] == "COMPLIANCE_PENDING"
    assert error["details"]["pending"] == 2


# ---------- 场景 2：历史版缺快照 → MISSING_COMPLIANCE_SNAPSHOT ----------

def test_historic_version_missing_snapshot(client):
    repo = get_repository()
    task_id = _seed(repo, current_rows=CLEAN_ROWS)

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"listing": 1}},
    )

    assert resp.status_code == 422, resp.text
    error = _error(resp)
    assert error["code"] == "MISSING_COMPLIANCE_SNAPSHOT"
    assert "重跑合规" in error["message"]
    assert error["details"]["versions"] == FULL_V1


# ---------- 场景 3：版本不存在 → VERSION_NOT_FOUND 并指明段与版本 ----------

def test_version_not_found_reports_section_and_version(client):
    repo = get_repository()
    task_id = _seed(repo, current_rows=CLEAN_ROWS)

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"listing": 99}},
    )

    assert resp.status_code == 422, resp.text
    error = _error(resp)
    assert error["code"] == "VERSION_NOT_FOUND"
    assert error["details"] == {"section": "listing", "version": 99}
    assert "listing" in error["message"] and "99" in error["message"]


# ---------- 场景 4：版本属于其他任务 → 拒绝（不得跨任务导出） ----------

def test_version_of_other_task_is_rejected(client):
    repo = get_repository()
    # 本任务没有 listing v1（只有 v2）
    task_id = _seed(repo, current_rows=CLEAN_ROWS, with_listing_v1=False)
    # 另一个任务拥有 listing v1，且内容明显不同
    other = _seed(repo, current_rows=CLEAN_ROWS)
    assert repo.get_section_content_by_version(other, "listing", 1) == LISTING_V1

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"listing": 1}},
    )

    assert resp.status_code == 422, resp.text
    error = _error(resp)
    assert error["code"] == "VERSION_NOT_FOUND"
    assert error["details"] == {"section": "listing", "version": 1}


# ---------- 场景 5：历史版成功导出，正文为该版本内容（非当前版） ----------

def test_historic_version_exports_its_own_content(client):
    repo = get_repository()
    task_id = _seed(repo, current_rows=CLEAN_ROWS)
    repo.add_compliance_snapshot(task_id, FULL_V1, CLEAN_ROWS)

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"listing": 1}},
    )

    assert resp.status_code == 200, resp.text
    assert "text/markdown" in resp.headers["content-type"]
    body = resp.content.decode("utf-8")
    # 下载正文必须等于历史版内容，而不是当前版
    assert LISTING_V1 in body
    assert LISTING_V2 not in body
    assert "洞察当前版" in body


# ---------- 场景 6：快照红黄待处理 pending > 0 → details 携带 pending ----------

def test_snapshot_pending_details_carry_pending_count(client):
    repo = get_repository()
    task_id = _seed(repo, current_rows=CLEAN_ROWS)
    repo.add_compliance_snapshot(task_id, FULL_V1, PENDING_ROWS)

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "docx", "versions": {"listing": 1}},
    )

    assert resp.status_code == 422, resp.text
    error = _error(resp)
    assert error["code"] == "COMPLIANCE_PENDING"
    assert error["details"]["pending"] > 0


# ---------- 场景 7：旧客户端（不传 versions）行为不变 ----------

def test_legacy_client_exports_current_version_when_clean(client):
    repo = get_repository()
    task_id = _seed(repo, current_rows=CLEAN_ROWS)
    # 当前版 pending == 0，允许导出
    assert repo.pending_compliance_count(task_id) == 0

    resp = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})

    assert resp.status_code == 200, resp.text
    body = resp.content.decode("utf-8")
    # 旧行为：使用当前版正文（listing v2），历史版不应出现
    assert LISTING_V2 in body
    assert LISTING_V1 not in body


def test_legacy_client_blocked_when_current_pending(client):
    repo = get_repository()
    task_id = _seed(repo, current_rows=PENDING_ROWS)
    assert repo.pending_compliance_count(task_id) == 2

    resp = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})

    assert resp.status_code == 422, resp.text
    error = _error(resp)
    assert error["code"] == "COMPLIANCE_PENDING"
    assert error["details"]["pending"] == 2


# ---------- 场景 8：非法输入 400 / 任务不存在 404 ----------

def test_invalid_section_name_returns_400(client):
    repo = get_repository()
    task_id = _seed(repo, current_rows=CLEAN_ROWS)

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"bogus": 1}},
    )

    assert resp.status_code == 400, resp.text
    error = _error(resp)
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "versions.bogus"


def test_invalid_version_value_returns_400(client):
    repo = get_repository()
    task_id = _seed(repo, current_rows=CLEAN_ROWS)

    resp = client.post(
        f"/api/v1/tasks/{task_id}/export",
        json={"format": "md", "versions": {"listing": 0}},
    )

    assert resp.status_code == 400, resp.text
    error = _error(resp)
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "versions.listing"


def test_export_missing_task_returns_404(client):
    resp = client.post(
        "/api/v1/tasks/no-such-task/export",
        json={"format": "md", "versions": {"listing": 1}},
    )

    assert resp.status_code == 404, resp.text
    assert _error(resp)["code"] == "NOT_FOUND"