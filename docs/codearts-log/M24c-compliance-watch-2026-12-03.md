# M24c 合规检查与 Skill 生命周期（compliance watch）交付日志

- 日期：2026-12-03
- 分支：`feat/m24c-compliance-watch`（worktree `m24c-wt`，基于 d5404fe）
- 设计依据：`.codeartsdoer/plans/m24c-compliance-watch/design.md`（§2.2 五合同 C-STORAGE@1 / C-WATCH-DOMAIN@1 / C-LIFECYCLE-DOMAIN@1 / C-API-WATCH@1 / C-API-LIFECYCLE@1，全部 READY）
- 验收判定：**`VERDICT: PASS`**（首轮 FAIL——default_fetch 元组错位缺陷 → T2 修复 + T5 补 2 个防回归用例 → 复验改判 PASS；证据链完整保留于 `verdict.md` 与 `acceptance_evidence.md` §1–§16）

## 一、目标与交付范围

为多平台合规监测（R1/R2/R3）与 Skill 生命周期管理（R4）交付全链路实现：

1. **存储层（T1）**：6 张新表（ComplianceScan / ComplianceChange / SkillUpdateCandidate / SkillLifecycle / SkillSourceSnapshot / SkillUpdateAudit，含 UniqueConstraint）+ 双仓储（Protocol/Memory/Sql）18 个新方法，list 类确定性排序，Memory/Sql 行为一致；
2. **合规扫描域层（T2）**：4 个官方公开 HTTPS 源配置（`COMPLIANCE_SOURCES`：eur-lex.europa.eu GPSR / fcc.gov / cnca.gov.cn / commission.europa.eu GPSR，字段 id/kind/title/url/market/skill_keywords）；`ScanManager`（start_scan 幂等 / _execute 状态机 / set_injectables / apply_updates）、`build_check_payload`（含 stale 投影）、`default_fetch`（复用 security_net.safe_fetch_page）、`default_extract`（LLM 提取注入点，不可用返回 None）与错误类族；
3. **Skill 生命周期域层（T3）**：`current_lifecycle`（读不写库，无行默认 enabled=True/revision=1）、`set_enabled`（归属校验/乐观锁/revision+1）、`runtime_skill_view`（过滤停用，运行时发现唯一权威入口）；manifest 条目补稳定 `id`（=技能目录名，`--check` 幂等语义保持）；
4. **API 层（T4）**：新增 6 路径（合规检查 4 端点 + Skill 生命周期 2 个 PATCH 端点），改造 GET /skills 与 GET/POST /imports 投影，openapi 重导出；
5. **测试（T5）**：2 个新测试文件 74 用例（含 2 个缺陷修复防回归用例后达 76）+ M17/M18 精确键集断言按新投影演进；抓取与 LLM 一律经 `set_injectables`/monkeypatch mock，全量测试不联网。

## 二、接口契约（6 新路径与既有投影改造）

新增 6 路径（完整形状以 `docs/api/openapi.json`（paths=77）为准）：

| 端点 | 行为 |
| --- | --- |
| `POST /api/v1/compliance/watch/scans` | 发起扫描，`202` + queued（幂等：进行中重复提交返回既有扫描）；admin-only |
| `GET /api/v1/compliance/watch/scans/{scan_id}` | 轮询扫描状态（queued→succeeded/failed），未知 id `404 SCAN_NOT_FOUND` |
| GET latest（watch 查询端点） | 最近一次扫描的 Check 投影（含 stale 投影） |
| POST apply（watch 应用端点） | 应用 ready 候选：成功返回 revision+1、重复提交幂等；409 四类冲突 / 404 两类 / 400 错误映射 |
| PATCH lifecycle（project Skill） | 管理员启用/停用项目 Skill：`401/403/404 隔离/409 乐观锁/400 VALIDATION_ERROR` |
| PATCH lifecycle（imports 副本） | 所有者启用/停用导入 Skill 副本：他人操作 `404` 隔离（不泄露存在性）、`409` 版本冲突 |

既有投影改造：

