# M20 市场机会评分五维度改造 — 交付日志

- 日期：2026-12-03
- 分支：`feat/m20-opportunity`（自 `feat/v6-baseline`，基线 commit `e2aaff0`）
- 范围：把 M16 自创的五维度（需求信号 / 竞争空间 / 可验证性 / 证据质量 / 风险可控）替换为真实市场分析 skill 的五维度（demand / competition / timing / moat / unit_economics），并同步后端解析、落库、演示规则、前端口径与测试。

## 一、skill 来源（真实原文）

- 来源仓库：`codejunkie99/prompt-skills`
- 源码地址：https://github.com/codejunkie99/prompt-skills
- 采用的 skill 文件：`market-opportunity-scanner/SKILL.md`（真实原文 **26 行**，本地安装于 `.codeartsdoer/skills/market-opportunity-scanner/SKILL.md`）
- 说明：本项目运行时**不读取** `.codeartsdoer/skills/`（与 M9 生图、M16 机会评分同一模式，Skills 仅开发期辅助、生产镜像不含 skills）。M16 用的是旧 skill `market-opportunity-scout`，本次替换为 `market-opportunity-scanner`，并把其方法论提炼进运行时提示词 `backend/app/agents/prompts/opportunity_score.md`。

原文五维度（逐条对应）：

1. DEMAND：Who wants this? How many of them are there? How do you know they want it?
2. COMPETITION：Who else does this? What do they charge? Where are they weak?
3. TIMING：Why now? What changed that makes this viable today when it was not before?
4. MOAT：What would prevent competitors from copying this in 6 months?
5. UNIT ECONOMICS：What would this cost to deliver per customer vs. what could you charge?

原文结论要求：End with a GO / CAUTIOUS GO / NO GO recommendation with your confidence level.

## 二、新五维度定义（写入运行时提示词）

| 维度键 | 中文名 | 核心问题 | 对应原文 |
| --- | --- | --- | --- |
| demand | 需求 | 谁需要？多少人？你怎么知道？ | DEMAND |
| competition | 竞争 | 谁在做？卖多少钱？弱在哪？ | COMPETITION |
| timing | 时机 | 为什么是现在？什么变了让这件事可行？ | TIMING |
| moat | 差异化 | 什么能阻止别人 6 个月内抄？ | MOAT |
| unit_economics | 单位经济 | 单客成本 vs 可定价多少？ | UNIT ECONOMICS |

保留约束（写入提示词）：

- 每条判断必须对应洞察段实际内容，不编造；
- 缺失数据标「待确认」；
- 合规 / 供货 / 物流风险不作为加分项，而作为**扣分项**（压低相关维度）。

## 三、评分规则

- 5 分：五维度都有具体依据，需求与单位经济清晰；
- 4 分：四维度强；
- 3 分：三维度强；
- 2 分：只有一两个维度有依据；
- 1 分：几乎没有可验证信号。

## 四、结论字段 recommendation

取值枚举 `go | cautious_go | no_go`：

- `go`：需求明确 + 单位经济成立 + 时机合适；
- `cautious_go`：有机会但有关键待确认项；
- `no_go`：需求不明或单位经济不成立。

## 五、输出格式（严格 JSON）

```json
{
  "score": 4,
  "recommendation": "cautious_go",
  "reason": "一句话主要依据",
  "dimensions": {"demand": 4, "competition": 3, "timing": 4, "moat": 3, "unit_economics": 3},
  "uncertain": ["待确认项1", "待确认项2"]
}
```

## 六、代码同步清单

