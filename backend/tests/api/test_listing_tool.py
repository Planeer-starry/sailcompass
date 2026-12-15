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

