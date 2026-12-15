# SailCompass 3.0 · Planner 架构（受控计划与执行）

> 状态：已实现并测试（确定性意图编译 + 结构化工具调用协议）。**不是模型原生 Function Calling**。
> 代码：`backend/app/domain/planner.py`、`backend/app/api/v1/planner_v1.py`、`backend/app/domain/tool_registry.py`、`backend/app/api/v1/agent_v1.py`。
> 提交：`b8c860b` / `f75c360`（队友）+ `9ceff43` 之后的 `agent/tools` 注册中心查询（见 UPGRADE_PROGRESS.md）。

## 分层

```
用户意图（intent, ≤200 字）
  → compile_tools(intent)            正则规则 + 拒绝清单（删除/发布/导出/跳过/免审/审批/代码/URL/生图…）
  → validated_steps(names)           工具存在性、去重、依赖完备（前序依赖必须已出现）、
                                     四 Agent 只能是完整 REPORT 序列，且必须含独立审查 compliance
  → compile_plan(...)                项目资料检查、missing_inputs、计划版本 binding 指纹
  → preview (POST /api/v1/planner)   计划落库（selection: assistant-plan/v1）+ 一次性确认凭据 confirmation
  → execute (POST …/{id}/execute)    核对 confirmation；重算 binding（过期 15 分钟 / 项目变更 → 409 STALE_PLAN）
      inspect → 同步执行读工具，实时重算结果
      report  → 走既有 admit_report（额度/幂等/项目数）→ 四 Agent 流水线（含独立审查/纠错/门禁）
```

## 安全不变量

1. **意图文本只用于编译**，不作为工具参数；所有步骤 `arguments = {"source":"current_project"}`。
2. 工具白名单 = `planner.REGISTRY`；未注册工具、重复节点、缺依赖 → `validated_steps` 抛错 → 422 `UNSUPPORTED_PLAN`。
3. 四 Agent 只能整链执行：`REPORT = project.read → product → insight → listing → compliance`；不能跳过 `compliance`，不能只挑部分 Agent。
4. 计划归属与可见性：`owner == _owner(request)`，`require_task` + `owner_id` 一致否则 404；凭据 `secrets.compare_digest`。
5. 确认凭据只在预览响应出现；GET 状态永远返回 `confirmation: ""`；凭据是 64 位 hex 随机数。
6. 执行前**重算**计划（意图、项目资料、当前版本、步骤、demo、模型配置都进入 `binding`），与预览不一致或超过 15 分钟 → 409 `STALE_PLAN`。
7. 幂等：同一计划重复执行返回既有状态；报告任务以 `plan_id` 派生 task 指纹可恢复（`_plan_id` 标记）。
8. 报告生成不绕过任何既有门禁：会员额度/项目数走 `admit_report`，独立审查与导出门禁沿用 pipeline/release_review，本层无「跳过」入口。
9. 读工具（inspect）不写任何业务数据；evidence.read 检索 owner-scoped（见 `project_evidence.py`，队友 WIP 同分支）。

## 计划字段（当前实际）

`plan_id, project_id, intent, steps[], plan_version(=1), mode("inspect"|"report"), missing[], approval_required,
audit_required, estimated_cost(null), status, task_id, demo, results[], created, updated?`
（`binding` 仅内部保存，不返回；`confirmation` 仅预览返回。）

`steps[]`: `tool, label, dependencies[], arguments{source}, permission("owner"), approval_required`。

**尚未实现**：step_id / step 状态机 / tool_call 记录 / cancel / retry 接口 / 模型原生 Function Calling。

## 测试

- `tests/api/test_planner.py`（19 项，队友）：计划校验、权限、越权、报告流水线执行、过期与重算、证据检索与规则作用域。
- `tests/api/test_agent_registry.py`（3 项，本轮）：工具目录登录要求/字段完整/启用集 = REGISTRY / 未接入工具 disabled + 原因；
  参数校验；`/api/v1/agent/plans` 别名与 `/api/v1/planner` 等价 + owner 隔离。
