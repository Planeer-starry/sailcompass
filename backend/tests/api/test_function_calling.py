"""Phase 4c：Function Calling 工具循环（假模型客户端）+ 端点权限/演示兼容模式。"""
from types import SimpleNamespace

import pytest

from app import auth
from app.agents import llm_config
from app.domain import function_calling
from app.storage.repository import get_repository


def _resp(*calls, content=None):
    tc = [SimpleNamespace(id=cid, function=SimpleNamespace(name=name, arguments=args)) for cid, name, args in calls]
    msg = SimpleNamespace(content=content, tool_calls=tc or None)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        outer = self

        class Completions:
            def create(self, **kw):
                outer.requests.append(kw)
                return outer.responses.pop(0) if outer.responses else _resp(content="done")

        self.chat = SimpleNamespace(completions=Completions())


CTX = {"task": {"info": {"product": "保温杯", "market": "美国"},
                "result": {"agent_audits": [{"audit_id": "a1", "overall_status": "NEEDS_REVIEW",
                                              "findings": [{"finding_id": "f1", "severity": "HIGH",
                                                            "status": "NEEDS_REVIEW", "problem": "x"}]}]},
                "compliance_review": {"state": "current"}}}
CFG = {"text_model": "test-model", "api_key": "k", "base_url": "http://example.invalid"}


def test_native_tool_loop_executes_and_returns_result_to_model(monkeypatch):
    monkeypatch.setattr(llm_config, "text_ready", lambda cfg: True)
    client = FakeClient([
        _resp(("call_1", "inventory_coverage", '{"on_hand": 100, "daily_sales": 20}')),
        _resp(content="可售约 5 天"),
    ])
    out = function_calling.run_tool_loop(CFG, [{"role": "user", "content": "算库存可售天数"}], CTX, client=client)
    assert out["mode"] == "native_tool_calling" and out["rounds"] == 2
    assert out["final_text"] == "可售约 5 天"
    call = out["tool_calls"][0]
    assert call["tool_name"] == "inventory_coverage" and call["status"] == "completed"
    assert call["result"]["coverage_days"] == 5.0
    assert "tools" in client.requests[0] and client.requests[0]["tool_choice"] == "auto"
    second = client.requests[1]["messages"]
    assert second[-1]["role"] == "tool" and second[-1]["tool_call_id"] == "call_1"
    assert "5.0" in second[-1]["content"]


def test_unknown_tool_and_bad_arguments_are_rejected(monkeypatch):
    monkeypatch.setattr(llm_config, "text_ready", lambda cfg: True)
    client = FakeClient([
        _resp(("c1", "drop_table", "{}"), ("c2", "inventory_coverage", '{"on_hand": 1}'),
              ("c3", "inventory_coverage", '{"on_hand": -1, "daily_sales": 2}')),
        _resp(content="已拒绝"),
    ])
    out = function_calling.run_tool_loop(CFG, [{"role": "user", "content": "x"}], CTX, client=client)
    codes = [(c["status"], c.get("error_code")) for c in out["tool_calls"]]
    assert ("rejected", "TOOL_NOT_ALLOWED") in codes
    assert ("rejected", "MISSING_ARGUMENT") in codes
    assert ("rejected", "INVALID_ARGUMENT") in codes
    assert all(c["result"] is None for c in out["tool_calls"])


def test_zero_daily_sales_is_insufficient_data_not_fabricated():
    res = function_calling.execute_tool("inventory_coverage", {"on_hand": 10, "daily_sales": 0}, CTX)
    assert res["coverage_days"] is None and res["status"] == "insufficient_data"
    assert function_calling.execute_tool("read_product_context", {}, CTX)["product"] == "保温杯"
    risk = function_calling.execute_tool("compliance_risk_query", {}, CTX)
    assert risk["audit_status"] == "NEEDS_REVIEW" and risk["findings_count"] == 1


def test_round_and_call_limits(monkeypatch):
    monkeypatch.setattr(llm_config, "text_ready", lambda cfg: True)
    looping = FakeClient([_resp(("c1", "read_product_context", "{}"))] * 10)
    out = function_calling.run_tool_loop(CFG, [{"role": "user", "content": "x"}], CTX, client=looping, max_rounds=2)
    assert out["error"]["code"] == "MAX_ROUNDS_EXCEEDED" and out["rounds"] == 2
    many = FakeClient([_resp(*[(f"c{i}", "read_product_context", "{}") for i in range(9)]),
                       _resp(content="x")])
    out2 = function_calling.run_tool_loop(CFG, [{"role": "user", "content": "x"}], CTX, client=many)
    assert out2["error"]["code"] == "TOOL_CALL_LIMIT"


def test_no_model_config_returns_structured_fallback(monkeypatch):
    monkeypatch.setattr(llm_config, "text_ready", lambda cfg: False)
    out = function_calling.run_tool_loop({}, [{"role": "user", "content": "x"}], CTX)
    assert out["mode"] == "structured_fallback" and out["available"] is False and out["tool_calls"] == []


def test_endpoint_requires_login_owner_and_returns_mode(client, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    client.headers["Origin"] = "http://testserver"
    owner = auth.create_user("fc-owner", "fc-pass", role="user")["id"]
    other = auth.create_user("fc-other", "fc-pass", role="user")["id"]
    assert client.post("/api/v1/auth/session",
                       json={"username": "fc-owner", "password": "fc-pass"}).status_code == 200
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info={"product": "保温杯", "market": "美国"})
    body = {"project_id": task, "message": "计算库存可售天数"}
    # conftest 的 client 带 X-Force-Mode: demo → 明确兼容模式，不伪造模型输出
    demo = client.post("/api/v1/agent/function-calling", json=body)
    assert demo.status_code == 200 and demo.json()["mode"] == "structured_fallback"
    assert demo.json()["available"] is False
    # 假模型闭环
    from app.api.v1 import function_calling_v1 as api
    monkeypatch.setattr(api, "force_demo", lambda request: False)
    monkeypatch.setattr(api.llm_config, "resolve_llm_config", lambda request: CFG)
    monkeypatch.setattr(llm_config, "text_ready", lambda cfg: True)
    fake = FakeClient([_resp(("call_1", "inventory_coverage", '{"on_hand": 60, "daily_sales": 12}')),
                       _resp(content="可售 5 天")])
    monkeypatch.setattr(function_calling, "_resolve_client", lambda cfg: fake)
    ok = client.post("/api/v1/agent/function-calling", json=body)
    assert ok.status_code == 200 and ok.json()["mode"] == "native_tool_calling"
    assert ok.json()["tool_calls"][0]["result"]["coverage_days"] == 5.0
    client.post("/api/v1/auth/session", json={"username": "fc-other", "password": "fc-pass"})
    assert client.post("/api/v1/agent/function-calling", json=body).status_code == 404
    client.cookies.clear()
    assert client.post("/api/v1/agent/function-calling", json=body).status_code == 401
    assert client.post("/api/v1/agent/function-calling", json={"project_id": other, "message": "x"}).status_code == 401
