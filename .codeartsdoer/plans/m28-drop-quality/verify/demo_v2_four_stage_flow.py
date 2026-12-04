"""验收脚本：演示模式 v2 四段链（R1–R5 / design.md §1）。

真实执行路径（fastapi.testclient 进程内，复用 tests/conftest.py 隔离）：
- 主链：POST /api/v1/tasks（X-Force-Mode: demo）→ 后台演示流水线（M28 后 v2 只四段：
  product/insight/listing/compliance，无 quality 段）→ done 后 progress=4
- 详情 sections 只返回四键（无 quality 键），compliance 正文含「质检结论」小节
  （demo checks：product=pass / insight=manual_review / listing=manual_review）
- quality 相关请求一律 400：导出三入口（sections/contents/versions 出现 quality）、
  改写/回退/删除版本/重算质检、from_stage=quality 重试
- 快照段集版本化：红黄行处理 → compliance/recheck → 导出 versions 四新段 → 200
  （v2 快照四新段 ↔ 导出 effective 四新段两端一致，C-V2-STAGES@1 / C-V2-API@1）

用法：python demo_v2_four_stage_flow.py（任意工作目录；判定行 CHECK ... PASS/FAIL 供解析）。
"""
from __future__ import annotations

import sys

from _common import (
    CONCLUSION_HEADER,
    CREATE_BODY,
    DEMO_CHECK_STATUS,
    DEMO_HEADERS,
    EXPORT_QUALITY_MSG,
    REVIEW_SECTIONS,
    SECTION_QUALITY_MSG,
    V2_STAGES,
    Checker,
    MemoryRepository,
    TestClient,
    app,
    get_repository,
    reset_repository,
    review_checks_summary,
    settle_red_yellow_rows,
    set_repository,
)

QUALITY_REWRITE = "## 质检说明（应被 v2 拒绝）\n- 该内容不应写入任何版本。\n"


