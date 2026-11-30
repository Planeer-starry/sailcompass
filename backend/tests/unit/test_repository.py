"""双实现一致性单测：MemoryRepository 与 SqlRepository 跑同一操作序列，get_task 结果必须等价。"""
from __future__ import annotations

from app.storage.db import build_engine, init_db
from app.storage.repository import MemoryRepository, SqlRepository

COMPLIANCE_ROWS = [
    {
        "item": "美国认证与合规文件",
        "risk_level": "红",
        "basis": "需确认适用性",
        "action": "准备检测报告",
        "need_verify": "是",
        "action_status": "待处理",
    },
    {"item": "平台规则"},
]


def _sequence(repo) -> dict:
    """对任一实现执行同一组操作，返回可比对的快照与各项读取结果。"""
    tid = repo.create_task()
    assert repo.get_task("missing-task") is None

    repo.update_task(
        tid,
        info={
            "product": "316 不锈钢保温杯",
            "selling_points": "保温 12 小时",
            "params": "500ml",
            "category": "家居",
            "platform": "亚马逊",
            "market": "美国",
            "languages": ["en", "ja"],
        },
        stage="insight",
        progress=1,
    )
    snapshots = [repo.get_task(tid)]
    assert snapshots[0]["result"] == {}

    repo.append_result(tid, insight="市场洞察正文")
    repo.set_section_time(tid, "insight", time_value=1000.0)
    repo.set_current_version(tid, "insight", 1)
    repo.add_revision(tid, "insight", "市场洞察正文", "首次直出", time_value=1000.0, version=1)
    assert repo.add_revision(tid, "insight", "市场洞察正文", "重复", time_value=1001.0, version=1) == 1

    repo.append_result(
        tid,
        listing="上架文案正文",
        tool_trace={"word_check": {"ok": True}},
        demo=True,
        demo_notice="示例数据",
    )
    repo.append_result(tid, compliance=COMPLIANCE_ROWS, compliance_raw="RAW")
    repo.append_result(tid, quality="交叉质检正文")
    repo.update_task(tid, status="done", stage="", progress=4)
    repo.add_revision(tid, "listing", "旧文案", time_value=2000.0)
    repo.add_revision(tid, "quality", "旧质检", time_value=3000.0, version=1)

    snapshots.append(repo.get_task(tid))

    rev_insight = repo.get_revisions(tid, "insight")
    rev_listing = repo.get_revisions(tid, "listing")
    cv_insight = repo.get_current_version(tid, "insight")
    cv_listing = repo.get_current_version(tid, "listing")
    st_insight = repo.get_section_time(tid, "insight")

    for index in range(12):
        repo.append_chat(tid, "listing", f"问{index}", f"答{index}")
    chat = repo.get_chat_history(tid, "listing")

    removed = repo.delete_revisions(tid, "insight", [1])
    snapshots.append(repo.get_task(tid))

    return {
        "snapshots": snapshots,
        "rev_insight": rev_insight,
        "rev_listing": rev_listing,
        "cv_insight": cv_insight,
        "cv_listing": cv_listing,
        "st_insight": st_insight,
        "chat": chat,
        "removed": removed,
    }


def _comparable(snapshot: dict) -> dict:
    """去掉创建时间（两次创建必然不同），其余字段必须完全一致。"""
    if snapshot is None:
        return None
    cleaned = dict(snapshot)
    cleaned.pop("created", None)
    return cleaned


def test_memory_and_sql_get_task_equivalent(tmp_path) -> None:
    memory_result = _sequence(MemoryRepository())

    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/repo.db")
    init_db(engine)
    sql_result = _sequence(SqlRepository(engine=engine))

    assert len(memory_result["snapshots"]) == len(sql_result["snapshots"])
    for memory_snapshot, sql_snapshot in zip(memory_result["snapshots"], sql_result["snapshots"]):
        assert isinstance(sql_snapshot["created"], float)
        assert _comparable(memory_snapshot) == _comparable(sql_snapshot)

    for key in ("rev_insight", "rev_listing", "cv_insight", "cv_listing", "st_insight", "chat", "removed"):
        assert memory_result[key] == sql_result[key], key