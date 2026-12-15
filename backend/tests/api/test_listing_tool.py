"""Phase 5a-2：listing_generate 工具（复用 Agent 3 localize_listing）专项测试。"""
from app import auth
from app.agents import pipeline_agents
from app.domain import planner, tool_registry
from app.storage.repository import get_repository

NEW_TEXT = "New Listing for US market: 316 stainless steel insulated cup"


def _setup(client, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    client.headers["Origin"] = "http://testserver"
    owner = auth.create_user("lg-owner", "lg-pass", role="user")["id"]
    other = auth.create_user("lg-other", "lg-pass", role="user")["id"]
    assert client.post("/api/v1/auth/session",
                       json={"username": "lg-owner", "password": "lg-pass"}).status_code == 200
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info={"product": "316 不锈钢保温杯", "market": "美国", "platform": "Amazon",
                                 "params": "容量 500 mL", "selling_points": "双层隔热"}, status="done")
    repo.append_result(task, product="产品分析", insight="市场洞察正文", listing="旧 Listing 文案")
    repo.add_revision(task, "listing", "旧 Listing 文案", "首次直出")
    repo.set_current_version(task, "listing", 1)
    repo.update_task(task, compliance_review={"state": "current", "checks": {"listing": {"status": "pass"}}})
    ctx = {"owner": owner, "other": other, "repo": repo, "task": repo.get_task(task), "project_id": task,
           "cfg": {"text_model": "fake-model", "api_key": "k", "base_url": "http://x"}, "confirmation_ok": True}
    return task, owner, other, repo, ctx



def test_listing_generate_registered_in_unified_registry():
    assert "listing_generate" in tool_registry.FC_TOOL_NAMES
    spec = tool_registry.get_tool("listing_generate")
    assert spec["exposed_to_fc"] is True and spec["enabled"] is True
    assert spec["side_effect_level"] == "generate" and spec["approval_required"] is True
    names = {t["function"]["name"] for t in tool_registry.openai_tools()}
    assert "listing_generate" in names
    assert "listing_generate" not in set(planner.REGISTRY)  # 不改原 planner 工具表


def test_requires_confirmation_and_valid_args(client, monkeypatch):
    _task, _owner, _other, _repo, ctx = _setup(client, monkeypatch)
    try:
        tool_registry.execute_tool("listing_generate", {}, {**ctx, "confirmation_ok": False})
        raise AssertionError("should require confirmation")
    except tool_registry.ToolCallError as exc:
        assert exc.code == "CONFIRMATION_REQUIRED"
    for bad in ({"requirement": "x" * 301}, {"extra": 1}, {"requirement": 123}):
        try:
            tool_registry.execute_tool("listing_generate", bad, ctx)
            raise AssertionError("should reject params")
        except tool_registry.ToolCallError as exc:
            assert exc.code in ("INVALID_ARGUMENT", "UNKNOWN_ARGUMENT")


def test_listing_generate_creates_version_and_invalidates_review(client, monkeypatch):
    task, _owner, _other, repo, ctx = _setup(client, monkeypatch)
    seen = {}

    def fake_localize(info, insight, cfg=None):
        seen.update(info_product=info.get("product"), insight=insight, cfg=cfg)
        return NEW_TEXT

    monkeypatch.setattr(pipeline_agents, "localize_listing", fake_localize)
    out = tool_registry.execute_tool("listing_generate", {"requirement": "突出保温卖点"}, ctx)
    assert out["status"] == "completed" and out["listing_version"] == 2 and out["previous_version"] == 1
    assert out["result_reference"] == "section:listing@2" and out["review_state"] == "stale"
    assert out["excerpt"].startswith("New Listing")
    assert seen["info_product"] == "316 不锈钢保温杯" and seen["insight"] == "市场洞察正文"
    assert seen["cfg"]["text_model"] == "fake-model"
    # 新版本真实保存，旧版本仍可读
    assert repo.get_section_content_by_version(task, "listing", 2) == NEW_TEXT
    assert repo.get_section_content_by_version(task, "listing", 1) == "旧 Listing 文案"
    assert repo.get_current_version(task, "listing") == 2
    assert repo.get_task(task)["result"]["listing"] == NEW_TEXT
    # 旧审查快照失效（state=stale，checks 保留但不再代表当前版本）
    review = repo.get_task(task)["compliance_review"]
    assert review["state"] == "stale" and review["checks"] == {"listing": {"status": "pass"}}


