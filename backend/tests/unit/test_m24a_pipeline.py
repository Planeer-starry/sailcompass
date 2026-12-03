"""M24a 工作流 v2 单元测试：版本化阶段表、product 段 agent/演示内容、v2 流水线行为、存储版本列。

覆盖契约 C-PIPELINE-STAGES@1 / C-AGENT-PRODUCT@1 / C-STORAGE-VERSION@1 的单元级验收点；
v1 语义用「种子任务显式降级 workflow_version=1」构造（C-TEST-ADAPT@1）。
"""
from __future__ import annotations

import pytest
from sqlalchemy import inspect
from sqlmodel import Session

from app.agents import load_prompt
from app.agents import pipeline_agents
from app.demo.builder import build_demo_result
from app.domain import pipeline
from app.storage import memory as task_manager
from app.storage.db import build_engine, init_db
from app.storage.models import Task
from app.storage.repository import MemoryRepository, SqlRepository, get_repository

INFO = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时",
    "params": "500ml",
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}

STAGES_V2 = ("product", "insight", "listing", "compliance", "quality")
STAGES_V1 = ("insight", "listing", "compliance", "quality")


def _stub_v2_agents(monkeypatch, calls: list, product_text: str = "产品分析正文"):
    """v2 流水线五段全部 stub，product/insight 间通过 calls 验证注入关系。"""

    def product_analysis(info, cfg=None):
        calls.append("product")
        return product_text

    def market_insight(info, cfg=None, product: str = ""):
        calls.append(("insight", product))
        return "洞察正文"

    def localize_listing(info, insight, cfg=None):
        calls.append("listing")
        return "文案正文"

    def compliance_check(info, listing, cfg=None, word_result=None, review_context=None):
        calls.append("compliance")
        rows = [{"item": "标签", "risk_level": "绿", "basis": "b", "action": "a"}]
        # M27：v2 初次生成按 C-REVIEW-GEN@1 三元组签名返回（checks 不含 version）；旧路径二元组不变
        if review_context is not None:
            checks = {
                sec: {"status": "manual_review", "summary": "测试桩无核验依据，需人工核验"}
                for sec in ("product", "insight", "listing")
            }
            return rows, "raw", checks
        return rows, "raw"

    def quality_check(info, insight, listing, rows, cfg=None):
        calls.append("quality")
        return "质检正文"

    monkeypatch.setattr(pipeline, "product_analysis", product_analysis)
    monkeypatch.setattr(pipeline, "market_insight", market_insight)
    monkeypatch.setattr(pipeline, "localize_listing", localize_listing)
    monkeypatch.setattr(pipeline, "compliance_check", compliance_check)
    monkeypatch.setattr(pipeline, "quality_check", quality_check)


# ---------- 版本化阶段表（C-PIPELINE-STAGES@1） ----------

def test_stages_for_selects_stage_list_by_version():
    # 场景：v2 返回五段（product 首段），v1 与未知版本回退旧四段
    assert pipeline.stages_for(2) == STAGES_V2
    assert pipeline.stages_for(1) == STAGES_V1
    assert pipeline.stages_for(0) == STAGES_V1
    assert pipeline.stages_for(99) == STAGES_V1


def test_v2_stage_prerequisites_table_shape():
    # 场景：v2 前置表逐段精确（product 无前置，链式递增）；v1 常量保持不变
    assert pipeline.PIPELINE_STAGES_V2 == STAGES_V2
    assert pipeline.STAGE_PREREQUISITES_V2 == {
        "product": (),
        "insight": ("product",),
        "listing": ("product", "insight"),
        "compliance": ("product", "insight", "listing"),
        "quality": ("product", "insight", "listing", "compliance"),
    }
    assert pipeline.PIPELINE_STAGES == STAGES_V1
    assert pipeline.STAGE_PREREQUISITES["insight"] == ()
    assert pipeline.STAGE_PREREQUISITES["listing"] == ("insight",)


