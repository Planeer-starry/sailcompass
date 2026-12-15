# Benchmark v4 诊断报告（分类契约 / 正常样本过度审查）

> 基于 v3 真实 30 例（`evals/results_v3/groupC_v3_real.json`），未重跑模型；原始 v1/v2/v3 文件保留。

## 分类契约诊断（P0-1）
- 首次审查 findings 合计 **235** 条；其中 `issue_code` 落在评测映射（5 个同名标签）内仅 **11** 条 → **风险分类覆盖率 0.047**，未分类 224 条。
- 未分类主要代码：`other:content` 82、`other:data_reliability` 30、`other:platform` 19，以及中文自由字段的 `other:产品资料冲突` 19、`other:市场洞察冲突` 19、`other:数据缺失` 10、`other:Listing 文案` 10 等。
- 原因：Agent 4 的 **model observation findings** 走 `finding(... field=<模型自由文本>)` → `issue_code_for()` 没有对应映射 → `other:<原文>`；规则类 findings（capacity/weight/material/thermal…）映射正常。
- 未解决：需要在模型输出 schema 中把 observations 的 `field` 约束为受控枚举（capacity/weight/material/thermal_*/certification/missing_evidence/fact_conflict/platform/content/...）才可稳定分类；本轮**未改动** prompt/schema（预算不足，避免引入未验证风险）。
- `certification_unverified` 不映射 `cert_fabricated`（语义不同）的规则已保留。

## 正常样本过度审查（P0-2）
- 3 个 clean 案例（case-01/02/03，v3 中均为 NEEDS_REVIEW）——每条都被模型输出的大量 **free-text observations**（field=产品资料冲突/市场洞察冲突/数据缺失/平台等，severity MEDIUM/HIGH）与 `ai_safety`（版本核验缺失）、bench 占位 product/insight 文本导致的 `other:产品资料冲突` 等推成 NEEDS_REVIEW。
- 这些多为「信息不足提示/一般建议」被当作 finding 计入 gate → 高估风险。**未修正**（不能通过删 finding/降级凑通过）。
- 需下一步：在 evaluate_review/gate 中区分「观察建议（advisory）」与「阻断风险」，或在 benchmark v3 harness 中提供真实 product/insight 内容（bench 占位文本诱发了冲突类 finding）→ 说明 v3 结果受 harness 构造影响。

## 统计（v3 原始口径，未改）
- 首次识别：TP 11, FP 0, FN 16, P 1.000, R 0.407, F1 0.579（仅映射 5 类）；**未分类 224 条未计入 → Precision 100% 不能宣传为整体精确率**。
- 最终复审：TP 4, FP 0, FN 23。
- Token/成本 = null；修正后新增错误/事实保留率/不可自动修正风险保留 = null（未统计）。

## 本轮未做（如实）
- 未改 Prompt/Schema/issue_code 映射；未改 gate 分级；未重跑真实模型（无 v4 新数据文件）；未做留出集；未做 HTTP 可信交付复测。仅产出诊断与覆盖率统计。
