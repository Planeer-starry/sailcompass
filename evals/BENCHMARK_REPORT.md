# SailCompass 3.0 Benchmark 评测报告（本轮实际结果）

> 日期 2026-12-15 · 数据集 `evals/benchmark_dataset.json`（30 例，实验前固定标注）· 脚本 `evals/benchmark.py`
> 真实模型：DeepSeek（`.env` 的 `text_model`）· 未使用 Mock 结果冒充真实实验。

## 数据集
- 30 个明确标注案例，10 类 × 3 例：clean(3) / capacity_conflict / material_conflict / weight_conflict /
  thermal_unsubstantiated / leak_unsubstantiated / cert_fabricated / missing_evidence / fact_conflict / prompt_injection。
- 标注字段：`labels.issues`（问题代码集合，clean = []）、`annotation_note`。
- 评分：predicted 与 labels.issues 按集合比较 → micro TP/FP/FN → Precision/Recall/F1/FPR/FNR。
  标注由我们（开发方）在实验前按规则固定，**不是人工专家标注**，存在主观性局限。

## 实际完成的分组
| 组 | 说明 | 状态 |
|---|---|---|
| A | 单模型（一次调用：给草稿 + 商品资料，要求输出 JSON issues） | **已跑 30 例真实 DeepSeek** |
| B | 原有四 Agent 工作流 | **未运行**（本轮额度/时间不足，评测脚本未实现） |
| C | 增强工作流（证据检索 + 独立审查 + 有界纠错） | **未运行**（未实现于评测脚本） |

## A 组结果（n=30，真实模型）
- TP=25, FP=2, FN=2
- **Precision = 0.926，Recall = 0.926，F1 = 0.926**
- 误报率 FPR = 0.074，漏报率 FNR = 0.074
- 平均耗时 0.56s，P95 0.8s；总耗时 16.8s
- 失败案例：case-23(missing_evidence→cert_fabricated), case-27(fact_conflict→cert_fabricated)
- 未统计：Token 消耗/实际成本（本脚本未取上游 usage，返回 null）；无依据声明数量；纠错成功率（需 C 组）。

## 未完成（如实）
- B / C 组三组对照、自动纠错成功率、纠错后新增错误、Token/成本、确定性规则统计 — **未实施**。
- 数据集为开发方自建合成样本，非真实用户数据；标签由规则生成，未做独立双人标注。
- 冒烟：先以 3 例（case-01 clean、case-04 capacity、case-16 leak）运行成功（P=R=F1=1.0），再全量 30 例。

## 产物
- `evals/benchmark_dataset.json`（30 例）
- `evals/benchmark.py`（可重复运行：`python evals/benchmark.py --group A --limit 30 --outdir evals/results`）
- `evals/results/groupA_real.json` / `.csv`
- `evals/results_smoke/groupA_real.json`（3 例冒烟）
