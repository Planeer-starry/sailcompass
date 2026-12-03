"""M10 验收：规则库 GET/POST/PATCH 三端点（C-RULE-API@1）。

覆盖：GET 全量含停用 + can_edit；POST 201 与不适用范围为 null；POST 400 字段路径；
POST 409 重复；只读下 GET can_edit=false 且 POST/PATCH 403 且不落库；
PATCH 200（revision 递增、停用生效）、409 版本冲突（错版本与缺 expected_revision）、
409 重复（排除自身）、404 不存在、400 字段路径。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.domain import rules as rules_domain
from app.main import app
from app.storage.repository import get_repository

RULES_PATH = "/api/v1/compliance/rules"

ORIGIN = "http://testserver"


@pytest.fixture
def env(monkeypatch) -> None:
    """启用账号系统（M25：规则写路由需要管理员会话）。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    monkeypatch.delenv("COMPLIANCE_RULES_READONLY", raising=False)
    return monkeypatch


@pytest.fixture
def admin_client(env) -> TestClient:
    """登录管理员并保持 X-Force-Mode 头；admin 写请求须经可信同源 Origin（OriginGuard）。"""
    client = TestClient(app, base_url=ORIGIN, headers={"X-Force-Mode": "demo", "Origin": ORIGIN})
    resp = client.post(
        "/api/v1/auth/session",
        json={"username": "admin", "password": "secret"},
        headers={"Origin": ORIGIN},
    )
    assert resp.status_code == 200, resp.text
    return client


@pytest.fixture
def client(admin_client) -> TestClient:
    """M25 模块级覆盖：本文件的规则路由测试默认以管理员身份执行。"""
    return admin_client


@pytest.fixture
def visitor_client(env) -> TestClient:
    """访客客户端（can_edit=False 场景专用）。"""
    return TestClient(app, base_url=ORIGIN, headers={"X-Force-Mode": "demo"})

RULE_FIELDS = {
    "id",
    "kind",
    "value",
    "platform",
    "market",
    "category",
    "enabled",
    "revision",
    "source",
    "source_url",
    "verified",
    "verified_at",
    "note",
    "created_at",
    "updated_at",
}


def _banned_payload(**overrides) -> dict:
    payload = {"kind": "banned_word", "value": "cure", "platform": "Amazon", "enabled": True}
    payload.update(overrides)
    return payload


def _error(response) -> dict:
    body = response.json()
    assert set(body) == {"error"}
    return body["error"]


def _set_read_only(monkeypatch, read_only: bool = True) -> None:
    """路由模块持有 get_settings 引用，patch 该引用而非全局缓存。"""
    monkeypatch.setattr(
        "app.api.v1.compliance_rules_v1.get_settings",
        lambda: SimpleNamespace(compliance_rules_read_only=read_only),
    )


def test_get_rules_returns_all_including_disabled_with_can_edit(client) -> None:
    rules_domain.create_rule(_banned_payload(value="cure"))
    rules_domain.create_rule(_banned_payload(value="hot deal", enabled=False))

    response = client.get(RULES_PATH)

    assert response.status_code == 200
    data = response.json()
    assert data["can_edit"] is True
    # 含停用记录，且按 (kind, platform, market, category, value) 升序
    assert [rule["value"] for rule in data["rules"]] == ["cure", "hot deal"]
    assert data["rules"][1]["enabled"] is False
    assert set(data["rules"][0]) == RULE_FIELDS


def test_get_rules_in_read_only_mode_reports_can_edit_false(visitor_client, monkeypatch) -> None:
    _set_read_only(monkeypatch)

    response = visitor_client.get(RULES_PATH)

    assert response.status_code == 200
    assert response.json()["can_edit"] is False
    assert response.json()["rules"] == []