def test_check_prerequisites_v2_insight_requires_product():
    # 场景：v2 任务 insight 段前置缺失仅报 product，错误消息格式与 v1 一致
    with pytest.raises(pipeline.MissingPrerequisiteError) as excinfo:
        pipeline.check_prerequisites({"result": {}}, "insight", workflow_version=2)

    assert excinfo.value.stage == "insight"
    assert excinfo.value.missing == ("product",)
    assert str(excinfo.value) == "缺少「insight」的前置段落：product；请先生成前置段落后再重试"


def test_check_prerequisites_v2_quality_requires_full_chain():
    # 场景：v2 quality 前置为四段全链，product 正文缺失/空白同样计为缺失
    with pytest.raises(pipeline.MissingPrerequisiteError) as blank:
        pipeline.check_prerequisites(
            {"result": {"product": "  ", "insight": "洞察", "listing": "文案", "compliance": [{"item": "x"}]}},
            "quality",
            workflow_version=2,
        )
    assert blank.value.missing == ("product",)

    with pytest.raises(pipeline.MissingPrerequisiteError) as empty:
        pipeline.check_prerequisites({}, "quality", workflow_version=2)
    assert empty.value.missing == ("product", "insight", "listing", "compliance")


def test_check_prerequisites_default_version_uses_v1_table():
    # 场景：不带版本参数的旧两参调用保持 v1 前置表（quality 不要求 product），兼容既有调用点
    with pytest.raises(pipeline.MissingPrerequisiteError) as excinfo:
        pipeline.check_prerequisites({}, "quality")

    assert excinfo.value.missing == ("insight", "listing", "compliance")
    # v1 语义下 product 正文存在与否不影响 quality 前置校验
    task = {"result": {"insight": "洞察", "listing": "文案", "compliance": [{"item": "x"}]}}
    assert pipeline.check_prerequisites(task, "quality") is None


# ---------- product 段 agent 与提示词（C-AGENT-PRODUCT@1） ----------

def test_product_analysis_prompt_declares_four_sections():
    # 场景：新提示词文件存在且声明四节结构，缺失资料要求写「待确认」
    text = load_prompt("product_analysis")
    for heading in ("## 产品定位", "## 已确认规格", "## 可支持卖点", "## 待确认项"):
        assert heading in text
    assert "待确认" in text


def test_product_analysis_loads_new_prompt_and_sends_info(monkeypatch):
    # 场景：product_analysis 与 market_insight 同构——读取 product_analysis 提示词 + 发送产品信息
    names: list[str] = []
    captured: dict = {}

    def fake_load_prompt(name):
        names.append(name)
        return "产品分析系统提示"

    def fake_call_llm(system, user, cfg=None, **kwargs):
        captured["system"] = system
        captured["user"] = user
        return "产品分析正文"

    monkeypatch.setattr(pipeline_agents, "load_prompt", fake_load_prompt)
    monkeypatch.setattr(pipeline_agents, "call_llm", fake_call_llm)

    assert pipeline_agents.product_analysis({"product": "保温杯"}) == "产品分析正文"
    assert names == ["product_analysis"]
    assert captured["system"] == "产品分析系统提示"
    assert "保温杯" in captured["user"]


def test_market_insight_appends_product_section_when_provided(monkeypatch):
    # 场景：v2 调用在用户消息末尾追加「===== 产品分析 =====」小节与 product 正文
    captured: dict = {}

    def fake_call_llm(system, user, cfg=None, **kwargs):
        captured["user"] = user
        return "洞察正文"

    monkeypatch.setattr(pipeline_agents, "call_llm", fake_call_llm)

    out = pipeline_agents.market_insight({"product": "保温杯"}, product="已有产品正文")

    assert out == "洞察正文"
    assert captured["user"].endswith("\n\n===== 产品分析 =====\n已有产品正文")