- `GET /api/v1/skills`：条目投影新增 `id` / `lifecycle` / `can_manage`（降级行为保持，停用条目仍在清单且 `enabled=false`）；
- `GET/POST /api/v1/imports`：items 与 POST 201 item 增加 `can_manage` 与 `lifecycle`；
- openapi：`python scripts/export_openapi.py` 重导出 `docs/api/openapi.json`，**paths 70 → 77**（新增 6 路径 + 补导出基线漂移的 M23 `admin/usage` 1 条——经核实该漂移非本次改动引入，系基线期既有路由未入 openapi，本次随导出补齐）。

## 三、实现要点（含红线）

- **抓取失败红线（R2，域层强制）**：失败源不写快照、不产生 change、warnings 非空且文案为 `fetch failed (official source unavailable)`，不得被记录为「确认无变化」；空正文防线（`_process_source` 对空正文 warning + 不写快照，不建伪基线）；源配置仅 HTTPS 且必须有 url；首扫建基线（changes 空数组、不调用 extractor）。
- **扫描内容比对**：快照基线 `content_hash = sha256(页面正文)`，二扫哈希变化才产生 change（含 HTTPS sources、market、effective_date），候选生成走 SkillUpdateCandidate（ready 状态、change_ids 非空）。
- **乐观锁**：`set_enabled` 带 expected_revision，冲突 `409`，成功 revision+1；项目 Skill 与导入副本 lifecycle 相互独立。
- **测试不联网（R5-09）**：watch 用例 autouse 夹具默认注入 `_deny_fetch`（未注入路径抛 RuntimeError 拒绝联网）；真实网络仅在 T7 验收的单次真实抓取中执行。

## 四、改动文件清单

| 文件 | 改动 |
| --- | --- |
| `backend/app/storage/models.py` | 6 个新表类（含 UniqueConstraint） |
| `backend/app/storage/repository.py` | Protocol/Memory/Sql 各新增 18 个方法 |
| `backend/app/compliance_sources.py` | 新文件：`COMPLIANCE_SOURCES` 4 个官方源 |
| `backend/app/domain/compliance_watch.py` | 新文件：ScanManager / build_check_payload / default_fetch / default_extract / 错误类族 |
| `backend/app/domain/skills_lifecycle.py` | 新文件：current_lifecycle / set_enabled / runtime_skill_view / 错误类 |
| `scripts/gen_skills_manifest.py` | 条目输出稳定 `id`（=技能目录名） |
| `backend/app/skills_manifest.json` | 重新生成（条目含 id） |
| `backend/app/api/v1/compliance_watch_v1.py` | 新文件：合规检查 4 端点 |
| `backend/app/api/v1/skill_lifecycle.py` | 新文件：2 个 PATCH 端点 |
| `backend/app/api/v1/skills.py` | 投影 +id/lifecycle/can_manage |
| `backend/app/api/v1/skill_imports.py` | +can_manage、items/POST 201 item 的 lifecycle |
| `backend/app/api/v1/__init__.py` | 注册两个新路由模块 |
| `docs/api/openapi.json` | 重导出（70 → 77 paths） |
| `backend/tests/api/test_v1_m24c_watch.py` | 新增 44 用例（含 2 个防回归用例） |
| `backend/tests/api/test_v1_m24c_lifecycle.py` | 新增 30 用例 |
| `backend/tests/api/test_v1_m17_skills.py`、`test_v1_m18_skill_imports.py` | 精确键集断言按新投影演进（语义不放松） |

## 五、测试计数（基线 / 新增 / 全量）

- **基线**：867（M23 后全量水位）；
- **新增**：74（watch 44 + lifecycle 30，定向收集统计与 junitxml 一致）≥ 要求 35；修复轮 T5 追加 2 个 default_fetch 防回归用例后为 **76**；
- **首轮全量**：**941 = 867 + 74**，0 failures / 0 errors / 0 skipped，200.159s，EXIT=0（junitxml 权威）；
- **复验全量**：**943 = 867 + 76**，0 failures / 0 skipped，200.972s，EXIT=0——计数数学自洽；
- 定向执行（watch + lifecycle 两文件）74 用例 7.920s 全绿；覆盖权限四态、POST 幂等、轮询终态、apply 七类错误映射、抓取失败红线、stale 投影、跨账号隔离、runtime 排除与恢复。

