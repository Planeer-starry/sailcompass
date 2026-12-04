"""M8c 单元：合规快照仓储（Memory/Sql 双实现一致）+ 流水线/重跑写快照（C-M8C-TESTS@1）。

覆盖：
- add_compliance_snapshot 只增不改 + 深拷贝入参；
- list_compliance_snapshots 按 created_at 升序；
- get_compliance_snapshot 精确匹配且并列取最新；
- get_section_content_by_version 跨任务不命中；
- run_demo_pipeline 写 compliance 后确有快照；
- recheck_compliance_business 重跑后追加一条新快照。
"""
from __future__ import annotations

import pytest

from app.domain import pipeline
from app.domain.compliance import recheck_compliance_business
from app.storage.db import build_engine, init_db
from app.storage.repository import MemoryRepository, SqlRepository, get_repository

INFO = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时",
    "params": "500ml",
    "category": "家居",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["en"],
}

FULL_V1 = {"insight": 1, "listing": 1, "compliance": 1, "quality": 1}

# M28（C-V2-STAGES@1）：v2 任务快照段集为四新段（不含 quality），与 snapshot_sections_for(2) 一致
FULL_V2 = {"product": 1, "insight": 1, "listing": 1, "compliance": 1}


def _row(item: str, risk: str = "红", status: str = "待处理") -> dict:
    return {
        "item": item,
        "risk_level": risk,
        "basis": f"{item} 的依据",
        "action": f"{item} 的整改",
        "need_verify": "是",
        "action_status": status,
    }


def _repositories(tmp_path) -> list:
    """Memory + 独立 SQLite 两种实现，逐一验证行为一致。"""
    memory = MemoryRepository()
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/snapshot.db")
    init_db(engine)
    return [memory, SqlRepository(engine=engine)]


# ---------- 场景 9：快照仓储单元（双实现） ----------

def test_add_snapshot_is_append_only_and_deep_copied(tmp_path) -> None:
    results = []
    for repo in _repositories(tmp_path):
        task_id = repo.create_task()
        rows = [_row("风险一")]
        first_id = repo.add_compliance_snapshot(task_id, FULL_V1, rows)
        second_id = repo.add_compliance_snapshot(task_id, FULL_V1, [_row("风险二")])

        # 只增：两次写入都保留，id 递增
        assert second_id > first_id
        snaps = repo.list_compliance_snapshots(task_id)
        assert len(snaps) == 2
        assert [snap["id"] for snap in snaps] == [first_id, second_id]
        assert [snap["rows"][0]["item"] for snap in snaps] == ["风险一", "风险二"]

        # 深拷贝：修改入参不应污染已落库快照
        rows[0]["item"] = "被篡改"
        assert repo.list_compliance_snapshots(task_id)[0]["rows"][0]["item"] == "风险一"

        # 版本值统一 int，键为 str
        assert snaps[0]["section_versions"] == FULL_V1
        assert all(isinstance(v, int) for v in snaps[0]["section_versions"].values())

        results.append([snap["rows"] for snap in snaps])

    assert results[0] == results[1]


def test_get_snapshot_exact_match_returns_latest(tmp_path) -> None:
    results = []
    for repo in _repositories(tmp_path):
        task_id = repo.create_task()
        repo.add_compliance_snapshot(task_id, FULL_V1, [_row("旧快照")])
        repo.add_compliance_snapshot(task_id, FULL_V1, [_row("新快照")])
        repo.add_compliance_snapshot(task_id, {"insight": 2, "listing": 1, "compliance": 1, "quality": 1}, [_row("他组")])

        # 精确匹配命中同版本组合，且并列时取最新一条
        matched = repo.get_compliance_snapshot(task_id, FULL_V1)
        assert matched is not None
        assert matched["rows"][0]["item"] == "新快照"

        # 键顺序无关
        reordered = {"quality": 1, "listing": 1, "insight": 1, "compliance": 1}
        assert repo.get_compliance_snapshot(task_id, reordered)["rows"][0]["item"] == "新快照"

        # 无匹配组合返回 None
        assert repo.get_compliance_snapshot(task_id, {"insight": 9, "listing": 9, "compliance": 9, "quality": 9}) is None
        # 任务不存在返回 None
        assert repo.get_compliance_snapshot("missing-task", FULL_V1) is None
        results.append(matched["rows"])

    assert results[0] == results[1]


def test_get_section_content_by_version_isolated_across_tasks(tmp_path) -> None:
    results = []
    for repo in _repositories(tmp_path):
        task_a = repo.create_task()
        task_b = repo.create_task()
        assert repo.add_revision(task_a, "listing", "A 的 v1 正文", version=1) == 1
        assert repo.add_revision(task_b, "listing", "B 的 v1 正文", version=1) == 1

        # 同段同版本按任务隔离，绝不跨任务命中
        assert repo.get_section_content_by_version(task_a, "listing", 1) == "A 的 v1 正文"
        assert repo.get_section_content_by_version(task_b, "listing", 1) == "B 的 v1 正文"

        # 不存在的版本 / 任务返回 None
        assert repo.get_section_content_by_version(task_a, "listing", 2) is None
        assert repo.get_section_content_by_version("missing-task", "listing", 1) is None
        results.append((
            repo.get_section_content_by_version(task_a, "listing", 1),
            repo.get_section_content_by_version(task_b, "listing", 1),
        ))

    assert results[0] == results[1]


# ---------- 场景 10：pipeline / recheck 写快照 ----------

def test_demo_pipeline_writes_compliance_snapshot(monkeypatch) -> None:
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    repo = get_repository()
    task_id = repo.create_task()
    repo.update_task(task_id, info=INFO)
    assert repo.list_compliance_snapshots(task_id) == []

    pipeline.run_demo_pipeline(task_id)

    snaps = repo.list_compliance_snapshots(task_id)
    assert len(snaps) == 1
    assert snaps[0]["task_id"] == task_id
    # M28（C-TEST-ADAPT@1）：demo 任务默认 v2，快照段集按任务版本为四新段
    assert snaps[0]["section_versions"] == FULL_V2
    assert snaps[0]["rows"], "演示流水线应写入非空合规行快照"


def test_recheck_appends_one_more_snapshot(monkeypatch) -> None:
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    repo = get_repository()
    task_id = repo.create_task()
    repo.update_task(task_id, info=INFO)
    # M27：v2 recheck 前三段（product/insight/listing）齐备才能核验（C-REVIEW-RECHECK@1）
    repo.append_result(task_id, product="产品正文", insight="洞察正文", listing="上架文案正文")
    before = len(repo.list_compliance_snapshots(task_id))

    result = recheck_compliance_business(task_id, demo=True)

    assert "rows" in result and result["rows"]
    snaps = repo.list_compliance_snapshots(task_id)
    assert len(snaps) == before + 1
    latest = snaps[-1]
    # M28（C-TEST-ADAPT@1）：v2 recheck 快照段集为四新段（写入端与查询端共用 snapshot_sections_for）
    assert latest["section_versions"] == FULL_V2
    assert latest["rows"], "重跑合规后应写入非空合规行快照"