def test_post_rule_returns_201_with_null_for_inapplicable_scope(client) -> None:
    response = client.post(
        RULES_PATH,
        json={
            "kind": "certification",
            "value": "CE",
            "market": "德国",
            "category": "3C电子",
        },
    )

    assert response.status_code == 201
    rule = response.json()["rule"]
    assert set(rule) == RULE_FIELDS
    assert rule["kind"] == "certification"
    assert rule["value"] == "CE"
    assert rule["market"] == "德国"
    assert rule["category"] == "3C电子"
    # 不适用的范围字段必须显式为 null（不是省略）
    assert rule["platform"] is None
    assert rule["revision"] == 1
    assert rule["enabled"] is True
    assert rule["verified"] is False and rule["source_url"] == ""
    assert get_repository().get_rules_version() == 1


def test_post_banned_word_normalizes_scope_to_null(client) -> None:
    response = client.post(RULES_PATH, json=_banned_payload())

    assert response.status_code == 201
    rule = response.json()["rule"]
    assert rule["platform"] == "Amazon"
    assert rule["market"] is None and rule["category"] is None


def test_post_rule_validation_error_exposes_field_paths(client) -> None:
    response = client.post(RULES_PATH, json={"kind": "unknown_kind", "value": "   "})

    assert response.status_code == 400
    error = _error(response)
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == "规则字段不合法"
    assert error["details"]["kind"] == "kind 必须是 banned_word/risky_word/certification/category_risk"
    assert error["details"]["value"] == "value 去空白后需为 1-120 字符"
    assert rules_domain.list_rules() == []


def test_post_rule_missing_required_scope_reports_platform(client) -> None:
    response = client.post(RULES_PATH, json={"kind": "risky_word", "value": "best"})

    assert response.status_code == 400
    assert _error(response)["details"] == {"platform": "该 kind 需要 platform 字段"}
    assert rules_domain.list_rules() == []


def test_post_duplicate_rule_returns_409(client) -> None:
    assert client.post(RULES_PATH, json=_banned_payload()).status_code == 201

    response = client.post(RULES_PATH, json=_banned_payload(value=" cure "))

    assert response.status_code == 409
    error = _error(response)
    assert error["code"] == "RULE_DUPLICATE"
    assert error["message"] == "已存在同类型、同范围的规则"
    assert error["details"] == {}
    assert len(rules_domain.list_rules()) == 1


def test_post_rule_forbidden_in_read_only_mode_without_side_effect(client, monkeypatch) -> None:
    _set_read_only(monkeypatch)

    response = client.post(RULES_PATH, json=_banned_payload())

    assert response.status_code == 403
    error = _error(response)
    assert error["code"] == "FORBIDDEN"
    assert error["message"] == "当前为只读模式，无法修改合规规则"
    assert rules_domain.list_rules() == []
    assert get_repository().get_rules_version() == 0


def test_patch_rule_bumps_revision_and_disables(client) -> None:
    created = client.post(RULES_PATH, json=_banned_payload()).json()["rule"]

    response = client.patch(
        f"{RULES_PATH}/{created['id']}",
        json=_banned_payload(enabled=False, expected_revision=1),
    )

    assert response.status_code == 200
    rule = response.json()["rule"]
    assert rule["id"] == created["id"]
    assert rule["revision"] == 2
    assert rule["enabled"] is False
    assert rule["updated_at"] >= rule["created_at"]


def test_patch_rule_revision_conflict_returns_409(client) -> None:
    created = client.post(RULES_PATH, json=_banned_payload()).json()["rule"]

    response = client.patch(
        f"{RULES_PATH}/{created['id']}",
        json=_banned_payload(value="treat", expected_revision=99),
    )

    assert response.status_code == 409
    error = _error(response)
    assert error["code"] == "RULE_REVISION_CONFLICT"
    assert error["message"] == "规则已被其他人修改，请刷新后重试"
    stored = get_repository().get_compliance_rule(created["id"])
    assert stored["value"] == "cure" and stored["revision"] == 1


def test_patch_rule_without_expected_revision_returns_409(client) -> None:
    created = client.post(RULES_PATH, json=_banned_payload()).json()["rule"]

    response = client.patch(f"{RULES_PATH}/{created['id']}", json=_banned_payload(value="treat"))

    assert response.status_code == 409
    assert _error(response)["code"] == "RULE_REVISION_CONFLICT"


