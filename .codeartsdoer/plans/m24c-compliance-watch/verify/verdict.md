# M24c 验收判定（verdict.md）——最终版（修复后复验）

- 执行者：T7 verification-execution
- 日期：2026-12-03（首轮验证 + 修复后复验同日）
- 场景：new-feature（`.resultverify/verification_scenario.json`）
- 可行性：env_check.json `dynamic_verification_feasibility = "full"`（全量 pytest / 演示链路 / 真实抓取均动态执行）
- 版本历史：首轮 `VERDICT: FAIL`（default_fetch 元组错位，见下「首轮 FAIL 记录」）→ T2 修复 + T5 补 2 个回归用例 → 本轮复验改判 **PASS**

```
VERDICT: PASS
Build: SUCCESS (bash .codeartsdoer/plans/m24c-compliance-watch/verify/build.sh，py_compile 15/15 OK)
Checks: 51 passed, 0 failed（contract_checks.sh 40 PASS + 3 个首轮已确认的脚本误报按 false positive 丢弃；动态验收 8 项全过，含缺陷修复回归确认）
```

## 首轮 FAIL 记录（保留，不删除）

- **C-WATCH-DOMAIN@1 / WD-07-default-fetch-uses-safe-fetch（FetchFn 契约语义）**：首轮发现 `default_fetch` 直接透传 `safe_fetch_page` 返回值 `(最终 URL, HTML 文本)`（合同要求 `(text, content_type)`），导致 `_process_source` 的 `text` 实为恒定 URL：sha256 快照基线错误（哈希对象是 URL 而非页面正文），真实扫描内容变化永远检测不到，R2 在默认真实实现下失效。真实抓取实证：cnca 源 `bytes=24`（`https://www.cnca.gov.cn/` 恰 24 字符）且 content_type 位为整页 HTML（backend/app/domain/compliance_watch.py:69-77 旧实现直接 `return safe_fetch_page(url)`；backend/app/security_net.py:242 docstring「返回 (最终 URL, HTML 文本)」）。T5 全 mock 测试掩盖此缺陷，唯真实抓取暴露。

## 修复与防回归（T2/T5，本轮核实）

1. **T2 修复**（backend/app/domain/compliance_watch.py:69-81）：`_final_url, text = safe_fetch_page(url); return text, "text/html"`——按合同形状解构适配，docstring 明确说明适配语义。
2. **T5 防回归**（backend/tests/api/test_v1_m24c_watch.py:791-850 回归区，2 个用例）：
   - `test_domain_default_fetch_returns_body_as_text_position`（:797）：形状断言——mock safe_fetch_page 返回 `(final_url, html_body)`，断言 `default_fetch` 返回的 text 位 == html_body 且 != final_url；
   - `test_second_scan_different_body_produces_change_via_default_fetch`（:812）：端到端——不注入 fetcher（走真实 default_fetch 链路）、monkeypatch safe_fetch_page 离线可控，首扫 content_hash == sha256(正文)，二扫正文变化 → 1 条 change。

## 本轮复验结果（全部动态执行）

| 检查项 | 结果 | 说明 |
| --- | --- | --- |
| 编译门 build.sh | 15/15 COMPILE OK，`BUILD: SUCCESS` | T1–T5 write_set 全量 py_compile |
| contract_checks.sh | 40 PASS / 3 脚本误报（首轮已确认 false positive，与首轮输出逐字一致） | 误报调查见 acceptance_evidence.md §3，本轮不再重复 |
| 全量 pytest | **943 tests / 0 failures / 0 skipped**（junitxml 权威，200.97s，EXIT=0） | 943 = baseline 867 + 新增 76（74 + 2 个回归用例），与预期一致 |
| 演示链路 | DEMO-OK（8 步全过） | 202/轮询/建基线/changes/apply+1/停用/清单/runtime 排除恢复 |
| 真实抓取 | **缺陷修复回归确认通过**：cnca 成功源基线为正文哈希 | 详见下「真实抓取复验」 |
| 移交提示 | docs/codearts-log/M24c-compliance-watch-2026-12-03.md 不存在 | R5-07 为 T8 职责，移交提示，不计 FAIL |

## 真实抓取复验（缺陷修复生效的核心证据）

逐源 default_fetch 直连（修复后，无注入）：

```
FETCH-OK   gpsr-eur-lex | text_bytes=0     | content_type=text/html（空正文）
FETCH-FAIL fcc-equipment-authorization | UnsafePageError: 页面返回异常状态 403
FETCH-OK   cnca-ccc      | text_bytes=32254 | content_type=text/html | text_head='<!DOCTYPE html>...'
FETCH-FAIL gpsr-commission | UnsafePageError: 页面返回异常状态 429
成功源数 = 2 / 4
```

真实 ScanManager 完整运行（scan-a0dd3793814b4220）：succeeded，checked_at=2026-12-03T09:42:52Z，warnings 3 条如实记录（eur-lex 空正文 / fcc 403 / commission 429 均 `fetch failed (official source unavailable)`），未被记为「确认无变化」，未写失败源快照。

**快照基线哈希核验（首轮 FAIL 缺陷回归确认）**：

```
SNAPSHOT https://www.cnca.gov.cn/ | content_hash==sha256(正文): True | 正文非URL形态: True
         | body_bytes=32254 | stored_hash_head=767048e54fdfa982
SNAPSHOT-MISSING eur-lex（空正文被红线正确拦截，不建伪基线——修复后行为优于首轮）
```

- cnca（唯一正文非空成功源）：`content_hash == sha256(正文)` 成立、正文 32254 字节非 URL 形态——**首轮 URL 哈希伪基线缺陷确认消除**；
- eur-lex 首轮因 bug 以 68 字节 URL 建了伪基线；修复后其真实返回为空正文，被 `_process_source` 空正文防线（:375）按红线拦截（warning + 不写快照），行为正确；
- fcc 403 / commission 429 仍如实 warnings（红线保持）；
- 复验脚本首轮打印的 `HASH-BASELINE-FAIL` 为脚本自身判定设计误报（把空正文源也计入快照核验），以逐源核验证据行（cnca True/True）为准，不构成缺陷。

## 判定依据

1. 编译门通过；结构合同 40 项全过（3 个脚本误报已按 false positive 处置）；
2. 全量 943 全绿且计数自洽（867 + 76）；
3. R5 全部验收标准达标：openapi paths=77（6 新路径 + admin/usage 补导出）、新增 ≥35 用例（实际 76）、测试全 mock 不联网、演示链路全过、真实抓取 ≥1 官方源（cnca 成功）且基线为正文哈希、抓不到的源如实 warnings；
4. 首轮唯一 FAIL 缺陷已修复且经 2 个防回归用例 + 真实抓取回归双重确认。

## 局限如实说明（移交 T8 日志）

- 运行时无 Skill 内容注入执行路径，「运行时排除」语义以 domain 发现层 `runtime_skill_view` + 测试锁定（design.md §2.1 已声明，演示链路 STEP 7 已验证）。
- 真实抓取为单次运行：eur-lex 空正文（红线拦截）、fcc 403、commission 429（反爬），cnca 成功；`default_extract` 的 LLM 可用性未在真实网络下验证（本次成功源均为首扫建基线，按合同首扫不调用 extractor）。
- ruff 本轮未执行；审计表为设计补充；未 commit，停等确认。

详细执行证据见同目录 `acceptance_evidence.md`（§1–§10 首轮证据 + §11–§16 修复复验证据）。