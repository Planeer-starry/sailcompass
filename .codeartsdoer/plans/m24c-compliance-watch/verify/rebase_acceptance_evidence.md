# M24c 新基线重建验收证据（rebase_acceptance_evidence.md）

执行者：T9 新基线重建验收执行 ｜ 日期：2026-12-04 ｜ 平台：win32 / git-bash / Python 3.13.15 / pytest 9.2.0

**验收对象**：commit `65a9db8`（feat/m24c-compliance-watch = 新基线 a5ce9d9 + 旧交付 cherry-pick，重建过程见同目录 rebase-2026-12-04.md）。

**结论**：**`VERDICT: PASS`**（全部检查项达标，证据如下；一次性发现项 eur-lex 快照哈希核验不匹配经定向调查确认为页面 `_csrf` 动态令牌内容漂移，非缺陷，见 §4.3）。

## 1. 验收环境：隔离临时 worktree

主工作区（SailCompass-code）存在并行 warehouse 未提交改动——一律不触碰、不 stage、不 stash、不还原；验收全部在临时隔离 worktree 内执行：

```
git worktree add --detach E:/dev/SailCompass-6.0/m24c-verify-wt 65a9db8
→ Preparing worktree (detached HEAD 65a9db8)
→ HEAD is now at 65a9db8283b2bcf78e9171c180d7aeba3844b165
  chore: M24c 旧基线交付资产保全（d5404fe 867 基线 943 passed，供新基线重建 cherry-pick）
git status --short | wc -l → 0（干净）
```

验收完成后该 worktree 已删除（`git worktree remove`），未在主工作区留下任何执行痕迹；证据文档与日志为新增文件写回主工作区，与并行改动零冲突。

## 2. openapi paths=86 断言（含 staged 重导出状态说明）

背景（rebase-2026-12-04.md §当前分支状态）：cherry-pick 收尾 commit 为 `65a9db8`，openapi.json 的重导出（80→86）当时为 **staged 未 commit**，因此纯 commit 65a9db8 内的 docs/api/openapi.json 为基线版（paths=80，无 M24c 六新路径）。验收据此分两步：

步骤一（commit 原状断言，如实记录）：

```
paths 数 = 80
missing = ['/api/v1/compliance/watch', '/api/v1/compliance/watch/scans',
           '/api/v1/compliance/watch/scans/{scan_id}',
           '/api/v1/compliance/watch/scans/{scan_id}/apply',
           '/api/v1/skills/imports/{import_id}/lifecycle',
           '/api/v1/skills/project/{skill_id}/lifecycle']
```

步骤二（隔离 worktree 内复现重导出：`python scripts/export_openapi.py`）：

```
OpenAPI schema exported to E:\dev\SailCompass-6.0\m24c-verify-wt\docs\api\openapi.json
paths 数 = 86
missing = OK
```

→ 重导出可从 commit 原状确定性复现，paths **80 → 86**（M24c 六新路径全部存在）。主工作区该文件 staged 状态经 `git status --short -- docs/api/openapi.json` 核实为 `MM`（仅状态观察，未触碰、未 stage、未还原）。

## 3. 演示模式真实执行链八步（独立进程，非 pytest 夹具）

脚本（临时创建 `backend/_m24c_rebase_demo_run.py`，执行后删除）：清空外部 .env 键（与 tests/conftest.py 同口径）→ `REPOSITORY_BACKEND=memory` → TestClient 真实 HTTP 调用；抓取/提取经 `set_injectables` 注入进程内 mock（演示链路不联网，真实网络单独在 §4 执行）。完整输出：

