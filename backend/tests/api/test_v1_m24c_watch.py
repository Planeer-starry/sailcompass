"""M24c 合规检查接口测试（/api/v1/compliance/watch 4 端点）。

覆盖 C-API-WATCH@1 与 C-WATCH-DOMAIN@1 的冻结语义：
- 权限四态（visitor 401 / 失效会话 401 / user|machine 403 / admin 200）；
- POST scans 幂等（进行中复用同一 Check）与轮询 queued→succeeded；
- apply 先全量校验后写入（七类错误映射、幂等重复提交、revision+1）；
- 抓取失败红线（失败≠确认无变化：warnings 非空、不写快照、不产生 change）；
- 首扫建基线空数组、stale 投影不落库、来源配置必须 HTTPS。
抓取与 LLM 全部经 set_injectables 注入 mock，测试不联网。
"""
from __future__ import annotations

import hashlib
import json
import re
import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.compliance_sources import COMPLIANCE_SOURCES
from app.domain import compliance_watch as cw
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"
WATCH = "/api/v1/compliance/watch"
SCANS = "/api/v1/compliance/watch/scans"


# ---------------------------------------------------------------------------
# 基座：环境 / 客户端 / 离线注入安全网 / repo 造数
# ---------------------------------------------------------------------------

@pytest.fixture
def env(monkeypatch):
    """启用账号系统并清空机器 App-Key / 限流，避免干扰。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    return monkeypatch


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _login(client: TestClient, username: str, password: str):
    return client.post(
        "/api/v1/auth/session",
        json={"username": username, "password": password},
        headers={"Origin": ORIGIN},
    )


def _admin_client() -> TestClient:
    client = _client()
    resp = _login(client, "admin", "secret")
    assert resp.status_code == 200, resp.text
    return client


def _user_client(username: str = "alice", password: str = "pw123") -> TestClient:
    auth.create_user(username, password, role="user")
    client = _client()
    assert _login(client, username, password).status_code == 200
    return client


def _uid(client: TestClient) -> str:
    return client.get("/api/v1/auth/session").json()["user"]["id"]


def _post(client: TestClient, path: str, **kwargs):
    """带可信 Origin 的写请求（带会话 Cookie 的写请求必须同源）。"""
    return client.post(path, headers={"Origin": ORIGIN}, **kwargs)


def _deny_fetch(url: str):
    raise RuntimeError("offline guard: 测试未注入 fetcher，禁止真实网络")


def _deny_extract(text: str, source: dict):
    return None


@pytest.fixture(autouse=True)
def _offline_scan_manager():
    """测试隔离：重建扫描单例并默认注入离线实现（遗漏注入的路径也绝不联网）。"""
    cw.reset_scan_manager()
    cw.get_scan_manager().set_injectables(fetcher=_deny_fetch, extractor=_deny_extract)
    yield
    cw.reset_scan_manager()


def _wait_terminal(repo, scan_id: str, timeout: float = 5.0) -> dict:
    """轮询仓储直到 scan 到达终态，返回 Check 投影（与 API 轮询同构）。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        row = repo.get_compliance_scan(scan_id)
        if row is not None and row["status"] in ("succeeded", "failed"):
            return cw.build_check_payload(repo, row)
        time.sleep(0.02)
    pytest.fail(f"scan {scan_id} 未在 {timeout}s 内到达终态")


def _seed_import(repo, import_id: str, user_id: str, name: str = "gpsr-helper") -> None:
    repo.create_skill_import(import_id, user_id, name, "导入描述", "skill.md", "原始正文", "digest-" + import_id)


def _seed_scan_with_candidate(
    repo, scan_id: str, skill_id: str, scope: str, revision: int = 1, status: str = "ready"
) -> None:
    """经 repo（C-STORAGE@1）造 succeeded scan + 已核验 change + 候选。"""
    now = time.time()
    suffix = scan_id.replace("scan-", "")
    change_id = "change-" + suffix
    repo.create_compliance_scan(scan_id, "succeeded", now)
    repo.create_compliance_change(
        change_id, scan_id, "certification", "FCC 射频认证更新",
        "部分设备认证流程调整", "US", None,
        json.dumps([{"title": "FCC 设备授权", "url": "https://www.fcc.gov/equipment-authorization"}], ensure_ascii=False),
        now,
    )
    repo.create_skill_update_candidate(
        "cand-" + suffix, scan_id, skill_id, scope, revision,
        "候选更新摘要", json.dumps([change_id]), status, "候选补丁正文", now,
    )
    # 终态时间戳由域层写入（create 只落 queued 行）；repo 直造行需补齐
    repo.update_compliance_scan(scan_id, checked_at=now)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 权限四态（C-API-WATCH@1：visitor 401 / 失效会话 401 / user|machine 403 / admin 200）
# ---------------------------------------------------------------------------