## 六、验收记录（真实执行，含首轮 FAIL 发现与修复证据链）

### 6.1 编译门与结构合同检查

- `build.sh`：15/15 write_set 文件 py_compile OK，`BUILD: SUCCESS`（首轮与复验轮均通过）；
- `contract_checks.sh`：**40 PASS**（C-STORAGE 8 项 / C-WATCH-DOMAIN 10 项 / C-LIFECYCLE-DOMAIN 5 项 / C-API-LIFECYCLE 6 项 / C-API-WATCH 8 项 / R5 弱信号 3 项，含五新模块导入冒烟 + `from app.main import app` 完整路由链 SMOKE-OK）+ **3 个脚本误报**；
- 3 个误报经定向复核确认实际达标（false positive 处置）：R5-01 尾随空格致 `paths==77` 比较失败（独立重跑 `paths 数 = 77 / missing = OK / admin/usage in paths = True`）；R5-02 前导空格致「缺少新路径」误报（实际六新路径全在）；R5-04 `grep -c "::"` 对 pytest 9.2.0 收集输出计数得 0（实际 44+30=74）。复验轮三处输出与首轮逐字一致，不重复调查。

### 6.2 演示链路八步（独立进程真实 HTTP，非 pytest 夹具；抓取/提取注入进程内 mock）

复验轮（scan-f527d83fafb44a5b）逐步断言全过，`DEMO-OK / DEMO_EXIT=0`：

```
STEP 0 admin 登录: 200
STEP 1 POST scans → 202 queued，checked_at=None
STEP 2 轮询 → succeeded 首扫建基线（changes:0 skills:0 warnings:[]，checked_at 2026-12-03T09:42:34Z）
STEP 3 源正文变化二扫 → changes:1 skills:1（change: requirement | GPSR (EU) 2023/988 | EU | effective_date 2026-12-15 |
        sources: [eur-lex HTTPS]；candidate: translate-materials | revision:1 | ready | change_ids 非空）
STEP 4 POST apply → 200 revision 1→2，重复提交幂等 200
STEP 5 PATCH lifecycle 停用 → 200 enabled=false，revision 2→3
STEP 6 GET /skills → total:8，停用条目仍在清单且 enabled=false，can_manage=True
STEP 7 runtime_skill_view → 停用 Skill 被运行时排除 True；重新启用（revision 3→4）后 runtime 恢复 True
```

### 6.3 真实抓取（R5-08，唯一联网演示，默认实现无注入）与首轮缺陷修复回归

**复验轮逐源直连（2/4 成功）**：

```
FETCH-OK   gpsr-eur-lex | text_bytes=0     | content_type=text/html（空正文）
FETCH-FAIL fcc-equipment-authorization | UnsafePageError: 页面返回异常状态 403
FETCH-OK   cnca-ccc      | text_bytes=32254 | content_type=text/html | text_head='<!DOCTYPE html>...'
FETCH-FAIL gpsr-commission | UnsafePageError: 页面返回异常状态 429
```

完整 ScanManager 真实运行（scan-a0dd3793814b4220）：queued → succeeded，checked_at=2026-12-03T09:42:52Z，warnings 3 条如实记录（eur-lex 空正文 / fcc 403 / commission 429 均 `fetch failed (official source unavailable)`），未产生 change、未写失败源快照、未被记为「确认无变化」——红线在真实网络下保持。

**快照基线哈希核验（首轮 FAIL 缺陷回归确认的核心证据）**：

```
SNAPSHOT https://www.cnca.gov.cn/ | content_hash==sha256(正文): True | 正文非URL形态: True
         | body_bytes=32254 | stored_hash_head=767048e54fdfa982
SNAPSHOT-MISSING eur-lex（空正文被红线正确拦截，不建伪基线）
```

### 6.4 首轮 FAIL：default_fetch 元组错位（发现 → 修复 → 防回归 → 复验）

