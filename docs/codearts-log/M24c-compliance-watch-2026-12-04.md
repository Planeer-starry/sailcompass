# M24c 新基线重建：合规检查与 Skill 生命周期（compliance watch）重建交付日志

- 日期：2026-12-04
- 分支：`feat/m24c-compliance-watch` @ `65a9db8`（= 新基线 a5ce9d9 + 旧交付 cherry-pick；重建过程记录：`.codeartsdoer/plans/m24c-compliance-watch/rebase-2026-12-04.md`）
- 设计依据：`.codeartsdoer/plans/m24c-compliance-watch/design.md`（§2.2 五合同 C-STORAGE@1 / C-WATCH-DOMAIN@1 / C-LIFECYCLE-DOMAIN@1 / C-API-WATCH@1 / C-API-LIFECYCLE@1，全部 READY，代码零改动沿用）
- 验收判定：**`VERDICT: PASS`**（隔离 worktree 独立验收，证据：`verify/rebase_acceptance_evidence.md`）

## 一、重建背景与交付范围

M24c 全部交付已在旧基线（d5404fe / 867 passed）完成并通过验收（2026-12-03 日志为旧基线交付记录，保留不动）。按用户指令在最新 baseline `origin/feat/v6-baseline`（a5ce9d9 / 1018 passed）上重建同名分支：

1. 旧交付（m24c-wt 未提交工作区）先保全为提交 `44582c9`（27 文件 +4878 行，排除 .resultverify）；
2. 新分支自 a5ce9d9 建立，`git cherry-pick 44582c9`；
3. 零代码适配直接全绿（13:18 主工作区首验 1094 passed——测试进程 import 先于并行 warehouse 改动写入，结论有效；T9 于隔离 worktree 独立复验确认）。

本日志为**重建交付记录**：实现与合同语义与 12-03 交付一致（实现细节见旧日志 §一~§四，不再重复），以下记录重建特有事实与新基线验收。

## 二、cherry-pick 冲突解决（2 文件）

| 文件 | 冲突类型 | 处置 |
| --- | --- | --- |
| `backend/app/storage/repository.py` | 两处均为「双方各自新增」 | **保留双方**：M25 侧 AdminOpError / DAY_SECONDS 常量 / _derive_membership_status / audit_events 字段 + M24c 侧 DuplicateComplianceRecordError / SkillImportNotFoundError / 6 个 compliance 字典；py_compile 验证通过 |
| `docs/api/openapi.json` | 双方改动 | 不手工合并：恢复基线版后 add，收尾 cherry-pick 为 `65a9db8`，再重导出（见 §三） |

## 三、openapi 80 → 86

- commit `65a9db8` 内 docs/api/openapi.json 为基线版 paths=80（重导出在收尾 cherry-pick 之后执行，当时为 staged 未 commit，未进 commit）；
- T9 验收确认：重导出可从 commit 原状确定性复现（隔离 worktree 内 `python scripts/export_openapi.py`），paths **80 → 86** = 基线 80 + M24c 六新路径（`/api/v1/compliance/watch`、`/api/v1/compliance/watch/scans`、`/api/v1/compliance/watch/scans/{scan_id}`、`/api/v1/compliance/watch/scans/{scan_id}/apply`、`/api/v1/skills/imports/{import_id}/lifecycle`、`/api/v1/skills/project/{skill_id}/lifecycle`），missing=OK 断言通过；
- 水位说明：旧日志「70→77」为旧基线（d5404fe）水位；新基线（a5ce9d9）起点已是 80（M25/M26/M27/M28 演进含 M23 admin/usage 等），故本次重建水位为 80→86。

## 四、新基线验收记录（真实执行，隔离 worktree m24c-verify-wt @ 65a9db8）

### 4.1 全量 pytest

```
PYTEST_EXIT=0
junitxml 权威统计：{'tests': '1094', 'errors': '0', 'failures': '0', 'skipped': '0', 'time': '226.455'}
```

**1094 = 1018（新基线 a5ce9d9）+ 76（M24c 用例：watch 44 + lifecycle 30 + 2 个 default_fetch 防回归）**，计数数学自洽，0 failures / 0 errors / 0 skipped，全绿。

### 4.2 演示链八步（独立进程真实 HTTP，非 pytest 夹具；抓取/提取注入 mock，不联网）

```
STEP 0 admin 登录: 200
STEP 1 POST scans → 202 queued，checked_at=None（scan-0c10bff0898241fc）
STEP 2 轮询 → succeeded 首扫建基线（changes:0 skills:0 warnings:[]，checked_at 2026-12-04T05:29:25Z）
STEP 3 源正文变化二扫 → changes:1 skills:1（change: requirement | GPSR (EU) 2023/988 - annex updated |
        EU | effective_date 2026-12-15 | sources: [eur-lex HTTPS]；
        candidate: translate-materials | revision:1 | ready | change_ids 非空）
STEP 4 POST apply → 200 revision 1→2（'applied'），重复提交幂等 200
STEP 5 PATCH lifecycle 停用 → 200 enabled=false，revision 2→3
STEP 6 GET /skills → total:8，停用条目仍在清单且 enabled=false，can_manage=True
STEP 7 runtime_skill_view → 停用 Skill 被运行时排除 True；重新启用（revision 3→4）后 runtime 恢复 True
DEMO-OK | DEMO_EXIT=0
```