def test_watch_visitor_401_auth_required(env):
    """未登录访问概览端点 → 401 AUTH_REQUIRED。"""
    with _client() as client:
        resp = client.get(WATCH)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_REQUIRED"


def test_watch_stale_cookie_401_session_expired(env):
    """携带失效会话 Cookie → 401 SESSION_EXPIRED（与未登录区分的可行动错误码）。"""
    with _client() as client:
        resp = client.get(WATCH, headers={"Cookie": f"{auth.SESSION_COOKIE_NAME}={'deadbeef' * 8}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "SESSION_EXPIRED"


def test_watch_user_403_forbidden(env):
    """已登录普通账号 → 403 FORBIDDEN。"""
    with _user_client() as client:
        resp = client.get(WATCH)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_watch_machine_app_key_403(env, monkeypatch):
    """机器身份（X-App-Key）不算管理员 → 403，不得借道合规检查。"""
    monkeypatch.setenv("SECURITY_APP_KEY", "machine-key")
    with _client() as client:
        resp = client.get(WATCH, headers={"X-App-Key": "machine-key"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_scan_endpoints_require_admin(env):
    """其余 3 个端点对 visitor 一律 401、对普通账号一律 403（无一条漏网）。"""
    repo = get_repository()
    repo.create_compliance_scan("scan-any", "succeeded", time.time())
    with _client() as visitor:
        assert visitor.post(SCANS, json={}, headers={"Origin": ORIGIN}).status_code == 401
        assert visitor.get(f"{SCANS}/scan-any").status_code == 401
        assert visitor.post(
            f"{SCANS}/scan-any/apply", json={"updates": []}, headers={"Origin": ORIGIN}
        ).status_code == 401
    with _user_client("bob", "pw456") as user:
        assert user.post(SCANS, json={}, headers={"Origin": ORIGIN}).status_code == 403
        assert user.get(f"{SCANS}/scan-any").status_code == 403
        assert user.post(
            f"{SCANS}/scan-any/apply", json={"updates": []}, headers={"Origin": ORIGIN}
        ).status_code == 403


# ---------------------------------------------------------------------------
# GET /watch：latest 投影
# ---------------------------------------------------------------------------

def test_watch_latest_null_when_no_scans(env):
    """无任何检查时 latest=null，能力位恒可操作。"""
    with _admin_client() as client:
        resp = client.get(WATCH)
    assert resp.status_code == 200
    assert resp.json() == {"can_scan": True, "can_apply": True, "latest": None}


def test_watch_latest_full_check_shape(env):
    """已有 succeeded 检查时 latest 为完整 Check：六键形状与 changes/skills 元素键集精确。"""
    repo = get_repository()
    _seed_scan_with_candidate(repo, "scan-shape", "commercial", "project")
    with _admin_client() as client:
        resp = client.get(WATCH)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"can_scan", "can_apply", "latest"}
    latest = body["latest"]
    assert set(latest) == {"id", "status", "checked_at", "warnings", "changes", "skills"}
    assert latest["id"] == "scan-shape" and latest["status"] == "succeeded"
    assert re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", latest["checked_at"])
    assert latest["warnings"] == []
    assert len(latest["changes"]) == 1
    assert set(latest["changes"][0]) == {"id", "kind", "title", "summary", "market", "effective_date", "sources"}
    assert latest["changes"][0]["kind"] == "certification"
    assert latest["changes"][0]["sources"] == [
        {"title": "FCC 设备授权", "url": "https://www.fcc.gov/equipment-authorization"}
    ]
    assert len(latest["skills"]) == 1
    assert set(latest["skills"][0]) == {"skill_id", "name", "revision", "summary", "change_ids", "status"}
    assert latest["skills"][0]["skill_id"] == "commercial"
    assert latest["skills"][0]["name"] == "commercial"
    assert latest["skills"][0]["status"] == "ready"
    assert latest["skills"][0]["change_ids"] == ["change-shape"]


# ---------------------------------------------------------------------------
# POST /scans：202 形状与幂等
# ---------------------------------------------------------------------------

def test_post_scan_202_queued_shape(env):
    """发起检查返回 202 + queued Check：无终态时间戳、无 change/候选。"""
    repo = get_repository()
    mgr = cw.get_scan_manager()
    mgr.set_injectables(fetcher=lambda url: ("页面正文", "text/html"), extractor=_deny_extract)
    with _admin_client() as client:
        resp = _post(client, SCANS, json={})
        assert resp.status_code == 202, resp.text
        scan = resp.json()["scan"]
        assert set(scan) == {"id", "status", "checked_at", "warnings", "changes", "skills"}
        assert scan["id"].startswith("scan-")
        assert scan["status"] == "queued"
        assert scan["checked_at"] is None
        assert scan["warnings"] == [] and scan["changes"] == [] and scan["skills"] == []
        # 等待后台线程落终态，避免线程池 shutdown 丢弃未开始任务
        _wait_terminal(repo, scan["id"])


def test_post_scan_idempotent_in_progress(env):
    """已有 queued/running 检查时 POST 返回同一 Check（不创建新 scan）。"""
    repo = get_repository()
    repo.create_compliance_scan("scan-inflight", "queued", time.time())
    with _admin_client() as client:
        resp = _post(client, SCANS, json={})
    assert resp.status_code == 202, resp.text
    assert resp.json()["scan"]["id"] == "scan-inflight"
    assert len(repo.list_compliance_scans()) == 1


def test_scan_polling_queued_to_succeeded(env):
    """轮询进入终态：succeeded、checked_at 为 ISO UTC Z、首扫建基线空数组。"""
    repo = get_repository()
    mgr = cw.get_scan_manager()
    mgr.set_injectables(fetcher=lambda url: ("官方页面正文", "text/html"), extractor=_deny_extract)
    with _admin_client() as client:
        scan_id = _post(client, SCANS, json={}).json()["scan"]["id"]
        final = None
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            poll = client.get(f"{SCANS}/{scan_id}")
            assert poll.status_code == 200, poll.text
            body = poll.json()["scan"]
            if body["status"] == "succeeded":
                final = body
                break
            assert body["status"] in ("queued", "running")
            time.sleep(0.02)
        assert final is not None, "轮询未在超时内到达 succeeded"
    assert final["id"] == scan_id
    assert final["checked_at"] is not None and final["checked_at"].endswith("Z")
    assert final["warnings"] == [] and final["changes"] == [] and final["skills"] == []


def test_get_scan_404_unknown_id(env):
    """查询不存在的检查 → 404 SCAN_NOT_FOUND。"""
    with _admin_client() as client:
        resp = client.get(f"{SCANS}/scan-ghost")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "SCAN_NOT_FOUND"


# ---------------------------------------------------------------------------
# POST /scans/{id}/apply：成功、幂等与七类错误映射
# ---------------------------------------------------------------------------

def test_apply_import_success_revision_and_content(env):
    """导入副本 apply 成功：revision+1、正文追加补丁、审计记录落库、候选转 applied。"""
    repo = get_repository()
    _seed_import(repo, "skill-imp1", "user-1")
    _seed_scan_with_candidate(repo, "scan-imp", "skill-imp1", "import")
    with _admin_client() as client:
        admin_uid = _uid(client)
        resp = _post(
            client,
            f"{SCANS}/scan-imp/apply",
            json={"updates": [{"skill_id": "skill-imp1", "expected_revision": 1}]},
        )
    assert resp.status_code == 200, resp.text
    scan = resp.json()["scan"]
    assert scan["skills"][0]["status"] == "applied"
    lifecycle = repo.get_skill_lifecycle("skill-imp1", "import")
    assert lifecycle["revision"] == 2 and lifecycle["enabled"] is True
    imported = repo.get_skill_import("skill-imp1")
    assert imported["content"].startswith("原始正文")
    assert "<!-- compliance-update scan-imp -->" in imported["content"]
    assert "候选补丁正文" in imported["content"]
    audits = repo.list_skill_update_audits("scan-imp")
    assert len(audits) == 1
    assert audits[0]["old_revision"] == 1 and audits[0]["new_revision"] == 2
    assert audits[0]["old_content"] == "原始正文"
    # 操作者 = apply 请求的登录账号 id（current_user_id）
    assert audits[0]["operator_id"] == admin_uid
    # 审计来源 = 关联 change 的官方 HTTPS 来源
    assert "https://www.fcc.gov/equipment-authorization" in audits[0]["sources_json"]


def test_apply_project_success_revision_and_audit(env):
    """项目内置 Skill apply 成功：revision+1、审计（无旧正文本体）、投影转 applied。"""
    repo = get_repository()
    _seed_scan_with_candidate(repo, "scan-proj", "commercial", "project")
    with _admin_client() as client:
        resp = _post(
            client,
            f"{SCANS}/scan-proj/apply",
            json={"updates": [{"skill_id": "commercial", "expected_revision": 1}]},
        )
    assert resp.status_code == 200, resp.text
    scan = resp.json()["scan"]
    assert scan["skills"][0]["status"] == "applied"
    assert repo.get_skill_lifecycle("commercial", "project")["revision"] == 2
    audits = repo.list_skill_update_audits("scan-proj")
    assert len(audits) == 1
    assert audits[0]["scope"] == "project" and audits[0]["old_content"] == ""
    assert audits[0]["old_revision"] == 1 and audits[0]["new_revision"] == 2


def test_apply_idempotent_repeat(env):
    """同一批候选（相同 skill_id 集合）重复提交 → 200 返回已有结果，不二次 revision+1。"""
    repo = get_repository()
    _seed_import(repo, "skill-imp1", "user-1")
    _seed_scan_with_candidate(repo, "scan-idem", "skill-imp1", "import")
    updates = {"updates": [{"skill_id": "skill-imp1", "expected_revision": 1}]}
    with _admin_client() as client:
        first = _post(client, f"{SCANS}/scan-idem/apply", json=updates)
        assert first.status_code == 200, first.text
        second = _post(client, f"{SCANS}/scan-idem/apply", json=updates)
    assert second.status_code == 200
    assert second.json() == first.json()
    assert repo.get_skill_lifecycle("skill-imp1", "import")["revision"] == 2
    assert len(repo.list_skill_update_audits("scan-idem")) == 1


def test_apply_scan_not_found_404(env):
    """apply 到不存在的 scan → 404 SCAN_NOT_FOUND。"""
    with _admin_client() as client:
        resp = _post(client, f"{SCANS}/scan-ghost/apply", json={"updates": [{"skill_id": "x", "expected_revision": 1}]})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "SCAN_NOT_FOUND"


def test_apply_scan_not_completed_409(env):
    """scan 未到 succeeded（queued）→ 409 SCAN_NOT_COMPLETED。"""
    repo = get_repository()
    repo.create_compliance_scan("scan-queued", "queued", time.time())
    with _admin_client() as client:
        resp = _post(
            client,
            f"{SCANS}/scan-queued/apply",
            json={"updates": [{"skill_id": "commercial", "expected_revision": 1}]},
        )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "SCAN_NOT_COMPLETED"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"updates": []},
        {"updates": [{}]},
        {"updates": [{"skill_id": "commercial"}]},
        {"updates": [{"skill_id": "commercial", "expected_revision": "1"}]},
        {"updates": ["not-a-dict"]},
    ],
    ids=["missing-updates", "empty-updates", "item-missing-fields", "item-missing-revision", "revision-not-int", "item-not-dict"],
)
def test_apply_validation_400(env, payload):
    """updates 结构非法（空/缺字段/类型错）→ 400 VALIDATION_ERROR。"""
    repo = get_repository()
    _seed_scan_with_candidate(repo, "scan-valid", "commercial", "project")
    with _admin_client() as client:
        resp = _post(client, f"{SCANS}/scan-valid/apply", json=payload)
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_apply_candidate_not_found_404(env):
    """updates 指向无候选的 skill_id → 404 CANDIDATE_NOT_FOUND。"""
    repo = get_repository()
    _seed_scan_with_candidate(repo, "scan-cnf", "commercial", "project")
    with _admin_client() as client:
        resp = _post(
            client,
            f"{SCANS}/scan-cnf/apply",
            json={"updates": [{"skill_id": "no-such-skill", "expected_revision": 1}]},
        )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "CANDIDATE_NOT_FOUND"