```
=== STEP 0: admin 登录（演示模式 + 账号系统） ===
login: 200

=== STEP 1: POST /api/v1/compliance/watch/scans → 202（queued） ===
status: 202 | scan.status: queued | checked_at: None
scan id: scan-0c10bff0898241fc

=== STEP 2: 轮询 GET scans/{id} → succeeded（首扫建基线：changes/skills 为空、warnings 为空） ===
status: succeeded | checked_at: 2026-12-04T05:29:25Z | changes: 0 | skills: 0 | warnings: []

=== STEP 3: 源正文变化后二扫 → changes 有数据 + 候选 ready（translate-materials, scope=project） ===
status: succeeded | changes: 1 | skills: 1
  change: requirement | General Product Safety Regulation (EU) 2023/988 - annex updated | market: EU | effective_date: 2026-12-15
      | sources: [{"title": "General Product Safety Regulation (EU) 2023/988 - EUR-Lex",
                  "url": "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32023R0988"}]
  candidate: translate-materials | revision: 1 | status: ready | change_ids: ['change-fc68b31536c344e1']

=== STEP 4: POST apply → revision 1→2（+1），重复提交幂等返回已有结果 ===
apply: 200 | skill status: ['applied']
lifecycle after apply: {'skill_id': 'translate-materials', 'scope': 'project', 'owner_id': '', 'enabled': True, 'revision': 2, 'updated_at': 1796362165.7727711}
apply again (幂等): 200

=== STEP 5: PATCH /api/v1/skills/project/{id}/lifecycle 停用 → revision 2→3 ===
patch: 200 | {"lifecycle": {"id": "translate-materials", "enabled": false, "revision": 3}}

=== STEP 6: GET /api/v1/skills → 停用条目仍在清单且 enabled=false ===
total: 8 | can_manage: True | translate-materials: {"id": "translate-materials", "name": "translate-materials",
        "description": "跨境电商翻译材料类型规范。...", "source": "本项目自建", "used_in": [...],
        "lifecycle": {"id": "translate-materials", "enabled": false, "revision": 3}}

=== STEP 7: runtime_skill_view → 停用 Skill 被运行时排除；重新启用后恢复 ===
runtime ids: ["agency-trend-researcher", "commercial", "fal-models-catalog", "fal-prompting",
              "market-localized-copy", "market-opportunity-scanner", "model-routing"]
| 停用的 translate-materials 被排除: True
重新启用后 runtime ids: ["agency-trend-researcher", "commercial", "fal-models-catalog", "fal-prompting",
              "market-localized-copy", "market-opportunity-scanner", "model-routing", "translate-materials"]
| translate-materials 恢复: True

DEMO-OK: 全链路演示通过（202/轮询/建基线/changes/apply+1/停用/清单/runtime 排除与恢复）
DEMO_EXIT=0
```

逐步断言全部通过：202+queued+checked_at=None → succeeded 建基线（空数组、warnings 空）→ 哈希变化产生 change（HTTPS sources、effective_date）→ ready 候选（change_ids 非空）→ apply 200 revision+1 → 幂等重复 200 → PATCH 停用 revision 2→3 → 清单仍显示 enabled=false → runtime 排除 → 重启用 revision 3→4 且 runtime 恢复。与旧基线（12-03）八步结论一致。

## 4. 真实抓取运行记录（R5-08，唯一联网演示，默认实现无注入）

脚本（临时创建 `backend/_m24c_rebase_real_fetch_run.py`，执行后删除）：逐源直连 `cw.default_fetch` + 一次完整 ScanManager 真实运行（`reset_scan_manager()` 后不注入，走 default_fetch/default_extract 真实实现；MemoryRepository 不触真实库）。

### 4.1 逐源直连记录（4 源）

```
FETCH-OK   gpsr-eur-lex              | text_bytes=721549 | content_type=text/html | text_head='  \n \n ... <!D'
FETCH-FAIL fcc-equipment-authorization | UnsafePageError: 页面返回异常状态 403 | url=https://www.fcc.gov/equipment-authorization
FETCH-OK   cnca-ccc                   | text_bytes=39028  | content_type=text/html | text_head='<!DOCTYPE html>\n<html lang="en">\n<head>\n'
FETCH-FAIL gpsr-commission            | UnsafePageError: 页面返回异常状态 429 | url=https://commission.europa.eu/...gpsr_en

成功源数 = 2 / 4
```

### 4.2 完整 ScanManager 真实运行

```
scan id: scan-bbfe8c1786034355 | initial status: queued
terminal status: succeeded
checked_at: 2026-12-04T05:29:33Z
warnings: ["fcc-equipment-authorization: fetch failed (official source unavailable)",
           "gpsr-commission: fetch failed (official source unavailable)"]
changes: 0
skills: 0
```

**R2 红线动态验证（通过）**：fcc（403）/ commission（429）两个失败源被如实记入 warnings（`fetch failed (official source unavailable)`），未产生 change、未写快照、未被记录为「确认无变化」；eur-lex 与 cnca 成功源走首扫建基线（changes=0 符合首扫语义）。

与旧基线（12-03）相比的环境演进（如实记录）：eur-lex 从空正文（0 字节，被空正文防线拦截）变为 721549 字节完整页面成功（正文非 URL 形态——default_fetch 元组错位修复在新基线无回归）；cnca 正文 32254 → 39028 字节；fcc 403 / commission 429 反爬持续。

