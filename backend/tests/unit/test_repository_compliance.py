"""双实现一致性单测：合规 row_key / 状态落库 / 待处理统计 / 任务列表 + Markdown 导出。"""
from __future__ import annotations

import hashlib
import time

import pytest

from app.exporters.markdown import build_report_markdown
from app.storage.db import build_engine, init_db
from app.storage.repository import MemoryRepository, SqlRepository

INFO = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时",
    "params": "500ml",
    "category": "家居",
    "platform": "亚马逊",
    "market": "美国",
    "languages": ["en", "ja"],
}

COMPLIANCE_ROWS = [
    {
        "item": "美国认证与合规文件",
        "risk_level": "红",
        "basis": "需确认适用性",
        "action": "准备检测报告",
        "need_verify": "是",
        "action_status": "待处理",
    },
    {
        "item": "平台规则",
        "risk_level": "黄",
        "basis": "平台禁售条款",
        "action": "补充说明书",
        "need_verify": "否",
        "action_status": "待处理",
    },
    {
        "item": "包装标识",
        "risk_level": "绿",
        "basis": "已符合要求",
        "action": "",
        "need_verify": "否",
        "action_status": "待处理",
    },
    {
        "item": "材质标注",
        "risk_level": "红",
        "basis": "需补充检测编号",
        "action": "补报告编号",
        "need_verify": "是",
        "action_status": "已整改",
    },
]

ROW_KEYS = {"item", "risk_level", "basis", "action", "need_verify", "action_status", "row_key"}
CONTRACT_KEYS = {"item", "risk_level", "basis", "action", "need_verify", "action_status"}
# M24a：list_tasks 投影新增 workflow_version 键（v1=旧四段 / v2=五段），轻量列表契约随之演进
LIST_KEYS = {"id", "status", "stage", "progress", "created", "info", "error", "demo", "workflow_version"}


def _expected_key(item: str, basis: str) -> str:
    return hashlib.sha1(f"{item}|{basis}".encode()).hexdigest()


def _seed(repo) -> str:
    """写入一个已完成任务：info、四段结果与合规清单齐全。"""
    task_id = repo.create_task()
    repo.update_task(task_id, info=INFO, stage="", progress=4)
    repo.append_result(
        task_id,
        insight="市场洞察正文",
        listing="上架文案正文",
        compliance=COMPLIANCE_ROWS,
        quality="交叉质检正文",
    )
    repo.update_task(task_id, status="done")
    return task_id


def _repositories(tmp_path) -> list:
    memory = MemoryRepository()
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/compliance.db")
    init_db(engine)
    return [memory, SqlRepository(engine=engine)]


def test_row_key_and_pending_count_consistent(tmp_path) -> None:
    results = []
    for repo in _repositories(tmp_path):
        task_id = _seed(repo)
        rows = repo.get_compliance_rows(task_id)
        assert [row["row_key"] for row in rows] == [
            _expected_key(row["item"], row["basis"]) for row in COMPLIANCE_ROWS
        ]
        assert [row["item"] for row in rows] == [row["item"] for row in COMPLIANCE_ROWS]
        assert all(set(row) == ROW_KEYS for row in rows)
        assert repo.pending_compliance_count(task_id) == 2
        assert repo.get_compliance_rows("missing-task") == []
        assert repo.pending_compliance_count("missing-task") == 0
        results.append((rows, repo.pending_compliance_count(task_id)))

    assert results[0] == results[1]


def test_set_compliance_status_consistent(tmp_path) -> None:
    results = []
    for repo in _repositories(tmp_path):
        task_id = _seed(repo)
        row_key = repo.get_compliance_rows(task_id)[0]["row_key"]

        updated = repo.set_compliance_status(task_id, row_key, "已整改")
        assert updated is not None
        assert updated["row_key"] == row_key
        assert updated["action_status"] == "已整改"
        assert repo.pending_compliance_count(task_id) == 1
        assert repo.get_compliance_rows(task_id)[0]["action_status"] == "已整改"

        contract_row = repo.get_task(task_id)["result"]["compliance"][0]
        assert set(contract_row) == CONTRACT_KEYS
        assert contract_row["action_status"] == "已整改"

        assert repo.set_compliance_status(task_id, "not-a-row-key", "已整改") is None
        assert repo.set_compliance_status("missing-task", row_key, "已整改") is None
        results.append((updated, repo.get_compliance_rows(task_id), repo.pending_compliance_count(task_id)))

    assert results[0] == results[1]


def test_sql_compliance_status_survives_restart(tmp_path) -> None:
    db_url = f"sqlite:///{tmp_path.as_posix()}/restart.db"

    engine = build_engine(db_url)
    init_db(engine)
    repo = SqlRepository(engine=engine)
    task_id = _seed(repo)
    row_key = repo.get_compliance_rows(task_id)[0]["row_key"]
    assert repo.set_compliance_status(task_id, row_key, "已确认") is not None
    engine.dispose()

    engine2 = build_engine(db_url)
    init_db(engine2)
    repo2 = SqlRepository(engine=engine2)
    rows = repo2.get_compliance_rows(task_id)
    assert rows[0]["row_key"] == row_key
    assert rows[0]["action_status"] == "已确认"
    assert repo2.pending_compliance_count(task_id) == 1
    assert repo2.get_task(task_id)["result"]["compliance"][0]["action_status"] == "已确认"
    engine2.dispose()


def test_list_tasks_ordered_and_lightweight(tmp_path) -> None:
    snapshots = []
    for repo in _repositories(tmp_path):
        created = []
        for index in range(3):
            task_id = repo.create_task()
            repo.update_task(task_id, info={**INFO, "product": f"产品{index}"})
            created.append(task_id)
            if index < 2:
                time.sleep(0.01)

        listed = repo.list_tasks()
        assert [task["id"] for task in listed] == list(reversed(created))
        assert all(set(task) == LIST_KEYS for task in listed)
        assert listed[0]["info"] == {**INFO, "product": "产品2"}
        assert listed[0]["demo"] is False

        assert [task["id"] for task in repo.list_tasks(limit=1)] == [created[-1]]
        assert len(repo.list_tasks(limit=0)) == 1
        assert len(repo.list_tasks(limit=200)) == 3
        snapshots.append([
            {**{key: value for key, value in task.items() if key not in ("created", "id")}, "id": index}
            for index, task in enumerate(listed)
        ])

    assert snapshots[0] == snapshots[1]


def test_build_report_markdown_sections() -> None:
    result = {
        "insight": "市场洞察正文",
        "listing": "上架文案正文",
        "compliance": COMPLIANCE_ROWS,
        "quality": "交叉质检正文",
        "translate": "Multi-language listing",
    }
    info = {**INFO, "created": 1000.0}

    text = build_report_markdown(result, info)
    assert text.startswith("# 出海罗盘 · 出海诊断报告")
    for title in ("一、市场洞察", "二、上架文案（中文）", "三、合规体检", "四、交叉质检"):
        assert title in text
    assert "| 风险项 | 风险等级 | 依据 | 整改建议 | 需人工核实 | 处理状态 |" in text
    assert "美国认证与合规文件" in text
    assert "市场洞察正文" in text
    assert "多语翻译" not in text

    assert "多语翻译" in build_report_markdown(result, info, ["translate"])

    only_insight = build_report_markdown(result, info, ["insight"])
    assert "市场洞察正文" in only_insight
    assert "上架文案正文" not in only_insight

    with pytest.raises(ValueError):
        build_report_markdown({}, info)