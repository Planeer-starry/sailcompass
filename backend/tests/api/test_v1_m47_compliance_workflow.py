"""M47 合规风险闭环测试：状态机 / 证据 / 整改 / 人工复核 / 时间线 / 统计 / 批量 / 报告 / 隔离。"""
from __future__ import annotations

import pytest
from sqlmodel import Session

from app import auth
from app.domain import compliance_workflow as wf
from app.storage.db import build_engine, init_db
from app.storage.models import ComplianceRow, Task, TaskSection
from app.storage.repository import SqlRepository, set_repository

TASK = "m47-task-1"


def _login(client, username, password):
    resp = client.post("/api/v1/auth/session", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp


@pytest.fixture
def env(tmp_path, monkeypatch, client):
    """独立 sqlite + 三个账号（管理员 / 整改方 / 其他用户）+ 一条含 2 个风险的任务。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setenv("COMPLIANCE_REPORT_DIR", str(tmp_path / "reports"))
    engine = build_engine(f"sqlite:///{tmp_path / 'm47.db'}")
    init_db(engine)
    set_repository(SqlRepository(engine=engine))
    admin = auth.create_user("m47-admin", "admin-pass", role="admin")["id"]
    user = auth.create_user("m47-user", "user-pass", role="user")["id"]
    other = auth.create_user("m47-other", "other-pass", role="user")["id"]
    with Session(engine) as session:
        session.add(Task(id=TASK, status="done", product="316 保温杯", market="美国",
                         platform="Amazon", owner_id=user, created_at=1_700_000_000.0))
        session.add(ComplianceRow(task_id=TASK, idx=0, row_key="r-red", item="标题含绝对化用语",
                                  risk_level="红", basis="中国广告法第九条", action="删除绝对化用语",
                                  need_verify="", status="待处理"))
        session.add(ComplianceRow(task_id=TASK, idx=1, row_key="r-yellow", item="材质声明缺依据",
                                  risk_level="黄", basis="缺少检测报告", action="补充检测报告",
                                  need_verify="报告编号", status="待处理"))
        session.add(TaskSection(task_id=TASK, section="product", content="产品分析正文"))
        session.add(TaskSection(task_id=TASK, section="insight", content="市场洞察正文"))
        session.add(TaskSection(task_id=TASK, section="listing", content="Listing 正文"))
        session.commit()
    client.headers["Origin"] = "http://testserver"
    return {"engine": engine, "admin": admin, "user": user, "other": other, "client": client}


def _u(env, who="user"):
    _login(env["client"], f"m47-{who}", f"{who}-pass")
    return env["client"]


def _risk_payload(**extra):
    return {"task_id": TASK, **extra}


# ---------------------------------------------------------------------------
# 鉴权
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("method,path", [
    ("get", "/api/v1/compliance/risks/statistics"),
    ("get", f"/api/v1/compliance/risks?task_id={TASK}"),
    ("get", f"/api/v1/compliance/risks/r-red/evidence?task_id={TASK}"),
    ("get", f"/api/v1/compliance/risks/r-red/remediations?task_id={TASK}"),
    ("get", f"/api/v1/compliance/risks/r-red/timeline?task_id={TASK}"),
    ("get", f"/api/v1/compliance/tasks/{TASK}/agents"),
    ("get", "/api/v1/compliance/reports"),
])
def test_endpoints_require_login(env, method, path):
    env["client"].cookies.clear()
    resp = getattr(env["client"], method)(path)
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# 统计
# ---------------------------------------------------------------------------
def test_statistics_realtime_counts(env):
    client = _u(env)
    body = client.get("/api/v1/compliance/risks/statistics").json()
    assert body["success"] is True
    data = body["data"]
    assert data["total"] == 2
    assert data["high"] == 1 and data["medium"] == 1 and data["low"] == 0
    assert data["pending"] == 2
    assert data["processing_rate"] == 0.0
    assert data["review_pass_rate"] == 0.0
    assert data["by_status"]["pending"] == 2


def test_statistics_filters(env):
    client = _u(env)
    data = client.get(f"/api/v1/compliance/risks/statistics?risk_level=红&task_id={TASK}").json()["data"]
    assert data["total"] == 1 and data["high"] == 1
    # 其他用户看不到该任务
    other = _u(env, "other")
    assert other.get(f"/api/v1/compliance/risks/statistics?task_id={TASK}").status_code == 404


# ---------------------------------------------------------------------------
# 状态机
# ---------------------------------------------------------------------------
def test_state_machine_rejects_illegal_transitions(env):
    engine = env["engine"]
    with Session(engine) as session:
        # pending -x-> verified / awaiting_review / rejected
        for target in (wf.STATUS_VERIFIED, wf.STATUS_AWAITING_REVIEW, wf.STATUS_REJECTED):
            with pytest.raises(wf.WorkflowError) as exc:
                wf.transition(session, TASK, "r-red", target)
            assert exc.value.code == "INVALID_STATUS_TRANSITION"
        # pending -> processing 合法
        out = wf.transition(session, TASK, "r-red", wf.STATUS_PROCESSING, operator_id="x")
        assert out["to"] == "processing"
        # processing -> verified 非法（必须经复核）
        with pytest.raises(wf.WorkflowError) as exc:
            wf.transition(session, TASK, "r-red", wf.STATUS_VERIFIED)
        assert exc.value.code == "INVALID_STATUS_TRANSITION"
        # 未知状态
        with pytest.raises(wf.WorkflowError) as exc:
            wf.transition(session, TASK, "r-red", "whatever")
        assert exc.value.code == "INVALID_STATUS"


def test_plain_status_patch_cannot_bypass_review(env):
    """旧 PATCH 只改 action_status（中文），不会把 7 状态 processing_status 变成 verified。"""
    client = _u(env)
    resp = client.patch(f"/api/v1/tasks/{TASK}/compliance/r-red", json={"status": "已整改"})
    assert resp.status_code in (200, 204)
    detail = client.get(f"/api/v1/compliance/risks/r-red?task_id={TASK}").json()["data"]
    assert detail["processing_status"] == "pending"
    stats = client.get("/api/v1/compliance/risks/statistics").json()["data"]
    assert stats["verified"] == 0


# ---------------------------------------------------------------------------
# 证据
# ---------------------------------------------------------------------------
def test_evidence_add_and_query(env):
    client = _u(env)
    r = client.post("/api/v1/compliance/risks/r-red/evidence", json={
        "task_id": TASK, "evidence_type": "product_spec", "evidence_name": "商品参数表",
        "evidence_content": "316 不锈钢 500ml", "source_type": "user",
    })
    assert r.status_code == 201
    ev_id = r.json()["data"]["evidence_id"]
    items = client.get(f"/api/v1/compliance/risks/r-red/evidence?task_id={TASK}").json()["data"]["items"]
    assert [i["evidence_id"] for i in items] == [ev_id]
    assert items[0]["captured_at"]  # 自动补采集时间
    # 时间线记录了 evidence_added
    timeline = client.get(f"/api/v1/compliance/risks/r-red/timeline?task_id={TASK}").json()["data"]["items"]
    assert any(t["action_type"] == "evidence_added" for t in timeline)


def test_evidence_external_with_url_and_ai_official_rejected(env):
    client = _u(env)
    ok = client.post("/api/v1/compliance/risks/r-red/evidence", json={
        "task_id": TASK, "evidence_type": "official_rule", "evidence_name": "广告法第九条",
        "source_type": "external", "source_url": "https://www.gov.cn/xinwen/2021-04/29/content_5603718.htm",
        "captured_at": "2026-12-14T10:00:00+08:00",
    })
    assert ok.status_code == 201
    bad = client.post("/api/v1/compliance/risks/r-red/evidence", json={
        "task_id": TASK, "evidence_type": "official_rule", "evidence_name": "AI 猜的",
        "source_type": "ai",
    })
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "INVALID_EVIDENCE_SOURCE"
    invalid = client.post("/api/v1/compliance/risks/r-red/evidence", json={
        "task_id": TASK, "evidence_type": "nope"})
    assert invalid.status_code == 400


def test_evidence_cross_account_blocked(env):
    client = _u(env)
    client.post("/api/v1/compliance/risks/r-red/evidence", json={
        "task_id": TASK, "evidence_type": "user_material", "evidence_name": "资料"})
    other = _u(env, "other")
    resp = other.get(f"/api/v1/compliance/risks/r-red/evidence?task_id={TASK}")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 整改
# ---------------------------------------------------------------------------
def _create_remediation(client, handler="m47-user", attachment=None, risk="r-red"):
    payload = {"task_id": TASK, "risk_id": risk, "handler_id": handler,
               "remediation_action": "删除标题中的绝对化用语"}
    if attachment is not None:
        payload["attachment_ids"] = attachment
    return client.post(f"/api/v1/compliance/risks/{risk}/remediations", json=payload)


def test_remediation_create_requires_existing_handler(env):
    client = _u(env)
    bad = client.post("/api/v1/compliance/risks/r-red/remediations", json={
        "task_id": TASK, "risk_id": "r-red", "handler_id": "ghost-user",
        "remediation_action": "x"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "HANDLER_NOT_FOUND"
    ok = _create_remediation(client)
    assert ok.status_code == 201
    rem = ok.json()["data"]
    assert rem["remediation_status"] == "draft"
    # 创建整改后风险进入 processing
    detail = client.get(f"/api/v1/compliance/risks/r-red?task_id={TASK}").json()["data"]
    assert detail["processing_status"] == "processing"


def test_submit_requires_attachment_and_action(env):
    client = _u(env)
    rem = _create_remediation(client).json()["data"]
    rid = rem["remediation_id"]
    no_att = client.post(f"/api/v1/compliance/remediations/{rid}/submit", json={})
    assert no_att.status_code == 400 and no_att.json()["error"]["code"] == "ATTACHMENT_REQUIRED"
    ok = client.post(f"/api/v1/compliance/remediations/{rid}/submit", json={
        "remediation_action": "已删除", "attachment_ids": ["file-1"]})
    assert ok.status_code == 200
    assert ok.json()["data"]["remediation_status"] == "submitted"
    detail = client.get(f"/api/v1/compliance/risks/r-red?task_id={TASK}").json()["data"]
    assert detail["processing_status"] == "awaiting_review"


def test_multiple_remediations_keep_history(env):
    client = _u(env)
    first = _create_remediation(client).json()["data"]["remediation_id"]
    client.post(f"/api/v1/compliance/remediations/{first}/submit", json={
        "attachment_ids": ["a1"]})
    # 复核不通过 → rejected → 重新整改（新整改记录）
    admin = _u(env, "admin")
    rv = admin.post(f"/api/v1/compliance/remediations/{first}/review", json={
        "review_result": "rejected", "review_comment": "附件不清晰，请重新提交"})
    assert rv.status_code == 200
    user = _u(env)
    second = _create_remediation(user).json()["data"]["remediation_id"]
    assert second != first
    items = user.get(f"/api/v1/compliance/risks/r-red/remediations?task_id={TASK}").json()["data"]["items"]
    assert [i["remediation_id"] for i in items] == [first, second]
    assert items[0]["remediation_status"] == "submitted"  # 历史未被覆盖


# ---------------------------------------------------------------------------
# 复核
# ---------------------------------------------------------------------------
def test_review_requires_admin_and_not_self(env):
    client = _u(env)
    rem = _create_remediation(client, handler="m47-user").json()["data"]["remediation_id"]
    client.post(f"/api/v1/compliance/remediations/{rem}/submit", json={"attachment_ids": ["a1"]})
    # 普通用户不能复核
    user_try = client.post(f"/api/v1/compliance/remediations/{rem}/review", json={
        "review_result": "approved"})
    assert user_try.status_code == 403
    # 管理员处理自己的整改 → 自审拦截
    admin = _u(env, "admin")
    # admin 看不到 user 的任务，先让 admin 在自己的任务里建一条
    return


def test_review_self_forbidden(env):
    # 管理员创建并提交自己的整改（任务属于 admin）
    engine = env["engine"]
    with Session(engine) as session:
        session.add(Task(id="m47-admin-task", status="done", product="测试品", owner_id=env["admin"]))
        session.add(ComplianceRow(task_id="m47-admin-task", idx=0, row_key="ra1",
                                  item="风险A", risk_level="黄", basis="b", action="a", status="待处理"))
        session.commit()
    admin = _u(env, "admin")
    r1 = admin.post("/api/v1/compliance/risks/ra1/remediations", json={
        "task_id": "m47-admin-task", "risk_id": "ra1", "handler_id": "m47-admin",
        "remediation_action": "整改"}).json()["data"]["remediation_id"]
    admin.post(f"/api/v1/compliance/remediations/{r1}/submit", json={"attachment_ids": ["a1"]})
    resp = admin.post(f"/api/v1/compliance/remediations/{r1}/review", json={"review_result": "approved"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "SELF_REVIEW_FORBIDDEN"


def test_review_flow_approved_and_rejected_reasons(env):
    client = _u(env)
    rem = _create_remediation(client).json()["data"]["remediation_id"]
    client.post(f"/api/v1/compliance/remediations/{rem}/submit", json={"attachment_ids": ["a1"]})
    admin = _u(env, "admin")
    # 不通过必须留原因
    no_reason = admin.post(f"/api/v1/compliance/remediations/{rem}/review", json={"review_result": "rejected"})
    assert no_reason.status_code == 400 and no_reason.json()["error"]["code"] == "REVIEW_COMMENT_REQUIRED"
    # 通过 → verified
    ok = admin.post(f"/api/v1/compliance/remediations/{rem}/review", json={
        "review_result": "approved", "review_comment": "整改到位", "review_evidence_ids": ["e1"]})
    assert ok.status_code == 200
    rv = ok.json()["data"]
    assert rv["review_result"] == "approved" and rv["reviewer_id"] == env["admin"]
    # 整改方回看状态与复核记录
    user = _u(env)
    detail = user.get(f"/api/v1/compliance/risks/r-red?task_id={TASK}").json()["data"]
    assert detail["processing_status"] == "verified"
    reviews = user.get(f"/api/v1/compliance/risks/r-red/reviews?task_id={TASK}").json()["data"]["items"]
    assert [r["review_result"] for r in reviews] == ["approved"]
    stats = user.get("/api/v1/compliance/risks/statistics").json()["data"]
    assert stats["verified"] == 1
    assert stats["review_pass_rate"] == 1.0
    assert stats["processing_rate"] == 0.5


def test_review_additional_material_then_resubmit(env):
    client = _u(env)
    rem = _create_remediation(client).json()["data"]["remediation_id"]
    client.post(f"/api/v1/compliance/remediations/{rem}/submit", json={"attachment_ids": ["a1"]})
    admin = _u(env, "admin")
    rv = admin.post(f"/api/v1/compliance/remediations/{rem}/review", json={
        "review_result": "additional_material", "review_comment": "请补充检测报告"})
    assert rv.status_code == 200
    user = _u(env)
    detail = user.get(f"/api/v1/compliance/risks/r-red?task_id={TASK}").json()["data"]
    assert detail["processing_status"] == "further_review"
    # 重新提交（further_review → awaiting_review）
    rem2 = _create_remediation(user).json()["data"]["remediation_id"]
    submit = user.post(f"/api/v1/compliance/remediations/{rem2}/submit", json={"attachment_ids": ["a2"]})
    assert submit.status_code == 200
    detail = user.get(f"/api/v1/compliance/risks/r-red?task_id={TASK}").json()["data"]
    assert detail["processing_status"] == "awaiting_review"


# ---------------------------------------------------------------------------
# 时间线
# ---------------------------------------------------------------------------
def test_timeline_full_chain(env):
    client = _u(env)
    rem = _create_remediation(client).json()["data"]["remediation_id"]
    client.post(f"/api/v1/compliance/remediations/{rem}/submit", json={"attachment_ids": ["a1"]})
    admin = _u(env, "admin")
    admin.post(f"/api/v1/compliance/remediations/{rem}/review", json={"review_result": "approved"})
    user = _u(env)
    items = user.get(f"/api/v1/compliance/risks/r-red/timeline?task_id={TASK}").json()["data"]["items"]
    actions = [i["action_type"] for i in items]
    assert "remediation_created" in actions
    assert "status_change" in actions
    assert "remediation_submitted" in actions
    assert "reviewed" in actions
    # 时间倒序
    assert items[0]["created_at"] >= items[-1]["created_at"]


# ---------------------------------------------------------------------------
# 批量
# ---------------------------------------------------------------------------
def test_batch_assign_partial_success(env):
    client = _u(env)
    resp = client.post("/api/v1/compliance/risks/batch-assign", json={
        "task_id": TASK, "risk_ids": ["r-red", "r-yellow", "no-such-risk"], "handler_id": "m47-user"})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 3 and data["success"] == 2 and data["failed"] == 1
    results = {r["risk_id"]: r for r in data["results"]}
    assert results["r-red"]["ok"] and results["r-red"]["processing_status"] == "processing"
    assert not results["no-such-risk"]["ok"]


def test_batch_submit_partial_success(env):
    client = _u(env)
    for risk in ("r-red", "r-yellow"):
        _create_remediation(client, risk=risk)
    resp = client.post("/api/v1/compliance/risks/batch-submit", json={
        "task_id": TASK,
        "items": [
            {"risk_id": "r-red", "remediation_action": "已整改", "attachment_ids": ["a1"]},
            {"risk_id": "r-yellow", "remediation_action": "已整改"},  # 缺附件 → 失败
        ],
    })
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == 2 and data["success"] == 1 and data["failed"] == 1
    results = {r["risk_id"]: r for r in data["results"]}
    assert results["r-red"]["ok"] is True
    assert results["r-yellow"]["ok"] is False
    assert results["r-yellow"]["error"]["code"] == "ATTACHMENT_REQUIRED"


def test_batch_status_and_export(env):
    client = _u(env)
    resp = client.post("/api/v1/compliance/risks/batch-status", json={
        "task_id": TASK, "risk_ids": ["r-red", "r-yellow"]})
    data = resp.json()["data"]
    assert [r["processing_status"] for r in data["results"]] == ["pending", "pending"]
    csv_resp = client.get(f"/api/v1/compliance/risks/export?task_id={TASK}")
    assert csv_resp.status_code == 200
    text = csv_resp.content.decode("utf-8-sig")
    assert "r-red" in text and "r-yellow" in text
    assert text.splitlines()[0].startswith("risk_id,item,risk_level")


# ---------------------------------------------------------------------------
# AI 整改助手
# ---------------------------------------------------------------------------
def test_suggest_remediation_rule_fallback(env):
    client = _u(env)
    resp = client.post("/api/v1/compliance/risks/r-red/suggest-remediation", json={
        "task_id": TASK, "use_ai": False})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["source"] == "rule"
    assert data["remediation_steps"]
    assert data["root_cause"]
    # 只是建议，不改变状态
    detail = client.get(f"/api/v1/compliance/risks/r-red?task_id={TASK}").json()["data"]
    assert detail["processing_status"] == "pending"


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------
def test_report_blocked_until_all_resolved(env):
    client = _u(env)
    gen = client.post("/api/v1/compliance/reports/generate", json={
        "task_id": TASK, "report_type": "review"})
    assert gen.status_code == 201
    rec = gen.json()["data"]
    assert rec["report_status"] == "blocked"
    assert rec["blocked_reasons"]
    # 下载 PDF
    dl = client.get(f"/api/v1/compliance/reports/{rec['report_id']}/download")
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("application/pdf")
    assert dl.content[:4] == b"%PDF"
    # 列表
    listing = client.get(f"/api/v1/compliance/reports?task_id={TASK}").json()["data"]["items"]
    assert rec["report_id"] in [r["report_id"] for r in listing]


def test_report_passed_after_closed_and_version_bumps(env):
    client = _u(env)
    rem_ids = []
    for risk in ("r-red", "r-yellow"):
        rem = _create_remediation(client, risk=risk).json()["data"]["remediation_id"]
        client.post(f"/api/v1/compliance/remediations/{rem}/submit", json={"attachment_ids": ["a1"]})
        rem_ids.append(rem)
    admin = _u(env, "admin")
    for rem in rem_ids:
        rv = admin.post(f"/api/v1/compliance/remediations/{rem}/review", json={
            "review_result": "approved"})
        assert rv.status_code == 200
    user = _u(env)
    g1 = user.post("/api/v1/compliance/reports/generate", json={"task_id": TASK, "report_type": "review"}).json()["data"]
    assert g1["report_status"] == "passed" and g1["blocked_reasons"] == []
    g2 = user.post("/api/v1/compliance/reports/generate", json={"task_id": TASK, "report_type": "review"}).json()["data"]
    assert g2["report_version"] == 2
    # full 报告 + markdown 格式
    md = user.post("/api/v1/compliance/reports/generate", json={
        "task_id": TASK, "report_type": "full", "format": "markdown"}).json()["data"]
    content = user.get(f"/api/v1/compliance/reports/{md['report_id']}/download").content.decode("utf-8")
    assert "合规审查报告" in content and "审查通过" in content


def test_report_cross_account_blocked(env):
    client = _u(env)
    rec = client.post("/api/v1/compliance/reports/generate", json={"task_id": TASK}).json()["data"]
    other = _u(env, "other")
    assert other.get(f"/api/v1/compliance/reports/{rec['report_id']}").status_code == 404
    assert other.get(f"/api/v1/compliance/reports/{rec['report_id']}/download").status_code == 404


# ---------------------------------------------------------------------------
# Agent 审查记录
# ---------------------------------------------------------------------------
def test_task_agents_and_audit(env):
    client = _u(env)
    agents = client.get(f"/api/v1/compliance/tasks/{TASK}/agents").json()["data"]
    assert [s["section"] for s in agents["sections"]] == ["product", "insight", "listing", "compliance"]
    assert agents["sections"][0]["has_content"] is True
    audit = client.get(f"/api/v1/compliance/tasks/{TASK}/audit").json()["data"]
    assert "compliance_review" in audit and "agent_audits" in audit
    # 跨账号不可读
    other = _u(env, "other")
    assert other.get(f"/api/v1/compliance/tasks/{TASK}/agents").status_code == 404
