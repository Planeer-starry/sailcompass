# Benchmark v3 报告（策略代码：结构化 issue_code 映射）

> 2026-12-15 · n=30 真实 DeepSeek (`deepseek-chat`) · 结果 `evals/results_v3/groupC_v3_real.json` · 历史 v1/v2 文件未改。
> 组别：C = 证据注入的独立审查（`run_standalone_audit`，review_context.evidence 已接入）+ 有界自动纠错（`run_standalone_auto_repair`，≤2 轮）+ 复审。

## 与 v2 的差异（评分口径）
- v3 改用**生产结构化 `issue_code`** 映射（禁止关键词）： `capacity_conflict/weight_conflict/material_conflict/thermal_unsubstantiated/fact_conflict` → 同名标签；
  `certification_unverified` 与 `cert_fabricated` **语义不同，不映射**（记为 unmapped）；其余 `other:*`（如 other:content、other:platform、other:产品资料冲突 等）不映射。
- 初始识别只用**首次审查**（纠错前）的 findings → predicted_initial；纠错后复审 findings → predicted_final（**不用于首次召回率**）。

## 指标（n=30）
| 阶段 | TP | FP | FN | Precision | Recall | F1 | FNR | FDR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 首次审查（纠错前） | 11 | 0 | 16 | 1.000 | 0.407 | 0.579 | 0.593 | 0.000 |
| 最终复审（纠错后） | 4 | 0 | 23 | 1.000 | 0.148 | 0.258 | 0.852 | 0.000 |

- 精确率 1.000（结构化映射后无 FP）；召回只有 0.407，主要来自**大量 findings 的 issue_code 为 `other:*`（未落入 5 个可映射标签）**：`other:content`×30、`other:data_reliability`×30、`other:platform`×19 等（见 `unmapped_initial`）。**这不是模型没发现问题，而是风险分类契约还没把它们归到评测标签**——映射依旧偏窄，召回数字不能单独解读为识别能力。
- 自动纠错：出现预测问题被消除的案例 7 个（initial 预测→final 消失），auto_fix attempts 合计 12；最终审计状态：NEEDS_REVIEW 18 / BLOCKED 12（无 PASS，未达合法交付）。
- 调用/耗时：llm_calls 合计 42（均值 1.4/例），elapsed 合计 165.6s；**Token=null、成本=null**（llm_calls 快照未含 total_tokens，未估算）。
- 修正后新增错误率 / 商品事实保留率 / 不可自动修正风险保留：**未统计（null）**。

## 局限与诚实说明
1. 只跑了 C 组 v3（未重跑 A/B）；与 A(.926) 不可直接比较：A 是"从给定分类单选题"，C 的 issue_code 覆盖率低。
2. 评测标签 fixed，但生产 issue_code 体系与 benchmark 标签不同构 → 召回被结构性低估（unmapped 多）。
3. Token/成本缺口未补；留出集未构造/未验证；HTTP 可信交付未复测（仅历史 422 记录）。
4. 样本为开发方合成 30 例（已用于诊断，属开发评测集）。

## 文件
`groupC_v3_real.json`（完整记录：info/original_listing/initial_audit(findings)/rule_findings/evidence(citations,evidence_status)/repair(summary+records with before-after changes)/final_listing/listing_version/final_audit/predicted/unmapped/llm_calls/tokens(None)/elapsed_s）、`groupC_v3_per_case.csv`、`metrics_summary_v3.json`。