def test_patch_rule_duplicate_returns_409_and_keeps_original(client) -> None:
    cure = client.post(RULES_PATH, json=_banned_payload(value="cure")).json()["rule"]
    client.post(RULES_PATH, json=_banned_payload(value="treat"))

    response = client.patch(
        f"{RULES_PATH}/{cure['id']}",
        json=_banned_payload(value="treat", expected_revision=1),
    )

    assert response.status_code == 409
    assert _error(response)["code"] == "RULE_DUPLICATE"
    stored = get_repository().get_compliance_rule(cure["id"])
    assert stored["value"] == "cure" and stored["revision"] == 1


def test_patch_unknown_rule_returns_404(client) -> None:
    response = client.patch(f"{RULES_PATH}/rule-does-not-exist", json=_banned_payload(expected_revision=1))

    assert response.status_code == 404
    error = _error(response)
    assert error["code"] == "NOT_FOUND"
    assert error["message"] == "规则不存在"


def test_patch_rule_validation_error_exposes_field_paths(client) -> None:
    created = client.post(RULES_PATH, json=_banned_payload()).json()["rule"]

    response = client.patch(
        f"{RULES_PATH}/{created['id']}",
        json=_banned_payload(value="x" * 121, expected_revision=1),
    )

    assert response.status_code == 400
    error = _error(response)
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] == {"value": "value 去空白后需为 1-120 字符"}
    assert get_repository().get_compliance_rule(created["id"])["revision"] == 1


def test_patch_rule_forbidden_in_read_only_mode(client, monkeypatch) -> None:
    created = client.post(RULES_PATH, json=_banned_payload()).json()["rule"]
    _set_read_only(monkeypatch)

    response = client.patch(
        f"{RULES_PATH}/{created['id']}",
        json=_banned_payload(enabled=False, expected_revision=1),
    )

    assert response.status_code == 403
    assert _error(response)["code"] == "FORBIDDEN"
    stored = get_repository().get_compliance_rule(created["id"])
    assert stored["enabled"] is True and stored["revision"] == 1

# ---------------------------------------------------------------------------
# M25 权限收紧回归：访客 / 普通用户写规则库一律 403 且不落库
# （文档 admin-console-handoff 第 4 节：can_edit 仅在管理员有效会话与部署允许写入时为真）
# ---------------------------------------------------------------------------

def test_visitor_post_rule_returns_403_and_does_not_persist(visitor_client) -> None:
    before = len(visitor_client.get(RULES_PATH, headers={"Origin": ORIGIN}).json()["rules"])
    response = visitor_client.post(
        RULES_PATH, json=_banned_payload(value="visitor-should-not-write"),
        headers={"Origin": ORIGIN},
    )
    assert response.status_code == 403
    assert _error(response)["code"] == "FORBIDDEN"
    after = len(visitor_client.get(RULES_PATH, headers={"Origin": ORIGIN}).json()["rules"])
    assert after == before


def test_normal_user_post_rule_returns_403(env) -> None:
    auth.create_user("rules_viewer", "pw123", role="user")
    client = TestClient(app, base_url=ORIGIN, headers={"X-Force-Mode": "demo", "Origin": ORIGIN})
    login = client.post(
        "/api/v1/auth/session",
        json={"username": "rules_viewer", "password": "pw123"},
        headers={"Origin": ORIGIN},
    )
    assert login.status_code == 200, login.text
    before = len(client.get(RULES_PATH, headers={"Origin": ORIGIN}).json()["rules"])
    response = client.patch(
        f"{RULES_PATH}/rule-does-not-matter",
        json={"enabled": False, "expected_revision": 1},
        headers={"Origin": ORIGIN},
    )
    assert response.status_code == 403
    assert _error(response)["code"] == "FORBIDDEN"
    after = len(client.get(RULES_PATH, headers={"Origin": ORIGIN}).json()["rules"])
    assert after == before