def test_apply_candidate_not_ready_409(env):
    """候选状态非 ready（review_required）→ 409 CANDIDATE_NOT_READY。"""
    repo = get_repository()
    _seed_scan_with_candidate(repo, "scan-nr", "commercial", "project", status="review_required")
    with _admin_client() as client:
        resp = _post(
            client,
            f"{SCANS}/scan-nr/apply",
            json={"updates": [{"skill_id": "commercial", "expected_revision": 1}]},
        )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CANDIDATE_NOT_READY"


def test_apply_revision_conflict_409(env):
    """expected_revision 与当前 lifecycle 修订号不符 → 409 LIFECYCLE_REVISION_CONFLICT。"""
    repo = get_repository()
    _seed_scan_with_candidate(repo, "scan-rc", "commercial", "project", revision=1)
    with _admin_client() as client:
        resp = _post(
            client,
            f"{SCANS}/scan-rc/apply",
            json={"updates": [{"skill_id": "commercial", "expected_revision": 3}]},
        )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "LIFECYCLE_REVISION_CONFLICT"


def test_apply_skill_disabled_409(env):
    """目标 Skill 已停用 → 409 SKILL_DISABLED。"""
    repo = get_repository()
    _seed_scan_with_candidate(repo, "scan-dis", "commercial", "project", revision=1)
    repo.upsert_skill_lifecycle("commercial", "project", "", False, 1, time.time())
    with _admin_client() as client:
        resp = _post(
            client,
            f"{SCANS}/scan-dis/apply",
            json={"updates": [{"skill_id": "commercial", "expected_revision": 1}]},
        )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "SKILL_DISABLED"