def test_market_insight_empty_product_keeps_legacy_output(monkeypatch):
    # 场景：product 为空串（v1 路径）时输出与不传 product 逐字符一致，不出现产品分析小节
    users: list[str] = []

    def fake_call_llm(system, user, cfg=None, **kwargs):
        users.append(user)
        return "洞察正文"

    monkeypatch.setattr(pipeline_agents, "call_llm", fake_call_llm)
    info = {"product": "保温杯", "platform": "Amazon"}

    first = pipeline_agents.market_insight(info)
    second = pipeline_agents.market_insight(info, product="")

    assert first == second == "洞察正文"
    assert users[0] == users[1]
    assert "产品分析" not in users[0]


# ---------- 演示模式 product 内容（C-AGENT-PRODUCT@1） ----------

def test_demo_builder_product_has_four_sections():
    # 场景：演示结果新增 product 键，文本含四节标题，只复述用户资料
    data = build_demo_result(INFO)
    assert "product" in data
    for heading in ("## 产品定位", "## 已确认规格", "## 可支持卖点", "## 待确认项"):
        assert heading in data["product"]
    assert "316 不锈钢保温杯" in data["product"]
    # demo_notice/tool_trace 等既有键不受影响
    assert data["demo"] is True
    assert "word_check" in data["tool_trace"]


def test_demo_builder_product_min_length_and_pending_marks():
    # 场景：任意合法 info（含空资料）下 product ≥300 字符；缺失资料与认证一律「待确认」
    empty = build_demo_result({})["product"]
    full = build_demo_result(INFO)["product"]
    assert len(empty) >= 300
    assert len(full) >= 300
    assert "待确认" in empty
    assert "认证与检测报告" in empty
    # 用户提供的卖点进入「可支持卖点」节
    assert "保温 12 小时" in full


# ---------- v2 流水线行为（C-PIPELINE-STAGES@1） ----------

def test_run_demo_pipeline_v2_writes_five_sections(monkeypatch):
    # 场景：演示模式新任务（默认 v2）按五段顺序写入，progress=5，每段均有版本与 revision 记录
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    task_id = task_manager.create_task()

    pipeline.run_demo_pipeline(task_id)

    task = task_manager.get_task(task_id)
    assert task["status"] == "done"
    assert task["workflow_version"] == 2
    assert task["progress"] == 5
    for section in STAGES_V2:
        assert task["result"].get(section), f"{section} 段应有演示内容"
        assert (task["current_versions"] or {}).get(section) == 1
        revisions = (task["revisions"] or {}).get(section) or []
        assert revisions and revisions[0]["instruction"] == "首次直出"
    # 合规快照仍按 v1 四段记录（M8c 契约不变，快照不含 product）
    repo_snapshots = get_repository().list_compliance_snapshots(task_id)
    assert len(repo_snapshots) == 1
    assert set(repo_snapshots[0]["section_versions"]) == set(STAGES_V1)


def test_run_pipeline_v2_passes_product_to_insight(monkeypatch):
    # 场景：v2 真实流水线先跑 product 段，insight 段收到 product 正文，progress=5
    calls: list = []
    _stub_v2_agents(monkeypatch, calls, product_text="注入用产品正文")
    task_id = task_manager.create_task()

    pipeline.run_pipeline(task_id, dict(INFO))

    task = task_manager.get_task(task_id)
    assert task["status"] == "done"
    assert task["progress"] == 5
    assert calls[0] == "product"
    assert calls[1] == ("insight", "注入用产品正文")
    assert calls[2:] == ["listing", "compliance", "quality"]
    assert task["result"]["product"] == "注入用产品正文"


