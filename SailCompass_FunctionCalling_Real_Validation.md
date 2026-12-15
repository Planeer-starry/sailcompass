# SailCompass 3.0 · 真实模型 Function Calling 验证（2026-12-15）

- 环境：本机 `.env`（DeepSeek 兼容端点，模型 `deepseek-chat`），**未修改任何配置**，未输出 API Key。
- 方式：直接调用 `app.domain.function_calling.run_tool_loop(cfg, messages, ctx)`（与 `POST /api/v1/agent/function-calling` 同一实现），真实网络请求；ctx 来自本地 SQLite 中的真实商品任务（316 不锈钢保温杯）。
- 脱敏原始结果：`docs/verification/sc30/function-calling-real-2026-12-15.json`（仅保留 tool_call_id/name/arguments/status/result/duration_ms/final_text，无 Key、无认证头）。

| 场景 | mode | rounds | 模型返回的 tool_call | 状态 | 结果 |
|---|---|---:|---|---|---|
| 库存 100 件、日均 20 件 → 可售天数 | native_tool_calling | 2 | inventory_coverage {on_hand:100, daily_sales:20} | completed | coverage_days=5.0 |
| 读取已有商品项目资料 | native_tool_calling | 2 | read_product_context {} | completed | product/market/platform/selling_points/params |
| 查询当前商品合规风险 | native_tool_calling | 2 | compliance_risk_query {} | completed | audit_status=null, review_state=null, findings_count=0（未知，非 0 风险） |

- 三个场景均为真实模型返回 `tool_calls` → 后端校验/执行 → `role=tool` 回传 → 模型给出最终回答（2 轮）。
- 模型输出说明数据来源与「库存为模型输入值，未核实」的提示；无审查记录时明确回答「状态未知，不是 0 风险」。
- 限制：仅 3 个已注册工具（read_product_context / inventory_coverage / compliance_risk_query）；未验证模型拒绝/异常路径（由 Mock 单测覆盖）。
