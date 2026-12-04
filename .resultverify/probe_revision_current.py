"""探针：判定 demo_v2_four_stage_flow.py 的 compliance-revision-consistent FAIL 归因。

revisions 接口（sections_v1.py list_revisions_v1）返回 current=result.get(section, "")，
对 compliance 段 result 里存的是 rows 列表（非 markdown 字符串）——若如此，则
current == compliance_md 恒 False 属脚本断言字段选错（误报）；版本记录的真实载体是
history 中 version=1 的 content（add_revision 存入）。本探针真实执行两种比较：
1. current 的类型（预期 list → 证实断言字段错误）
2. history 中 version=1 的 content 是否与详情 compliance 正文逐字符一致（预期 True → 实现正确）
"""
from __future__ import annotations

import sys
from pathlib import Path

VERIFY_DIR = Path(__file__).resolve().parents[1] / ".codeartsdoer" / "plans" / "m28-drop-quality" / "verify"
sys.path.insert(0, str(VERIFY_DIR))

from _common import (  # noqa: E402
    CREATE_BODY,
    DEMO_HEADERS,
    MemoryRepository,
    TestClient,
    app,
    reset_repository,
    set_repository,
)


def main() -> int:
    set_repository(MemoryRepository())
    try:
        with TestClient(app, headers=DEMO_HEADERS) as client:
            created = client.post("/api/v1/tasks", json=CREATE_BODY)
            tid = created.json()["task"]["id"]
            detail = client.get(f"/api/v1/tasks/{tid}").json()["task"]
            md = detail["sections"]["compliance"]
            rev = client.get(f"/api/v1/tasks/{tid}/sections/compliance/revisions").json()

            cur = rev.get("current")
            print(f"PROBE type(current) = {type(cur).__name__}（list 则证实脚本断言字段选错）")
            history = rev.get("history") or []
            print(f"PROBE history versions/content 类型 = "
                  f"{[(h.get('version'), type(h.get('content')).__name__) for h in history]}")
            v1 = next((h for h in history if h.get("version") == 1), None)
            if v1 is None:
                print("PROBE history 无 version=1 记录 → 版本记录缺失（真 bug）")
                return 1
            eq = v1.get("content") == md
            print(f"PROBE history[v1].content == 详情 compliance 正文（含质检结论小节）: {eq}")
            if not eq:
                a, b = v1.get("content") or "", md
                for i in range(min(len(a), len(b))):
                    if a[i] != b[i]:
                        print(f"PROBE 首个差异位置 {i}: {a[max(0, i - 20):i + 60]!r} vs {b[max(0, i - 20):i + 60]!r}")
                        break
                print(f"PROBE len: 版本记录={len(a)}, 详情正文={len(b)}")
                return 1
            print("PROBE VERDICT: PASS — 版本记录（add_revision）内容与详情正文一致，"
                  "demo 脚本 FAIL 为断言字段选错（current 是 rows 列表非字符串）")
            return 0
    finally:
        reset_repository()


if __name__ == "__main__":
    sys.exit(main())