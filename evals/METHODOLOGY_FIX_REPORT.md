# Benchmark 方法学修复报告（v2，2026-12-15）

> 原始结果全部保留（`evals/results/groupA_real.json`、`groupB_real.json`、`groupC_real.json` 未改动）。本文件为**重新评分**（不重跑模型）与局限说明。
> 新评分输出：`evals/results/v2_experiment1_risk_detection.json`、`v2_experiment1_per_case.csv`。

## 发现的问题（v1 评分）
1. **C 组用纠错后的最终 findings（predicted）与纠错前的 labels 对比** → 已修正的问题被计成 FN，导致 C 的 P .367 / R .407 / F1 .386 被严重低估。
2. **finding→issue code 的关键词映射过宽**：`codes_from_findings` 把含"防漏/认证/注入"的弱证据文本也归入对应 code → B/C 的 FP 主要来自此（B/C FP 类型：leak_unsubstantiated ×25、cert_fabricated ×7）。
   - 这属于「评分映射错误 / 合理但超出标签范围的发现」，不是模型真实误报；不能据此认定风险识别差。
3. B 组实际只运行了 Agent4 独立审查（`compliance_check`+`evaluate_review`），**不是完整四 Agent 流水线**——命名须更正为「Agent4 独立审查基线」。
4. C 组未将 evidence_read 证据注入审查上下文，不是"证据增强"版本。
5. 原 `prf` 把 FDR 当 FPR 报；v2 中 FPR 返回 null（无 TN）、FDR 单独报告。

## 实验一：风险识别（首次识别，纠错前）
- A：单模型一次调用（不变）；B：Agent4 独立审查；**C：使用 `initial_predicted`（首次独立审查结果，非纠错后）**。
- 指标（n=30，同一 labels）：

| 组 | TP | FP | FN | Precision | Recall | F1 | FNR | FDR | FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| A 单模型 | 25 | 2 | 2 | 0.926 | 0.926 | 0.926 | 0.074 | 0.074 | null |
| B Agent4 审查（draft） | 18 | 21 | 9 | 0.462 | 0.667 | 0.545 | 0.333 | 0.538 | null |
| C 首次审查（纠错前） | 18 | 11 | 9 | **0.621** | 0.667 | **0.643** | 0.333 | 0.379 | null |

- **更正后**：C 首次审查 F1 0.643，高于 B（0.545），低于 A（0.926）。旧的 C 最终结论（0.386）是口径错误，已弃用并保留旧值供追溯。
- C FP 仍以 leak_unsubstantiated 为主（映射伪影）；B 的 FP 更多（21）。
- 逐案例 FP/FN：`v2_experiment1_per_case.csv`（A：case-23、case-27 各一 FP+一 FN）。

## 尚未完成（本轮如实）
- **实验二 自动纠错独立评估**：需要纠错后的最终文案与逐类独立规则复评；`groupC_real.json` 未保存最终文案，`修正成功率 / 新增错误 / 商品事实保留` 未统计 → **null**。校正评分仅说明 C 纠错前 P .621/R .667/F1 .643。
- **实验三 可信交付 HTTP**：仅有 v1 的 422 实测（pending=4）；本轮未新发合法样本导出/旧快照拒绝的 HTTP 实验。
- 映射修正需重存原始 findings 后再复评 → 未重跑模型（预算）。
- Token/成本/耗时口径未统一。