def main() -> int:
    checker = Checker("demo-v2-four-stage-flow")
    set_repository(MemoryRepository())
    try:
        with TestClient(app, headers=DEMO_HEADERS) as client:
            # ---- A. 创建 → done：v2 四段流水线，progress=4 ----
            created = client.post("/api/v1/tasks", json=CREATE_BODY)
            brief = created.json().get("task") or {}
            task_id = brief.get("id", "")
            checker.check(
                "C-V2-STAGES@1",
                "create-v2-demo",
                created.status_code == 200 and brief.get("workflow_version") == 2,
                f"POST /api/v1/tasks -> {created.status_code}, "
                f"workflow_version={brief.get('workflow_version')}",
            )
            if not task_id:
                checker.check("R5", "flow-aborted", False, "创建失败，后续检查跳过")
                return checker.finish()

            detail = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            checker.check(
                "R1",
                "v2-done-progress-4",
                detail.get("status") == "done" and detail.get("progress") == 4,
                f"status={detail.get('status')} progress={detail.get('progress')}（v2 done 须 progress=4）",
            )

            # ---- B. 详情 sections：四键、无 quality ----
            sections = detail.get("sections") or {}
            keys = list(sections.keys())
            checker.check(
                "C-V2-API@1",
                "v2-sections-no-quality",
                "quality" not in keys
                and set(keys) == set(V2_STAGES)
                and keys[:1] == ["product"],
                f"sections_keys={keys}（v2 须只含 product/insight/listing/compliance 四键）",
            )
            filled = all(bool(sections.get(name)) for name in V2_STAGES)
            checker.check(
                "R1",
                "v2-four-stages-filled",
                filled,
                f"四段非空={filled}",
            )

            # ---- C. compliance 正文含质检结论小节（demo checks 无 risk） ----
            compliance_md = sections.get("compliance") or ""
            checker.check(
                "R2",
                "conclusion-header-present",
                CONCLUSION_HEADER in compliance_md,
                f"详情 compliance 含「{CONCLUSION_HEADER}」={CONCLUSION_HEADER in compliance_md}",
            )
            manual_count = compliance_md.count("需人工核验")
            checker.check(
                "R2",
                "conclusion-labels-demo",
                "未发现风险" in compliance_md
                and manual_count >= 2
                and "矛盾提示" not in compliance_md,
                f"pass 标签命中={'未发现风险' in compliance_md}，manual_review 标签 {manual_count} 行（须 ≥2），"
                f"无 risk 段时不应出现矛盾提示={'矛盾提示' not in compliance_md}",
            )

            review = detail.get("compliance_review") or {}
            checks = review.get("checks") or {}
            statuses = {name: (checks.get(name) or {}).get("status") for name in REVIEW_SECTIONS}
            versions = [((checks.get(name) or {}).get("version")) for name in REVIEW_SECTIONS]
            checker.check(
                "R2",
                "review-current-checks",
                review.get("state") == "current"
                and statuses == DEMO_CHECK_STATUS
                and versions == [1, 1, 1],
                f"state={review.get('state')} 三段 status={statuses} version={versions}（demo 初次均=1）",
            )

            # 初次生成的版本记录内容与详情正文一致（含质检结论小节）。
            # 版本记录载体是 history（add_revision 存入）；current=result[section] 直出，
            # 对 compliance 段是 rows 列表而非 markdown 字符串，不能用于该比较。
            rev_list = client.get(
                f"/api/v1/tasks/{task_id}/sections/compliance/revisions"
            ).json()
            v1_rev = next(
                (h for h in (rev_list.get("history") or []) if h.get("version") == 1), None
            )
            revision_consistent = isinstance(v1_rev, dict) and v1_rev.get("content") == compliance_md
            checker.check(
                "R2",
                "compliance-revision-consistent",
                revision_consistent,
                f"版本记录 version=1 content 与详情 compliance 正文一致={revision_consistent}"
                f"（current=result 直出为 rows 列表，版本记录以 history 为准）",
            )

            # ---- D. quality 400 系列（C-V2-API@1：v2 quality 相关请求一律 400） ----
            exp_sec = client.post(
                f"/api/v1/tasks/{task_id}/export", json={"format": "md", "sections": ["quality"]}
            )
            err = exp_sec.json().get("error") or {}
            checker.check(
                "R3",
                "export-sections-quality-400",
                exp_sec.status_code == 400
                and err.get("code") == "VALIDATION_ERROR"
                and (err.get("details") or {}).get("field") == "sections.quality"
                and err.get("message") == EXPORT_QUALITY_MSG,
                f"POST export(sections=[quality]) -> {exp_sec.status_code}, "
                f"field={(err.get('details') or {}).get('field')!r}, message={err.get('message')!r}",
            )

            exp_cont = client.post(
                f"/api/v1/tasks/{task_id}/export",
                json={"format": "md", "contents": {"quality": "覆盖内容"}},
            )
            err = exp_cont.json().get("error") or {}
            checker.check(
                "R3",
                "export-contents-quality-400",
                exp_cont.status_code == 400
                and (err.get("details") or {}).get("field") == "sections.quality",
                f"POST export(contents.quality) -> {exp_cont.status_code}, "
                f"field={(err.get('details') or {}).get('field')!r}",
            )

            exp_ver = client.post(
                f"/api/v1/tasks/{task_id}/export",
                json={"format": "md", "versions": {"quality": 1}},
            )
            err = exp_ver.json().get("error") or {}
            checker.check(
                "R3",
                "export-versions-quality-400",
                exp_ver.status_code == 400
                and (err.get("details") or {}).get("field") == "sections.quality",
                f"POST export(versions.quality) -> {exp_ver.status_code}, "
                f"field={(err.get('details') or {}).get('field')!r}"
                f"（versions 校验须先于既有段合法性校验，否则 field 会是 versions.quality）",
            )

            patched = client.patch(
                f"/api/v1/tasks/{task_id}/sections/quality", json={"content": QUALITY_REWRITE}
            )
            err = patched.json().get("error") or {}
            checker.check(
                "R4",
                "v2-patch-quality-400",
                patched.status_code == 400
                and (err.get("details") or {}).get("field") == "section"
                and err.get("message") == SECTION_QUALITY_MSG,
                f"PATCH sections/quality -> {patched.status_code}, "
                f"field={(err.get('details') or {}).get('field')!r}, message={err.get('message')!r}",
            )

            restored = client.post(
                f"/api/v1/tasks/{task_id}/sections/quality/revisions/1/restore"
            )
            err = restored.json().get("error") or {}
            checker.check(
                "R4",
                "v2-restore-quality-400",
                restored.status_code == 400
                and (err.get("details") or {}).get("field") == "section",
                f"POST sections/quality/revisions/1/restore -> {restored.status_code}, "
                f"field={(err.get('details') or {}).get('field')!r}",
            )

            # httpx 0.28 起 delete() 快捷方法不接受 json 正文，统一用 request 构造
            deleted = client.request(
                "DELETE",
                f"/api/v1/tasks/{task_id}/sections/quality/revisions",
                json={"versions": [1]},
            )
            err = deleted.json().get("error") or {}
            checker.check(
                "R4",
                "v2-delete-quality-400",
                deleted.status_code == 400
                and (err.get("details") or {}).get("field") == "section",
                f"DELETE sections/quality/revisions -> {deleted.status_code}, "
                f"field={(err.get('details') or {}).get('field')!r}",
            )

            qrecheck = client.post(f"/api/v1/tasks/{task_id}/quality/recheck")
            err = qrecheck.json().get("error") or {}
            checker.check(
                "R4",
                "v2-quality-recheck-400",
                qrecheck.status_code == 400
                and err.get("code") == "VALIDATION_ERROR"
                and err.get("message") == SECTION_QUALITY_MSG,
                f"POST quality/recheck -> {qrecheck.status_code}, code={err.get('code')}, "
                f"message={err.get('message')!r}",
            )

            retried = client.post(
                f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "quality"}
            )
            err = retried.json().get("error") or {}
            checker.check(
                "R4",
                "v2-retry-from-quality-400",
                retried.status_code == 400
                and (err.get("details") or {}).get("field") == "from_stage"
                and err.get("message") == "不支持的起始段：quality",
                f"POST retry(from_stage=quality) -> {retried.status_code}, "
                f"field={(err.get('details') or {}).get('field')!r}, message={err.get('message')!r}"
                "（stages_for 版本化白名单自动拦截）",
            )

            # ---- E. 400 系列零写入：review 仍 current、checks 不变 ----
            after_400 = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            review_after = after_400.get("compliance_review") or {}
            checker.check(
                "R4",
                "v2-quality-requests-zero-write",
                review_after.get("state") == "current"
                and review_checks_summary(review_after) == review_checks_summary(review),
                f"quality 400 系列后 state={review_after.get('state')}，checks 不变="
                f"{review_checks_summary(review_after) == review_checks_summary(review)}",
            )

            # ---- F. 快照段集版本化：红黄处理 → recheck → versions 四新段导出 200 ----
            pending_left = settle_red_yellow_rows(client, task_id)
            checker.check(
                "R5",
                "v2-rows-pending-zero",
                pending_left == 0,
                f"红黄行全部已确认后 pending_count={pending_left}",
            )

            rechecked = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")
            checker.check(
                "C-V2-STAGES@1",
                "v2-recheck-ok",
                rechecked.status_code == 200,
                f"POST compliance/recheck -> {rechecked.status_code}（recheck 快照改用 v2 四新段）",
            )

            exp_versions = client.post(
                f"/api/v1/tasks/{task_id}/export",
                json={
                    "format": "md",
                    "versions": {"product": 1, "insight": 1, "listing": 1, "compliance": 1},
                },
            )
            ctype = exp_versions.headers.get("content-type", "")
            checker.check(
                "C-V2-STAGES@1",
                "v2-export-versions-ok",
                exp_versions.status_code == 200 and "markdown" in ctype,
                f"POST export(versions 四新段) -> {exp_versions.status_code}, content-type={ctype}"
                "（导出 effective=snapshot_sections_for(2) ↔ v2 快照两端一致）",
            )

            exp_cur = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})
            ctype = exp_cur.headers.get("content-type", "")
            checker.check(
                "R5",
                "v2-export-current-200",
                exp_cur.status_code == 200 and "markdown" in ctype,
                f"POST export（当前版）-> {exp_cur.status_code}, content-type={ctype}",
            )
        return checker.finish()
    finally:
        reset_repository()


if __name__ == "__main__":
    sys.exit(main())