def test_listing_generate_missing_insight_returns_missing_input(client, monkeypatch):
    task, _owner, _other, repo, ctx = _setup(client, monkeypatch)
    repo.append_result(task, insight="")
    out = tool_registry.execute_tool("listing_generate", {}, {**ctx, "task": repo.get_task(task)})
    assert out["status"] == "missing_input" and out["missing"]



def _fake_fc_client(tool_name, arguments):
    from types import SimpleNamespace

    class FakeClient:
        def __init__(self):
            self.requests = []
            outer = self

            class Completions:
                def create(self, **kw):
                    outer.requests.append(kw)
                    if len(outer.requests) == 1:
                        fn = SimpleNamespace(name=tool_name, arguments=arguments)
                        calls = [SimpleNamespace(id="c1", function=fn)]
                        msg = SimpleNamespace(content="", tool_calls=calls)
                        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])
                    msg = SimpleNamespace(content="ok", tool_calls=None)
                    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

            self.chat = SimpleNamespace(completions=Completions())
    return FakeClient()


def test_confirmation_must_bind_report_plan_with_listing_step(client, monkeypatch):
    from app.agents import llm_config
    from app.api.v1 import function_calling_v1 as api
    from app.domain import function_calling
    task, _owner, _other, _repo, _ctx = _setup(client, monkeypatch)
    # 查询型计划（inspect，无 listing 步骤）的确认凭据不能授权 listing_generate
    preview = client.post("/api/v1/planner", json={"project_id": task, "intent": "查看市场"})
    assert preview.status_code == 200
    inspect_token = preview.json()["confirmation"]
    monkeypatch.setattr(api, "force_demo", lambda request: False)
    monkeypatch.setattr(api.llm_config, "resolve_llm_config", lambda request: {"text_model": "m", "api_key": "k",
                                                                               "base_url": "http://x"})
    monkeypatch.setattr(llm_config, "text_ready", lambda cfg: True)
    monkeypatch.setattr(pipeline_agents, "localize_listing", lambda info, insight, cfg=None: NEW_TEXT)
    fake = _fake_fc_client("listing_generate", "{}")
    monkeypatch.setattr(function_calling, "_resolve_client", lambda cfg: fake)
    resp = client.post("/api/v1/agent/function-calling",
                       json={"project_id": task, "message": "生成 Listing", "confirmation": inspect_token})
    assert resp.status_code == 200
    rec = resp.json()["tool_calls"][0]
    assert rec["status"] == "rejected" and rec["error_code"] == "CONFIRMATION_REQUIRED"
    assert _repo.get_current_version(task, "listing") == 1  # 未生成新版本

    # 报告型计划（含 listing 的 Agent 步骤）的确认凭据 → 允许 listing_generate
    report = client.post("/api/v1/planner", json={"project_id": task, "intent": "生成美国市场 Listing 并审查"})
    assert report.status_code == 200 and report.json()["mode"] == "report"
    token = report.json()["confirmation"]
    fake2 = _fake_fc_client("listing_generate", "{}")
    monkeypatch.setattr(function_calling, "_resolve_client", lambda cfg: fake2)
    resp2 = client.post("/api/v1/agent/function-calling",
                        json={"project_id": task, "message": "生成 Listing", "confirmation": token})
    rec2 = resp2.json()["tool_calls"][0]
    assert rec2["status"] == "completed" and rec2["result"]["listing_version"] == 2
    assert _repo.get_current_version(task, "listing") == 2


