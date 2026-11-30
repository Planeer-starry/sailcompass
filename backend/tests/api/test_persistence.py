"""持久化测试：写入 sqlite 文件后新建 engine/repository 重读，模拟服务重启后可查完整结果。"""
from __future__ import annotations

from app.storage.db import build_engine, init_db
from app.storage.repository import SqlRepository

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
    {"item": "平台规则", "risk_level": "", "basis": "", "action": "", "need_verify": "", "action_status": "待处理"},
]


def _seed(repo) -> str:
    """写入一个任务：状态、四段结果、info、版本与时间戳齐全。"""
    tid = repo.create_task()
    repo.update_task(tid, info=INFO)

    repo.append_result(tid, insight="市场洞察正文")
    repo.set_section_time(tid, "insight", time_value=1000.0)
    repo.set_current_version(tid, "insight", 1)
    repo.add_revision(tid, "insight", "市场洞察正文", "首次直出", time_value=1000.0, version=1)

    repo.append_result(tid, listing="上架文案正文", compliance=COMPLIANCE_ROWS, compliance_raw="RAW")
    repo.set_section_time(tid, "listing", time_value=2000.0)
    repo.set_current_version(tid, "listing", 1)
    repo.add_revision(tid, "listing", "上架文案正文", "首次直出", time_value=2000.0, version=1)

    repo.append_result(tid, quality="交叉质检正文")
    repo.update_task(tid, status="done", stage="", progress=4)
    return tid


def test_task_survives_restart(tmp_path) -> None:
    """同一 sqlite 文件：写入后释放 engine，全新 engine/repository 重读，字段完整一致。"""
    db_url = f"sqlite:///{tmp_path.as_posix()}/persist.db"

    engine = build_engine(db_url)
    init_db(engine)
    repo = SqlRepository(engine=engine)
    tid = _seed(repo)
    before = repo.get_task(tid)
    engine.dispose()

    # 模拟重启：全新引擎与会话工厂重新打开同一文件
    engine2 = build_engine(db_url)
    init_db(engine2)
    repo2 = SqlRepository(engine=engine2)
    after = repo2.get_task(tid)
    engine2.dispose()

    assert after is not None
    assert after["status"] == "done"
    assert after["progress"] == 4
    assert after["info"] == INFO
    assert after["result"]["insight"] == "市场洞察正文"
    assert after["result"]["listing"] == "上架文案正文"
    assert after["result"]["quality"] == "交叉质检正文"
    assert after["result"]["compliance_raw"] == "RAW"
    assert after["result"]["compliance"] == COMPLIANCE_ROWS
    assert after["revisions"] == before["revisions"]
    assert after["current_versions"] == before["current_versions"]
    assert after["section_times"] == before["section_times"]
    assert after == before