### 4.3 eur-lex 快照哈希核验的定向调查（一次性发现项，非缺陷）

快照核验初跑结果（跨两次网络抓取比对：直连一次 + ScanManager 运行再抓一次）：

```
SNAPSHOT https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32023R0988
         | content_hash==sha256(正文): False | 正文非URL形态: True | body_bytes=721549 | stored_hash_head=75923878c91764b7
SNAPSHOT https://www.cnca.gov.cn/
         | content_hash==sha256(正文): True  | 正文非URL形态: True | body_bytes=39028  | stored_hash_head=9702c6d9500497e6
```

eur-lex 不匹配的定向调查（两次连续直连 default_fetch 同一 URL）：

```
run1 bytes 721549 | sha256 head: 0c85897e8d54827b
run2 bytes 721549 | sha256 head: 7b4469bd75a041d2
两次直连哈希一致: False
首个差异位置: 139160 | len 差: 0
run1 差异片段: '...\n<input type="hidden" name="_csrf" value="84d2a663-7d72-47ae-a9ba-8e54aa21ccb0" />\n...'
run2 差异片段: '...\n<input type="hidden" name="_csrf" value="62a884f3-c7c3-4e6a-933d-002610323c6b" />\n...'
```

**结论（非缺陷）**：eur-lex 页面每次请求内嵌随机 `_csrf` 令牌，内容天然漂移——直连与 ScanManager 运行两次抓取的正文哈希必然不同，跨抓取比对快照哈希故不匹配；cnca 页面内容稳定，`content_hash==sha256(正文)` 严格成立。该不匹配为页面动态性所致，**非 default_fetch 元组错位回归**（正文非 URL 形态为 True、721KB HTML 正文，旧缺陷的 URL 伪基线形态已不复存在）。R5-08「真实抓取至少 1 个官方源（成功记哈希）」达标（2/4 成功，cnca 基线哈希自洽）。

## 5. 隔离 worktree 全量 pytest（baseline 1018 对比，R5-06）

命令：`cd backend && python -m pytest -q --tb=short --junitxml=junit_full_tmp.xml`

```
PYTEST_EXIT=0
junitxml 权威统计（ElementTree 解析 testsuite 节点）：
{'tests': '1094', 'errors': '0', 'failures': '0', 'skipped': '0', 'time': '226.455'}
```

**1094 = 1018（新基线 a5ce9d9）+ 76（M24c 用例：watch 44 + lifecycle 30 + 2 个 default_fetch 防回归）**，与 rebase-2026-12-04.md 于主工作区 13:18 的首验结论一致，本次在隔离 worktree 独立复验成立；0 failures / 0 errors / 0 skipped，全绿。（临时 junit 文件取证后已删除。）

## 6. 测试不联网佐证（R5-09）

- 演示链路（§3）抓取/提取经 `set_injectables` 注入进程内 mock，不联网；
- 全量 1094 用例（含 44 个 watch 用例，其 autouse 夹具默认注入 `_deny_fetch`——未注入路径抛 RuntimeError 拒绝联网）全绿本身即为不联网佐证；
- 真实网络仅在 §4 的单次真实抓取演示中发生（T9 唯一联网步骤）。

## 7. 检查项台账（判定汇总）

| 检查项 | 判定 | 证据节 |
| --- | --- | --- |
| 隔离 worktree 环境（65a9db8 干净检出、主工作区并行改动零触碰） | PASS | §1 |
| openapi paths=86 + M24c 六新路径存在 | PASS（commit 原状 80 如实记录 + worktree 重导出确定性复现 86） | §2 |
| 演示链八步（202→轮询→建基线→changes→apply+1→停用→清单→runtime 排除与恢复） | PASS | §3 |
| R2 红线动态验证（失败源如实 warnings、不写快照、不产生 change、不谎报无变化） | PASS | §4.2 |
| R5-08 真实抓取 ≥1 官方源（2/4 成功，cnca 基线哈希严格自洽） | PASS | §4.1–§4.3 |
| R5-06 全量全绿 1094=1018+76 | PASS | §5 |
| R5-09 测试不联网 | PASS | §6 |
| 重建记录事实核对（openapi 80→86、全量计数、冲突文件处置） | PASS | §2 / §5（对照 rebase-2026-12-04.md） |
| eur-lex 快照哈希跨抓取不匹配（一次性发现项） | 非缺陷（页面 `_csrf` 动态令牌漂移，定向调查闭环） | §4.3 |

**最终 VERDICT: PASS**