- **缺陷（首轮唯一 FAIL 项，C-WATCH-DOMAIN@1 / WD-07 FetchFn 契约语义）**：`default_fetch` 直接透传 `safe_fetch_page` 返回值 `(最终 URL, HTML 文本)`，而合同要求 `(text, content_type)`——`_process_source` 的 `text` 实为恒定 URL：sha256 基线哈希的是 URL 而非页面正文，任何内容变化永远判「无变化」，R2 在默认真实实现下失效；空正文防线对 URL 恒为假。
- **证据链（4 处）**：`backend/app/security_net.py:241-242` docstring「返回 (最终 URL, HTML 文本)」；`compliance_watch.py:69-77` 旧实现仅 `return safe_fetch_page(url)`；`:372,379` 哈希与 extractor 均消费该 text；运行实证 cnca 源 `bytes=24`（`https://www.cnca.gov.cn/` 恰 24 字符）而 content_type 位为 40KB 整页 HTML。T5 全 mock 测试（按合同形状 mock）无法暴露，**唯真实抓取暴露**。
- **修复（T2）**：`compliance_watch.py:69-81` 改为解构适配 `_final_url, text = safe_fetch_page(url); return text, "text/html"`，docstring 明确适配语义。
- **防回归（T5，`test_v1_m24c_watch.py:791-850` 回归区 2 用例）**：`test_domain_default_fetch_returns_body_as_text_position`（形状断言：text 位 == html_body 且 != final_url）；`test_second_scan_different_body_produces_change_via_default_fetch`（端到端：不注入 fetcher 走真实 default_fetch 链路、monkeypatch safe_fetch_page 离线可控，首扫 content_hash == sha256(正文)，二扫正文变化 → 1 条 change）。
- **复验**：cnca 唯一正文非空成功源 `content_hash == sha256(正文)` 成立、正文 32254 字节非 URL 形态——首轮 URL 哈希伪基线缺陷确认消除；eur-lex 首轮曾因该 bug 以 68 字节 URL 建伪基线，修复后其真实返回为空正文、被空正文防线按红线拦截（SNAPSHOT-MISSING），行为优于首轮。全量 943 全绿含 2 个新防回归用例。

## 七、范围与已知局限（诚实说明）

1. **运行时排除语义在发现层**：运行时无 Skill 内容注入执行路径，「运行时排除」以 domain 发现层 `runtime_skill_view` + 测试锁定（design.md §2.1 已声明；演示链路 STEP 7 已验证）。
2. **真实抓取为单次运行**：eur-lex 空正文（红线拦截）、fcc 403、commission 429（反爬），cnca 成功；`default_extract` 的 LLM 可用性未在真实网络下验证——本次成功源均为首扫建基线，按合同首扫不调用 extractor。
3. **审计表为设计补充**：SkillUpdateAudit 表随 T1 交付，属设计补充内容，当前无独立执行路径证据。
4. **ruff 未执行**：本轮静态检查仅 py_compile 编译门，ruff lint 未纳入验证脚本。
5. **脚本误报已处置**：`contract_checks.sh` 3 处误报（空格截取 / grep 计数方式）经定向复核确认实际达标，按 false positive 丢弃；复验脚本末行 `HASH-BASELINE-FAIL` 打印为脚本自身判定设计误报（把空正文源也计入快照核验集合），以逐源核验证据行（cnca True/True）为准。
6. 首轮验证结论 `VERDICT: FAIL` 及其证据、修复记录全部保留（不删除），本文档第六节即为完整证据链。

## 八、状态

- 代码、测试（全量 943 全绿 = 基线 867 + 新增 76）、openapi（paths 77）、验收判定（`VERDICT: PASS`）、本日志均已就绪；真实抓取 2/4 官方源成功且 cnca 基线为正文哈希、失败源如实 warnings；
- **未 commit**，停等人工确认。

## 证据来源

- `.codeartsdoer/plans/m24c-compliance-watch/verify/verdict.md`（最终 VERDICT: PASS + 首轮 FAIL 记录与修复链）
- `.codeartsdoer/plans/m24c-compliance-watch/verify/acceptance_evidence.md`（§1–§10 首轮证据 + §11–§16 修复复验证据）