### 4.3 真实抓取（唯一联网演示，默认实现无注入）

```
FETCH-OK   gpsr-eur-lex | text_bytes=721549 | content_type=text/html（完整页面）
FETCH-FAIL fcc-equipment-authorization | UnsafePageError: 页面返回异常状态 403
FETCH-OK   cnca-ccc      | text_bytes=39028  | content_type=text/html | text_head='<!DOCTYPE html>...'
FETCH-FAIL gpsr-commission | UnsafePageError: 页面返回异常状态 429
成功源数 = 2 / 4
```

完整 ScanManager 真实运行（scan-bbfe8c1786034355）：queued → succeeded，warnings 2 条如实记录（fcc 403 / commission 429 均 `fetch failed (official source unavailable)`），未产生 change、未写失败源快照、未被记为「确认无变化」——红线在真实网络下保持。

快照基线核验：cnca `content_hash==sha256(正文): True`、正文非 URL 形态（旧 default_fetch 元组错位缺陷在新基线无回归）；eur-lex 跨两次抓取的哈希比对不匹配，经定向调查确认为页面内嵌随机 `_csrf` 令牌导致内容漂移（两次直连差异位置 139160 即 `_csrf` 值，len 差 0），非缺陷。

与旧基线真实抓取（12-03）相比的环境演进：eur-lex 从空正文（0 字节，被空正文防线拦截）变为 721549 字节完整页面成功；cnca 正文 32254 → 39028 字节。

## 五、红线沿用声明

代码零改动、行为沿用 12-03 交付并在新基线复验（证据：rebase_acceptance_evidence.md）：

1. **抓取失败红线（R2，域层强制）**：失败源不写快照、不产生 change、warnings 非空且文案为 `fetch failed (official source unavailable)`，不得被记录为「确认无变化」——§4.3 真实网络下动态复验通过；
2. **快照基线为正文哈希**：`content_hash = sha256(页面正文)`（旧首轮 FAIL 缺陷的 2 个防回归用例保留在 76 用例中并全绿）；
3. **乐观锁**：`set_enabled` 带 expected_revision，冲突 409，成功 revision+1；项目 Skill 与导入副本 lifecycle 独立（UniqueConstraint(skill_id, scope)）；
4. **测试不联网（R5-09）**：watch 用例 autouse 夹具默认注入 `_deny_fetch`；真实网络仅 T9 单次真实抓取执行。

## 六、范围与已知局限（诚实说明）

1. **运行时排除语义在发现层**：当前系统无 Skill 内容注入执行路径，「运行时排除」以 domain 发现层 `runtime_skill_view` + 测试锁定——沿用 12-03 声明（演示链 STEP 7 复验）；
2. **审计表（SkillUpdateAudit）为设计补充**，无独立执行路径证据——沿用 12-03 声明；
3. **ruff 未执行**，静态检查仍以 py_compile 编译门为限——沿用 12-03 声明；
4. **真实抓取为单次运行**：fcc 403 / commission 429（反爬）持续存在；eur-lex 页面内嵌随机 `_csrf` 令牌，任何两次抓取正文哈希必不同（对哈希变化检测而言 eur-lex 后续每扫均会判「有变化」并走 extractor，比对层如需演进应关注该动态性；本次为首扫建基线，不受影响）；default_extract 的 LLM 可用性未在真实网络下验证（本次成功源均为首扫建基线，按合同首扫不调用 extractor）；
5. **工作区状态**：openapi.json 重导出与并行 warehouse 未提交改动共存于主工作区，均为未 commit 状态（openapi.json staged）；验收执行于临时 worktree m24c-verify-wt（65a9db8），用毕已删除；主工作区并行改动全程未触碰、未 stage、未 stash、未还原。

## 七、状态

- 重建（cherry-pick 收尾 `65a9db8`）、全量测试（1094 = 1018 + 76 全绿）、openapi（重导出 80→86）、隔离验收（**VERDICT: PASS**）、本日志均已就绪；
- **未 commit**，停等人工确认。

## 证据来源

- `.codeartsdoer/plans/m24c-compliance-watch/rebase-2026-12-04.md`（重建过程：保全提交、冲突解决、重导出、主工作区首验）
- `.codeartsdoer/plans/m24c-compliance-watch/verify/rebase_acceptance_evidence.md`（T9 隔离 worktree 独立验收证据 + VERDICT）
- `docs/codearts-log/M24c-compliance-watch-2026-12-03.md`（旧基线交付日志：实现细节与合同语义沿用，保留不动）