# evals/ — SailCompass 3.0 Benchmark（本轮真实评测）

- `benchmark_dataset.json`：30 个固定标注案例（10 类 × 3）。
- `benchmark.py`：评测脚本（`--group A --limit 30 --ids ... --outdir ...`）。当前只实现 A 组（单模型，真实 DeepSeek）。
- `BENCHMARK_REPORT.md`：真实结果（A 组 n=30：P=R=F1=0.926）。
- `results/`：全量 A 组原始 JSON + CSV；`results_smoke/`：3 例冒烟。
- 未实现：B/C 组、Token/成本、纠错成功率。
- 前端数据契约：`groupA_real.json` 结构 `{group, model, n, elapsed_s, metrics{tp,fp,fn,precision,recall,f1,false_positive_rate,false_negative_rate}, records[{id,category,labels[],predicted[],elapsed_s,parse_error,raw}]}`；缺失指标为 null。
