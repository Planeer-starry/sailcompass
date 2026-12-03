"""验收脚本：演示模式 v2 全流程 compliance_review state 链（R2/R3/R4/R5 / design.md §1）。

真实执行路径（fastapi.testclient 进程内，复用 tests/conftest.py 隔离）：
- pending 前态：仓储直接建 v2 任务（不跑流水线，review 列空默认）→ 详情返回
  {"state": "pending", "checks": {}} → 导出 422 COMPLIANCE_REVIEW_PENDING
- 主链：POST /api/v1/tasks（X-Force-Mode: demo）→ 后台演示五段流水线 → done 后
  review 为 current（demo 规则：product=pass / insight=manual_review /
  listing=manual_review、summary 非空、version=各段当前版本=1）
- 改写 listing → stale（checks 保留）→ 导出 422 COMPLIANCE_REVIEW_STALE
  （此时红黄行仍待处理，错误码可证明 review 门槛先于红黄门槛）
- recheck → 200 {rows, preserved} → current（listing.checks.version=改写后当前版）
- 处理红黄行 → 导出 200
- 改写 product（WRITABLE_SECTIONS 放开）→ stale；再改写 insight → 幂等仍 stale

用法：python demo_v2_review_flow.py（任意工作目录；判定行 CHECK ... PASS/FAIL 供解析）。
"""
from __future__ import annotations

import sys