def test_apply_all_or_nothing_keeps_old_state(env):
    """先全量校验后写入：同批 updates 一条冲突 → 409 且合法条目不写入（保留旧内容）。"""
    repo = get_repository()
    _seed_import(repo, "skill-imp1", "user-1")
    _seed_import(repo, "skill-imp2", "user-1", "gpsr-b")
    _seed_scan_with_candidate(repo, "scan-atom", "skill-imp1", "import", revision=1)
    # skill-imp2 的目标 Skill 修订号已漂移（基准 5，申请方仍按 1 提交）→ 冲突
    repo.upsert_skill_lifecycle("skill-imp2", "import", "", True, 5, time.time())
    repo.create_skill_update_candidate(
        "cand-atom2", "scan-atom", "skill-imp2", "import", 5,
        "候选更新摘要", json.dumps(["change-atom"]), "ready", "候选补丁正文", time.time(),
    )
    with _admin_client() as client:
        resp = _post(
            client,
            f"{SCANS}/scan-atom/apply",
            json={
                "updates": [
                    {"skill_id": "skill-imp1", "expected_revision": 1},
                    {"skill_id": "skill-imp2", "expected_revision": 1},
                ]
            },
        )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "LIFECYCLE_REVISION_CONFLICT"
    # 合法条目不得被写入：无 lifecycle 行、候选未 applied、无审计、幂等键未登记
    assert repo.get_skill_lifecycle("skill-imp1", "import") is None
    assert repo.get_skill_update_candidate("cand-atom")["status"] == "ready"
    assert repo.get_skill_import("skill-imp1")["content"] == "原始正文"
    assert repo.list_skill_update_audits("scan-atom") == []
    assert repo.get_compliance_scan("scan-atom")["applied_keys_json"] == "[]"