def test_listing_generate_charges_quota_once_and_is_idempotent(client, monkeypatch):
    from app.domain import plan_limits
    task, owner, _other, repo, ctx = _setup(client, monkeypatch)

    monkeypatch.setattr(pipeline_agents, "localize_listing", lambda info, insight, cfg=None: NEW_TEXT)
    before = plan_limits.usage(owner, repo=repo)["analyses_this_month"]
    first = tool_registry.execute_tool("listing_generate", {"requirement": "v1"}, {**ctx, "confirmation": "token-a"})
    assert first["status"] == "completed" and not first.get("idempotent_replay")
    after = plan_limits.usage(owner, repo=repo)["analyses_this_month"]
    assert after == before + 1
    v = repo.get_current_version(task, "listing")

    # 同一 digest 重放：不再调模型、不再生成新版本、不再扣额度
    replay = tool_registry.execute_tool("listing_generate", {"requirement": "v1"}, {**ctx, "confirmation": "token-a"})
    assert replay.get("idempotent_replay") is True and replay["listing_version"] == v
    assert repo.get_current_version(task, "listing") == v
    assert plan_limits.usage(owner, repo=repo)["analyses_this_month"] == after

    # 同一确认凭据用于不同参数 → 绑定不一致，拒绝
    try:
        tool_registry.execute_tool("listing_generate", {"requirement": "another"}, {**ctx, "confirmation": "token-a"})
        raise AssertionError("should reject binding mismatch")
    except tool_registry.ToolCallError as exc:
        assert exc.code == "CONFIRMATION_BINDING_MISMATCH"


def test_listing_generate_quota_exceeded_and_release_on_failure(client, monkeypatch):
    from app.domain import call_ledger, plan_limits
    task, owner, _other, repo, ctx = _setup(client, monkeypatch)
    assert repo is not None

    # 失败 → 释放预留，不消耗额度
    before = plan_limits.usage(owner, repo=repo)["analyses_this_month"]

    def boom(info, insight, cfg=None):
        raise RuntimeError("model down")

    monkeypatch.setattr(pipeline_agents, "localize_listing", boom)
    try:
        tool_registry.execute_tool("listing_generate", {}, {**ctx, "confirmation": "token-b"})
        raise AssertionError("should raise")
    except RuntimeError:
        pass
    assert plan_limits.usage(owner, repo=repo)["analyses_this_month"] == before

    # 额度用尽：把当月 AI 分析上限压到已用数量
    monkeypatch.setattr(pipeline_agents, "localize_listing", lambda info, insight, cfg=None: NEW_TEXT)
    monkeypatch.setitem(plan_limits.PLAN_LIMITS["basic"], "analyses_per_month",
                        plan_limits.usage(owner, repo=repo)["analyses_this_month"])
    try:
        tool_registry.execute_tool("listing_generate", {}, {**ctx, "confirmation": "token-c"})
        raise AssertionError("should hit quota")
    except tool_registry.ToolCallError as exc:
        assert exc.code == "PLAN_LIMIT_REACHED"
    # 被拒后没有残留 reserved 记录
    assert call_ledger.live_reserved(repo, owner) == 0


def test_active_regenerate_requires_new_nonce_and_new_confirmation(client, monkeypatch):
    from app.domain import plan_limits
    task, owner, _other, repo, ctx = _setup(client, monkeypatch)
    monkeypatch.setattr(pipeline_agents, "localize_listing", lambda info, insight, cfg=None: NEW_TEXT)
    before = plan_limits.usage(owner, repo=repo)["analyses_this_month"]
    first = tool_registry.execute_tool("listing_generate", {"requirement": "v1"}, {**ctx, "confirmation": "tok-1"})
    assert first["status"] == "completed"
    # 不传 nonce 的同参数 → 幂等重放
    replay = tool_registry.execute_tool("listing_generate", {"requirement": "v1"}, {**ctx, "confirmation": "tok-1"})
    assert replay.get("idempotent_replay") is True
    # 主动重新生成：新 nonce + 新确认凭据 → 新一次执行、新版本、再扣一次
    again = tool_registry.execute_tool("listing_generate", {"requirement": "v1", "regenerate": "nonce-1"},
                                       {**ctx, "confirmation": "tok-2"})
    assert again["status"] == "completed" and not again.get("idempotent_replay")
    assert again["listing_version"] == first["listing_version"] + 1
    assert plan_limits.usage(owner, repo=repo)["analyses_this_month"] == before + 2
    # 非法 regenerate
    try:
        tool_registry.execute_tool("listing_generate", {"regenerate": ""}, {**ctx, "confirmation": "tok-3"})
        raise AssertionError("should reject empty regenerate")
    except tool_registry.ToolCallError as exc:
        assert exc.code == "INVALID_ARGUMENT"