from _common import (
    CREATE_BODY,
    DEMO_CHECK_STATUS,
    DEMO_HEADERS,
    REVIEW_SECTIONS,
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

LISTING_REWRITE = (
    "## 中文上架文案\n"
    "\n"
    "### 标题\n"
    "316 不锈钢保温杯 500ml｜长效保温 12 小时｜家居通勤适用\n"
    "\n"
    "### 五点描述\n"
    "- 316 不锈钢内胆，保温 12 小时，以实测说明为准。\n"
    "- 500ml 容量，参数以详情页标注为准。\n"
    "- 杯盖密封设计，适合日常通勤与户外场景。\n"
    "- 宽口径杯身，清洗便利。\n"
    "- 按平台规则写清发货、退换与响应时间。\n"
    "\n"
    "### 详情描述\n"
    "适合美国市场对保温时长有明确需求的买家。参数、材质与容量以实际产品为准，"
    "未确认的信息标注待确认，不添加无依据的认证与数字。\n"
    "\n"
    "### 后台关键词\n"
    "保温杯、316 不锈钢、500ml、家居生活、美国市场\n"
)

PRODUCT_REWRITE = (
    "## 产品定位\n"
    "- 产品名称：316 不锈钢保温杯。\n"
    "- 品类：家居生活。\n"
    "- 目标市场：美国。\n"
    "\n"
    "## 已确认规格\n"
    "- 规格/参数：500ml。\n"
    "\n"
    "## 可支持卖点\n"
    "- 保温 12 小时（来自你提供的卖点）。\n"
    "- 316 不锈钢内胆（来自你提供的卖点）。\n"
    "\n"
    "## 待确认项\n"
    "- 认证与检测报告：待确认。\n"
)

INSIGHT_REWRITE = (
    "## 目标市场判断\n"
    "- 目标市场：美国，竞争激烈、平台规则成熟。\n"
    "- 目标平台：按平台定价参考组织文案。\n"
    "\n"
    "## 目标人群与场景\n"
    "- 优先人群：对保温时长有明确需求的通勤买家。\n"
    "\n"
    "## 风险提示\n"
    "- 认证要求按品类与市场确认，不凭经验写「已通过」。\n"
)


def main() -> int:
    checker = Checker("demo-v2-review-flow")
    set_repository(MemoryRepository())
    try:
        repo = get_repository()

        # ---- A. pending 前态：v2 任务创建且尚未核验（review 列空默认） ----
        seed_id = repo.create_task(owner_id="")
        repo.update_task(seed_id, info=dict(CREATE_BODY))
        with TestClient(app, headers=DEMO_HEADERS) as client:
            seed = client.get(f"/api/v1/tasks/{seed_id}").json().get("task") or {}
            seed_review = seed.get("compliance_review")
            checker.check(
                "C-REVIEW-STORE@1",
                "pending-default",
                isinstance(seed_review, dict)
                and seed_review.get("state") == "pending"
                and seed_review.get("checks") == {},
                f"未核验 v2 任务详情 compliance_review={seed_review}",
            )

            exp = client.post(f"/api/v1/tasks/{seed_id}/export", json={"format": "md"})
            err = exp.json().get("error") or {}
            checker.check(
                "C-REVIEW-API@1",
                "export-pending-422",
                exp.status_code == 422
                and err.get("code") == "COMPLIANCE_REVIEW_PENDING"
                and err.get("message") == "等待合规检测完成对前三步的核验",
                f"POST export（pending）-> {exp.status_code}, code={err.get('code')}, "
                f"message={err.get('message')!r}",
            )

            # ---- B. 主链创建：demo 五段流水线 → done 后 review=current ----
            created = client.post("/api/v1/tasks", json=CREATE_BODY)
            brief = created.json().get("task") or {}
            task_id = brief.get("id", "")
            checker.check(
                "C-REVIEW-GEN@1",
                "create-v2-done",
                created.status_code == 200 and brief.get("workflow_version") == 2,
                f"POST /api/v1/tasks -> {created.status_code}, "
                f"workflow_version={brief.get('workflow_version')}",
            )
            if not task_id:
                checker.check("R2", "flow-aborted", False, "创建失败，后续检查跳过")
                return checker.finish()

            detail = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            review = detail.get("compliance_review") or {}
            checks = review.get("checks") or {}
            checker.check(
                "C-REVIEW-GEN@1",
                "review-current-after-done",
                detail.get("status") == "done" and review.get("state") == "current",
                f"status={detail.get('status')} state={review.get('state')}",
            )

            statuses = {
                name: (checks.get(name) or {}).get("status") for name in REVIEW_SECTIONS
            }
            summaries_ok = all(
                bool(str((checks.get(name) or {}).get("summary") or "").strip())
                for name in REVIEW_SECTIONS
            )
            checker.check(
                "R2",
                "checks-demo-structure",
                statuses == DEMO_CHECK_STATUS and summaries_ok,
                f"三段 status={statuses} summary 全部非空={summaries_ok}",
            )

            versions_ok = all(
                (checks.get(name) or {}).get("version") == 1 for name in REVIEW_SECTIONS
            )
            checker.check(
                "R2",
                "checks-version-initial",
                versions_ok,
                f"三段 version={[checks.get(n, {}).get('version') for n in REVIEW_SECTIONS]}（demo 初次均=1）",
            )

            # ---- C. 改写 listing → stale，checks 保留 ----
            revised = client.patch(
                f"/api/v1/tasks/{task_id}/sections/listing",
                json={"content": LISTING_REWRITE},
            )
            checker.check(
                "C-REVIEW-STALE@1",
                "revise-listing-ok",
                revised.status_code == 200,
                f"PATCH sections/listing -> {revised.status_code}",
            )
            after_revise = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            review_stale = after_revise.get("compliance_review") or {}
            checker.check(
                "C-REVIEW-STALE@1",
                "stale-after-revise",
                review_stale.get("state") == "stale",
                f"改写 listing 后 state={review_stale.get('state')}",
            )
            checker.check(
                "R3",
                "checks-preserved-on-stale",
                review_checks_summary(review_stale) == review_checks_summary(review),
                f"checks 保留原值={review_checks_summary(review_stale) == review_checks_summary(review)}",
            )

            # ---- D. 导出 stale 422（红黄行仍待处理 → 同时证明 review 门槛先行） ----
            exp_stale = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})
            err_stale = exp_stale.json().get("error") or {}
            checker.check(
                "C-REVIEW-API@1",
                "export-stale-422",
                exp_stale.status_code == 422
                and err_stale.get("code") == "COMPLIANCE_REVIEW_STALE"
                and err_stale.get("message") == "前三步内容已更新，请重新核验后导出",
                f"POST export（stale）-> {exp_stale.status_code}, code={err_stale.get('code')}, "
                f"message={err_stale.get('message')!r}",
            )
            checker.check(
                "R5",
                "review-gate-before-red-yellow",
                err_stale.get("code") == "COMPLIANCE_REVIEW_STALE",
                "红黄行仍待处理时错误码仍为 REVIEW_STALE（review 门槛先于红黄门槛）",
            )

            # ---- E. recheck → current，listing version=改写后当前版 ----
            recheck = client.post(f"/api/v1/tasks/{task_id}/compliance/recheck")
            recheck_body = recheck.json() or {}
            checker.check(
                "C-REVIEW-RECHECK@1",
                "recheck-ok",
                recheck.status_code == 200,
                f"POST compliance/recheck -> {recheck.status_code}",
            )
            checker.check(
                "R4",
                "recheck-response-shape",
                isinstance(recheck_body.get("rows"), list) and "preserved" in recheck_body,
                f"响应键={sorted(recheck_body.keys())}（须保持 rows/preserved 形状）",
            )
            after_recheck = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            review_cur = after_recheck.get("compliance_review") or {}
            checker.check(
                "C-REVIEW-RECHECK@1",
                "current-after-recheck",
                review_cur.get("state") == "current",
                f"recheck 后 state={review_cur.get('state')}",
            )
            listing_ver = client.get(
                f"/api/v1/tasks/{task_id}/sections/listing/revisions"
            ).json()
            cur_ver = listing_ver.get("current_version")
            check_ver = ((review_cur.get("checks") or {}).get("listing") or {}).get("version")
            checker.check(
                "C-REVIEW-RECHECK@1",
                "checks-version-v-after",
                check_ver == cur_ver and cur_ver >= 2,
                f"listing.checks.version={check_ver} == 段当前版本 {cur_ver}（v_after 语义）",
            )

            # ---- F. 处理红黄行 → 导出 200 ----
            pending_left = settle_red_yellow_rows(client, task_id)
            checker.check(
                "R5",
                "rows-pending-zero",
                pending_left == 0,
                f"红黄行全部已确认后 pending_count={pending_left}",
            )
            exp_ok = client.post(f"/api/v1/tasks/{task_id}/export", json={"format": "md"})
            ctype = exp_ok.headers.get("content-type", "")
            checker.check(
                "R5",
                "export-current-200",
                exp_ok.status_code == 200 and "markdown" in ctype,
                f"POST export（current）-> {exp_ok.status_code}, content-type={ctype}",
            )

            # ---- G. product 改写放开 → 也置 stale ----
            rev_p = client.patch(
                f"/api/v1/tasks/{task_id}/sections/product",
                json={"content": PRODUCT_REWRITE},
            )
            checker.check(
                "C-REVIEW-STALE@1",
                "product-writable",
                rev_p.status_code == 200,
                f"PATCH sections/product -> {rev_p.status_code}（WRITABLE_SECTIONS 含 product）",
            )
            after_product = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            review_p = after_product.get("compliance_review") or {}
            checker.check(
                "R3",
                "stale-after-product",
                review_p.get("state") == "stale",
                f"改写 product 后 state={review_p.get('state')}",
            )

            # ---- H. stale 幂等：再改写 insight 不降级、checks 不重复写 ----
            checks_before_idem = review_checks_summary(review_p)
            client.patch(
                f"/api/v1/tasks/{task_id}/sections/insight",
                json={"content": INSIGHT_REWRITE},
            )
            after_insight = client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}
            review_i = after_insight.get("compliance_review") or {}
            checker.check(
                "R3",
                "stale-idempotent",
                review_i.get("state") == "stale"
                and review_checks_summary(review_i) == checks_before_idem,
                f"再改写 insight 后 state={review_i.get('state')}，checks 不变="
                f"{review_checks_summary(review_i) == checks_before_idem}",
            )
        return checker.finish()
    finally:
        reset_repository()


if __name__ == "__main__":
    sys.exit(main())