# ---------------------------------------------------------------------------
# 红线与投影（C-WATCH-DOMAIN@1 扫描执行语义）
# ---------------------------------------------------------------------------

def test_fetch_failure_red_line(env):
    """红线：抓取失败 → succeeded（非 failed）且 warnings 非空、不写快照、不产生 change。"""
    repo = get_repository()
    mgr = cw.get_scan_manager()

    def failing_fetch(url):
        raise RuntimeError("site down")

    mgr.set_injectables(fetcher=failing_fetch, extractor=_deny_extract)
    with _admin_client() as client:
        scan_id = _post(client, SCANS, json={}).json()["scan"]["id"]
        final = _wait_terminal(repo, scan_id)
    assert final["status"] == "succeeded"
    assert final["warnings"], "抓取失败必须留下 warnings（不得表现为确认无变化）"
    assert final["warnings"] == [
        f"{src['id']}: fetch failed (official source unavailable)" for src in COMPLIANCE_SOURCES
    ]
    assert final["changes"] == [] and final["skills"] == []
    assert repo.list_compliance_changes(scan_id) == []
    for src in COMPLIANCE_SOURCES:
        assert repo.get_skill_source_snapshot(src["url"]) is None


def test_first_scan_baseline_empty_arrays(env):
    """首扫（无快照行）建基线：succeeded、changes/skills/warnings 全空、快照落库。"""
    repo = get_repository()
    mgr = cw.get_scan_manager()
    mgr.set_injectables(fetcher=lambda url: ("官方页面正文", "text/html"), extractor=_deny_extract)
    with _admin_client() as client:
        scan_id = _post(client, SCANS, json={}).json()["scan"]["id"]
        final = _wait_terminal(repo, scan_id)
    assert final["status"] == "succeeded"
    assert final["warnings"] == [] and final["changes"] == [] and final["skills"] == []
    for src in COMPLIANCE_SOURCES:
        snapshot = repo.get_skill_source_snapshot(src["url"])
        assert snapshot is not None
        assert snapshot["content_hash"] == _sha256("官方页面正文")


def test_llm_unavailable_keeps_old_snapshot(env):
    """哈希变化但 LLM 不可用 → warning、不产生 change、保留旧快照（下次扫描可重试）。"""
    repo = get_repository()
    mgr = cw.get_scan_manager()
    for src in COMPLIANCE_SOURCES:
        repo.upsert_skill_source_snapshot(src["url"], _sha256("旧正文"), "bh-old", time.time() - 100)
    mgr.set_injectables(fetcher=lambda url: ("焕然一新的正文", "text/html"), extractor=_deny_extract)
    with _admin_client() as client:
        scan_id = _post(client, SCANS, json={}).json()["scan"]["id"]
        final = _wait_terminal(repo, scan_id)
    assert final["status"] == "succeeded"
    assert final["warnings"] == [f"{src['id']}: llm unavailable, requires review" for src in COMPLIANCE_SOURCES]
    assert final["changes"] == [] and final["skills"] == []
    for src in COMPLIANCE_SOURCES:
        assert repo.get_skill_source_snapshot(src["url"])["content_hash"] == _sha256("旧正文")


def test_stale_projection_not_persisted(env):
    """候选基准修订号落后于当前 lifecycle → 投影 stale，但 DB 不写 stale。"""
    repo = get_repository()
    _seed_scan_with_candidate(repo, "scan-stale1", "commercial", "project", revision=1)
    with _admin_client() as client:
        before = client.get(f"{SCANS}/scan-stale1").json()["scan"]
        assert before["skills"][0]["status"] == "ready"
        repo.upsert_skill_lifecycle("commercial", "project", "", True, 2, time.time())
        after = client.get(f"{SCANS}/scan-stale1").json()["scan"]
    assert after["skills"][0]["status"] == "stale"
    assert after["skills"][0]["revision"] == 1  # 投影保留候选生成时的基准修订号
    assert repo.get_skill_update_candidate("cand-stale1")["status"] == "ready"