def test_run_pipeline_v1_keeps_legacy_insight_call(monkeypatch):
    # 场景：v1 降级任务保持旧四段——insight stub 不接受 product 关键字（误传会 TypeError），不写 product
    calls: list = []

    def market_insight(info, cfg=None):
        calls.append("insight")
        return "洞察正文"

    def localize_listing(info, insight, cfg=None):
        calls.append("listing")
        return "文案正文"

    def compliance_check(info, listing, cfg=None, word_result=None):
        calls.append("compliance")
        return [{"item": "标签", "risk_level": "绿", "basis": "b", "action": "a"}], "raw"

    def quality_check(info, insight, listing, rows, cfg=None):
        calls.append("quality")
        return "质检正文"

    monkeypatch.setattr(pipeline, "market_insight", market_insight)
    monkeypatch.setattr(pipeline, "localize_listing", localize_listing)
    monkeypatch.setattr(pipeline, "compliance_check", compliance_check)
    monkeypatch.setattr(pipeline, "quality_check", quality_check)

    task_id = task_manager.create_task()
    task_manager.update_task(task_id, workflow_version=1)

    pipeline.run_pipeline(task_id, dict(INFO))

    task = task_manager.get_task(task_id)
    assert task["status"] == "done"
    assert task["progress"] == 4
    assert calls == ["insight", "listing", "compliance", "quality"]
    assert "product" not in task["result"]


def test_run_pipeline_v2_retry_from_insight_reuses_product(monkeypatch):
    # 场景：v2 断点重试从 insight 起——product 段不重跑，insight 复用已有 product 正文
    calls: list = []
    _stub_v2_agents(monkeypatch, calls, product_text="重跑时不应再次生成")
    task_id = task_manager.create_task()
    task_manager.append_result(task_id, product="已有产品正文", insight="已有洞察正文")
    task_manager.set_section_time(task_id, "product")
    task_manager.set_current_version(task_id, "product", 1)
    task_manager.set_section_time(task_id, "insight")
    task_manager.set_current_version(task_id, "insight", 1)

    pipeline.run_pipeline(task_id, dict(INFO), from_stage="insight")

    task = task_manager.get_task(task_id)
    assert task["status"] == "done"
    # product 段跳过（不生成），insight 起步且收到复用的 product 正文
    assert "product" not in calls
    assert calls[0] == ("insight", "已有产品正文")
    assert task["result"]["product"] == "已有产品正文"


# ---------- 存储层版本列（C-STORAGE-VERSION@1） ----------

def test_sql_repository_new_task_writes_two_and_legacy_row_reads_one(tmp_path):
    # 场景：SQL 仓储唯一创建入口固定写 2；手工降级的旧行读出 1
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/m24a-sql.db")
    init_db(engine)
    repo = SqlRepository(engine=engine)

    legacy_id = repo.create_task()
    with engine.begin() as connection:
        # 模拟既有旧行（列默认 1 语义）
        connection.exec_driver_sql(f"UPDATE task SET workflow_version = 1 WHERE id = '{legacy_id}'")

    assert repo.get_task(legacy_id)["workflow_version"] == 1
    new_id = repo.create_task()
    assert repo.get_task(new_id)["workflow_version"] == 2


def test_init_db_workflow_version_column_is_idempotent(tmp_path):
    # 场景：重复 init_db 不报错，task 表存在 workflow_version 列（幂等补列）
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/m24a-init.db")
    init_db(engine)
    init_db(engine)

    columns = {column["name"] for column in inspect(engine).get_columns("task")}
    assert "workflow_version" in columns


def test_memory_repository_update_task_supports_workflow_version():
    # 场景：内存仓储 update_task 支持 workflow_version 键（测试降级与适配专用通道）
    repo = MemoryRepository()
    task_id = repo.create_task()

    assert repo.get_task(task_id)["workflow_version"] == 2
    repo.update_task(task_id, workflow_version=1)
    assert repo.get_task(task_id)["workflow_version"] == 1
    repo.update_task(task_id, workflow_version=2)
    assert repo.get_task(task_id)["workflow_version"] == 2


def test_list_tasks_projects_workflow_version():
    # 场景：内存仓储 list_tasks 投影包含 workflow_version，双仓储行为一致（memory 侧）
    repo = MemoryRepository()
    repo.create_task()
    listed = repo.list_tasks()
    assert len(listed) == 1
    assert listed[0]["workflow_version"] == 2