| 文件 | 改动 |
| --- | --- |
| `backend/app/agents/prompts/opportunity_score.md` | 重写为五维度（demand/competition/timing/moat/unit_economics）+ recommendation + uncertain，含判断纪律与扣分规则 |
| `backend/app/domain/opportunity.py` | `demo_opportunity_score` 改为五维度关键词规则，返回 `dimensions`（五键）+ `recommendation`；`_recommendation` 按需求/单位经济/时机判定 |
| `backend/app/agents/pipeline_agents.py` | `_parse_opportunity_score` 解析 `recommendation`（非法/缺失降级为 `None`）与 `uncertain`（非 list 降级 `[]`）；`score` 拒绝 bool、越界夹取 1–5、缺失返回 `None` |
| `backend/app/domain/pipeline.py` | 演示流水线与真实流水线落库时写 `opportunity_recommendation`；评分失败置空不阻塞 |
| `backend/app/storage/models.py` | Task 新增列 `opportunity_recommendation`（Text，默认空串） |
| `backend/app/storage/db.py` | 幂等迁移：旧表补 `opportunity_recommendation` 列 |
| `backend/app/storage/repository.py` | memory / sqlite 两套仓储读写 `opportunity_recommendation` |
| `backend/app/api/v1/tasks_v1.py` | 任务详情返回 `opportunity_recommendation` |
| `frontend/src/components/dashboard/TrendChart.vue` | 「评分口径」文案同步为新五维度（demand/competition/timing/moat/unit economics） |
| `backend/tests/api/test_v1_m16_trend.py` | 更新 `test_demo_rule_score_bounds_and_shape` 以适配五维度演示规则（强文本覆盖五维度→5 分 go；弱文本→≤2 分） |
| `backend/tests/api/test_v1_m20_opportunity.py` | **新增 16 个用例**：提示词五维度、新维度解析、recommendation 三值、uncertain、缺/非法字段降级、score 夹取与非法拒绝、演示规则维度分布、演示/真实流水线落库、仓储读写、任务详情透出 |

## 七、验收记录（真实执行输出）

### 1. 全量 pytest（JUnit XML 统计）

```
EXIT=0
TESTS=719 FAIL=0 ERR=0 SKIP=0
```

说明：干净基线 703 用例 + M20 新增 16 用例 = 719，全绿。

### 2. 演示任务完成（真实运行 run_demo_pipeline）

```
DEMO status=done score=3 rec='cautious_go' reason=演示规则评分：洞察要点 17 条，强维度 3 个
```

- `opportunity_score=3`，落在 1–5；
- `opportunity_recommendation='cautious_go'`，为合法枚举。

### 3. 趋势仍按「均值 × 20」

```
TREND label=市场机会指数 values=[20, 20, 40, 40, 20, 20, 20]
```

评分 1 → 20、2 → 40，符合「当日已评分任务的评分均值 × 20」的既有公式，缺测日为 null、全空返回空数组（由 `test_trend_missing_days_are_null` / `test_trend_without_scores_is_empty` 覆盖）。

### 4. JSON 解析失败 → null 不阻塞

- `_parse_opportunity_score("这不是JSON")` 返回 `None`（`test_parse_invalid_score_returns_none` 等覆盖非法 score/缺 score/bool score）；
- 真实流水线评分抛错时，任务仍 `status=done`，`opportunity_score=None`、`opportunity_recommendation=""`（`test_run_pipeline_score_failure_clears_recommendation` 覆盖）。

## 八、局限与环境说明（诚实记录）

- **并发工作区**：本任务开始时，主工作区 `SailCompass-code` 带有 M19（证件核验 / FCC）相关的未提交改动，且 M19 的实际开发位于独立 worktree `E:\dev\SailCompass-6.0\m19-wt`（分支 `feat/m19-cert-fcc`）。为保证 M20 严格基于干净 703 基线验收，已将主工作区 M19 前端改动临时 `git stash`（`stash@{0}`，可恢复，未删除）；M20 全程只改动本节清单中的文件，未触碰 M19 的 `certificates` / `sales_forecast` / 前端导航等改动。
- **前端未做构建验证**：本次前端只改 `TrendChart.vue` 一处文案（展示字段说明），未触发 `vue-tsc` / 构建；如需可后续单独跑前端 lint/build。
- **skills 不参与运行时**：见第一节说明，运行时评分完全依赖 `opportunity_score.md` 提示词与规则，不读取 `.codeartsdoer/skills/`。
- **未提交**：按要求仅完成实现与验收，未 `git commit`，停等确认。