def test_sources_all_https_with_url(env):
    """来源可回查红线前提：4 个官方源全部 https:// 且 url 非空、结构完整。"""
    assert len(COMPLIANCE_SOURCES) == 4
    for src in COMPLIANCE_SOURCES:
        assert set(src) == {"id", "kind", "title", "url", "market", "skill_keywords"}
        assert src["url"].startswith("https://") and len(src["url"]) > len("https://")
        assert src["kind"] in ("certification", "requirement")
        assert isinstance(src["title"], str) and src["title"]
        assert isinstance(src["market"], str) and src["market"]
        assert isinstance(src["skill_keywords"], list) and src["skill_keywords"]

# ---------------------------------------------------------------------------
# 域层补充：默认实现、匹配规则、扫描分支与投影容错
# ---------------------------------------------------------------------------

def test_domain_parse_llm_json_variants():
    """_parse_llm_json：截取首个 JSON 对象；空/无括号/坏 JSON 输入收敛为 None。"""
    assert cw._parse_llm_json('前缀 {"title": "T"} 后缀') == {"title": "T"}
    assert cw._parse_llm_json("") is None
    assert cw._parse_llm_json("no braces here") is None
    assert cw._parse_llm_json("{broken") is None
    assert cw._parse_llm_json('{"a": 1}') == {"a": 1}


def test_domain_default_extract_success_and_market_fallback(monkeypatch):
    """default_extract：模型输出合法 JSON → 结构化 dict；market 缺省回退 source.market；非法日期置 None。"""
    monkeypatch.setattr(
        "app.agents.client.call_llm_messages",
        lambda messages, **kw: '{"title": "公告", "summary": "摘要", "market": "", "effective_date": "2026-01-02"}',
    )
    out = cw.default_extract("正文", {"title": "官方页", "market": "EU"})
    assert out == {"title": "公告", "summary": "摘要", "market": "EU", "effective_date": "2026-01-02"}
    monkeypatch.setattr(
        "app.agents.client.call_llm_messages",
        lambda messages, **kw: '{"title": "公告", "summary": "摘要", "market": "US", "effective_date": "not-a-date"}',
    )
    out2 = cw.default_extract("正文", {"market": "EU"})
    assert out2["market"] == "US" and out2["effective_date"] is None


def test_domain_default_extract_degrades_to_none(monkeypatch):
    """模型未输出 JSON / 调用抛错 / 缺 title 或 summary → None（LLM 不可用降级）。"""
    monkeypatch.setattr("app.agents.client.call_llm_messages", lambda messages, **kw: "不是 JSON")
    assert cw.default_extract("正文", {"market": "US"}) is None

    def boom(messages, **kw):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr("app.agents.client.call_llm_messages", boom)
    assert cw.default_extract("正文", {}) is None
    monkeypatch.setattr(
        "app.agents.client.call_llm_messages",
        lambda messages, **kw: '{"title": "", "summary": "S"}',
    )
    assert cw.default_extract("正文", {}) is None


def test_domain_default_fetch_rejects_non_https():
    """default_fetch 复用 security_net：非 HTTPS URL 在本地即拒绝（不联网）。"""
    with pytest.raises(Exception):
        cw.default_fetch("http://insecure.example.com/page")


def test_domain_match_skills_rules():
    """候选匹配：id/name 含关键字大小写不敏感、空关键字返回空、未命中不入选。"""
    manifest = [
        {"id": "translate-materials", "name": "translate-materials"},
        {"id": "commercial", "name": "commercial"},
    ]
    imports = [{"id": "skill-t", "name": "GPSR Helper"}]
    hits = cw._match_skills(["Translate", "gpsr"], manifest, imports)
    assert ("project", "translate-materials", "translate-materials") in hits
    assert ("import", "skill-t", "GPSR Helper") in hits
    assert ("project", "commercial", "commercial") not in hits
    assert cw._match_skills([], manifest, imports) == []


def test_get_scan_manager_is_singleton():
    """get_scan_manager 单例：重复获取返回同一实例。"""
    assert cw.get_scan_manager() is cw.get_scan_manager()


def test_extract_success_creates_change_and_candidates(env):
    """核心提取路径：哈希变化 + 提取成功 → change 生成、关键字命中生成 ready 候选、快照更新。"""
    repo = get_repository()
    for src in COMPLIANCE_SOURCES:
        repo.upsert_skill_source_snapshot(src["url"], _sha256("旧正文"), "bh-old", time.time() - 100)
    _seed_import(repo, "skill-translate", "user-9", "translate-companion")

    def extract(text, source):
        return {"title": "监管公告更新", "summary": "认证与合规要求调整", "market": "EU", "effective_date": "2026-06-01"}

    mgr = cw.get_scan_manager()
    mgr.set_injectables(fetcher=lambda url: ("焕然一新的正文", "text/html"), extractor=extract)
    with _admin_client() as client:
        scan_id = _post(client, SCANS, json={}).json()["scan"]["id"]
        final = _wait_terminal(repo, scan_id)
        body = client.get(f"{SCANS}/{scan_id}").json()["scan"]
    assert final["status"] == "succeeded" and final["warnings"] == []
    # 4 个源全部提取成功 → 4 条已核验 change（官方 HTTPS 来源可回查）
    changes = repo.list_compliance_changes(scan_id)
    assert len(changes) == 4
    for row in changes:
        assert row["kind"] in ("certification", "requirement")
        assert row["title"] == "监管公告更新" and row["effective_date"] == "2026-06-01"
        assert row["market"] == "EU"
        sources = json.loads(row["sources_json"])
        assert sources and sources[0]["url"].startswith("https://")
    # 关键字命中：translate 关键字命中 manifest 的 translate-materials(project) 与导入副本(import)；
    # 源 1（gpsr-eur-lex）与源 3（cnca-ccc）均含 translate → 每个 (源, Skill) 命对各生成一条候选
    candidates = repo.list_skill_update_candidates(scan_id)
    counts: dict[tuple[str, str], int] = {}
    for row in candidates:
        counts[(row["scope"], row["skill_id"])] = counts.get((row["scope"], row["skill_id"]), 0) + 1
    assert counts == {
        ("project", "translate-materials"): 2,
        ("import", "skill-translate"): 2,
    }
    assert all(row["status"] == "ready" and row["revision"] == 1 for row in candidates)
    # 快照更新为新正文哈希；Check 投影携带 ready 候选
    assert repo.get_skill_source_snapshot(COMPLIANCE_SOURCES[0]["url"])["content_hash"] == _sha256("焕然一新的正文")
    assert {s["status"] for s in body["skills"]} == {"ready"}
    assert {s["skill_id"] for s in body["skills"]} == {"translate-materials", "skill-translate"}


def test_scan_unchanged_when_hash_same(env):
    """内容哈希与快照一致 → 无变化（无 warning、无 change、快照不覆盖）。"""
    repo = get_repository()
    old_ts = time.time() - 500
    for src in COMPLIANCE_SOURCES:
        repo.upsert_skill_source_snapshot(src["url"], _sha256("稳定正文"), "bh-stable", old_ts)
    mgr = cw.get_scan_manager()
    mgr.set_injectables(fetcher=lambda url: ("稳定正文", "text/html"), extractor=_deny_extract)
    with _admin_client() as client:
        scan_id = _post(client, SCANS, json={}).json()["scan"]["id"]
        final = _wait_terminal(repo, scan_id)
    assert final["status"] == "succeeded"
    assert final["warnings"] == [] and final["changes"] == [] and final["skills"] == []
    for src in COMPLIANCE_SOURCES:
        assert repo.get_skill_source_snapshot(src["url"])["fetched_at"] == old_ts


def test_fetch_blank_body_treated_as_failure(env):
    """抓取返回空白正文视同失败：warnings 非空、不写快照（与失败红线一致）。"""
    repo = get_repository()
    mgr = cw.get_scan_manager()
    mgr.set_injectables(fetcher=lambda url: ("   \n\t ", "text/html"), extractor=_deny_extract)
    with _admin_client() as client:
        scan_id = _post(client, SCANS, json={}).json()["scan"]["id"]
        final = _wait_terminal(repo, scan_id)
    assert final["warnings"] == [
        f"{src['id']}: fetch failed (official source unavailable)" for src in COMPLIANCE_SOURCES
    ]
    for src in COMPLIANCE_SOURCES:
        assert repo.get_skill_source_snapshot(src["url"]) is None


def test_execute_repo_failure_marks_failed(env, monkeypatch):
    """repo 写入异常 → scan failed + "<scan_id>: repository error"（failed 终态唯一来源）。"""
    repo = get_repository()
    mgr = cw.get_scan_manager()
    mgr.set_injectables(fetcher=_deny_fetch, extractor=_deny_extract)
    repo.create_compliance_scan("scan-fail", "queued", time.time())
    real_update = repo.update_compliance_scan
    calls = {"n": 0}

    def flaky(scan_id, **fields):
        calls["n"] += 1
        if calls["n"] == 2:  # 第二次写入（succeeded 终态）失败 → except 兜底
            raise RuntimeError("db down")
        return real_update(scan_id, **fields)

    monkeypatch.setattr(repo, "update_compliance_scan", flaky)
    mgr._execute(repo, "scan-fail", _deny_fetch, _deny_extract)
    row = repo.get_compliance_scan("scan-fail")
    assert row["status"] == "failed"
    assert "scan-fail: repository error" in row["warnings_json"]
    assert calls["n"] == 3  # running → 终态（失败）→ failed 兜底


def test_build_check_payload_tolerates_corrupt_json(env):
    """历史行 JSON 字段损坏 / 导入行缺失时投影容错：空列表兜底、name 兜底 skill_id。"""
    repo = get_repository()
    now = time.time()
    repo.create_compliance_scan("scan-bad", "succeeded", now)
    repo.update_compliance_scan("scan-bad", checked_at=now, warnings_json="{bad")
    repo.create_compliance_change("change-bad", "scan-bad", "certification", "t", "s", "US", None, "{bad", now)
    repo.create_skill_update_candidate("cand-bad", "scan-bad", "ghost-skill", "import", 1, "s", "{bad", "ready", "p", now)
    with _admin_client() as client:
        scan = client.get(f"{SCANS}/scan-bad").json()["scan"]
    assert scan["warnings"] == []
    assert scan["changes"][0]["sources"] == []
    assert scan["skills"][0]["change_ids"] == []
    assert scan["skills"][0]["name"] == "ghost-skill"
    assert scan["skills"][0]["status"] == "ready"  # 无 lifecycle 行按修订 1，与候选一致不投影 stale


def test_apply_tolerates_corrupt_applied_keys(env):
    """scan.applied_keys_json 损坏时幂等键读取容错为空 → apply 正常执行。"""
    repo = get_repository()
    _seed_import(repo, "skill-imp1", "user-1")
    _seed_scan_with_candidate(repo, "scan-badkey", "skill-imp1", "import")
    repo.update_compliance_scan("scan-badkey", applied_keys_json="{bad")
    with _admin_client() as client:
        resp = _post(
            client,
            f"{SCANS}/scan-badkey/apply",
            json={"updates": [{"skill_id": "skill-imp1", "expected_revision": 1}]},
        )
    assert resp.status_code == 200, resp.text
    assert repo.get_skill_lifecycle("skill-imp1", "import")["revision"] == 2

# ---------------------------------------------------------------------------
# 回归（T2 修复批复）：default_fetch 返回形状与正文哈希基线
# ---------------------------------------------------------------------------

FCC_URL = "https://www.fcc.gov/equipment-authorization"


def test_domain_default_fetch_returns_body_as_text_position(monkeypatch):
    """default_fetch 形状：safe_fetch_page 返回 (最终URL, HTML正文) 二元组，default_fetch
    必须把正文放 text 位、content_type 放第二位——不得把恒定 URL 当正文参与哈希基线。"""
    final_url = FCC_URL + "?redirected=1"

    def fake_fetch_page(url, **kwargs):
        return (final_url, "<html>FCC body</html>")

    monkeypatch.setattr("app.security_net.safe_fetch_page", fake_fetch_page)
    text, content_type = cw.default_fetch(FCC_URL)
    assert text == "<html>FCC body</html>"  # text 位是正文而非最终 URL
    assert text != final_url
    assert isinstance(content_type, str) and content_type  # content_type 位非空


def test_second_scan_different_body_produces_change_via_default_fetch(monkeypatch, env):
    """端到端回归（经真实 default_fetch 链路，不注入 fetcher）：同一 URL 两次扫描正文
    不同 → 第二次产生 change、快照哈希为正文哈希。若 default_fetch 把最终 URL 当正文
    透传（原缺陷），两次 text 位均为同一 URL → 哈希恒等 → 不产生 change，本测试失败。"""
    repo = get_repository()
    responses = {
        FCC_URL: iter([
            (FCC_URL + "?final", "<html>第一版正文</html>"),
            (FCC_URL + "?final", "<html>第二版正文</html>"),
        ]),
    }

    def fake_fetch_page(url, **kwargs):
        # 仅 FCC 源可控；其余官方源模拟失败（不影响本回归链路的断言焦点）
        return next(responses[url])

    monkeypatch.setattr("app.security_net.safe_fetch_page", fake_fetch_page)

    def extract(text, source):
        return {"title": "变化公告", "summary": "第二次扫描检测到变化", "market": "US", "effective_date": None}

    # fetcher=None → 恢复真实 default_fetch（经 monkeypatch 后离线可控）
    mgr = cw.get_scan_manager()
    mgr.set_injectables(extractor=extract)
    with _admin_client() as client:
        first_id = _post(client, SCANS, json={}).json()["scan"]["id"]
        first = _wait_terminal(repo, first_id)
        assert first["changes"] == []  # 首扫建基线，无 change
        snapshot = repo.get_skill_source_snapshot(FCC_URL)
        assert snapshot is not None
        # 基线必须是正文哈希而非 URL 哈希
        assert snapshot["content_hash"] == _sha256("<html>第一版正文</html>")
        second_id = _post(client, SCANS, json={}).json()["scan"]["id"]
        second = _wait_terminal(repo, second_id)
    assert second["status"] == "succeeded"
    changes = repo.list_compliance_changes(second_id)
    assert len(changes) == 1
    assert changes[0]["title"] == "变化公告"
    assert changes[0]["summary"] == "第二次扫描检测到变化"
    assert json.loads(changes[0]["sources_json"])[0]["url"] == FCC_URL