# SailCompass 3.0 · 前端接入指南（Planner / 工具目录 / 记忆）

> 配套：`SailCompass_3.0_Frontend_API.md`（字段级契约）。本文只讲「怎么接」。

## 0. 结论（先读）

已有前端（`ProjectPlanner.vue`、`FloatingAssistant.vue`）走的 `/api/v1/planner*` **继续可用，不要改**。
后端新增：`/api/v1/agent/plans*`（等价别名）、`GET /api/v1/agent/tools`、`/api/v1/projects/{id}/memory`。
**本轮没有新 SSE 事件**（沿用既有 `/api/v1/tasks/{id}/stream` 与轮询）。

## 1. 计划流程（预览 → 确认 → 执行 → 轮询）

```
POST /api/v1/planner {project_id, intent}     （或 /api/v1/agent/plans）
   → 200 {plan_id, steps[], mode, status, missing[], approval_required, confirmation, results[]}
   渲染：步骤列表（step.tool / label / dependencies / approval_required），缺失资料 missing[]
   把 confirmation 保存在内存（不要写入日志/URL；只有预览响应里有）
POST /api/v1/planner/{plan_id}/execute {confirmation}
   → inspect: 200 status=done + results[]（同步）
   → report : 200 status=running + task_id   ← 四 Agent 流水线开始
GET  /api/v1/planner/{plan_id}  轮询（或既有任务 SSE）
   → status: running | done | failed；done 时 results 追加 risk.read 文本
```

要点：
- `status==missing` 时按钮禁用，展示 `missing`；用户补资料后**重新 POST 预览**。
- 409 `STALE_PLAN`：计划 >15 分钟或项目已变更 → 提示「重新预览」。
- 403 `INVALID_APPROVAL`：确认凭据错（正常不会遇到，别重放旧凭据）。
- 重复点执行：已执行过的计划返回当前状态（幂等，不会重复建任务）。
- 报告模式下，`approval_required=true`：必须先展示确认步骤（用户点「确认生成」才 POST execute）。
- 报告完成后仍可能被**服务端导出门禁**拦截（待处理红黄风险）——这与本次接口无关，沿用既有导出提示。
- 报告模式的 `results` 不会展示四段正文；去 `/report/:taskId` 看报告。

## 2. 工具目录展示（可选）

`GET /api/v1/agent/tools`（登录后）。
- 只渲染 `enabled:true` 作为「Planner 可调度工具」；`enabled:false`（kind=catalog_only）若要展示请标注「未接入计划」。
- `estimated_cost` 为 `null` → 显示「成本未知」，**不要显示 ¥0**。
- `approval_required:true` → 在步骤上显示「需要确认」。

## 3. 小罗盘跨工具（现能力）

- 在项目/报告页：输入「查看市场、风险和品牌」→ 计划预览 → 确认 → 读取结果（实时）。
- 输入「生成美国市场 Listing」→ 预览（report 模式）→ 确认 → 四 Agent 生成（需轮询/刷新）。
- 生图：仍是既有「准备生图草稿 → 用户在 ImageStudio 确认」路径，**没有**接入 Planner 执行。
- 其他工具页（竞品/选品/仓库/翻译/品牌/证书/导出）目前只能在这些页面使用，未接入 Planner。

## 4. 商品级长期记忆（可选 UI）

`GET /api/v1/projects/{id}/memory`
- 分组展示 `source`：`user_input`（商品资料）/ `user_confirmed`（用户确认）/ `audit_repair`（审查修复记录）。
- `stale:true` → 灰显 + 「需复核」，不要当当前事实。
- 用户新增：`POST …/memory {kind,key,text,label}`；删除（仅 `editable:true`）：`DELETE …/memory/{memory_id}`。
- 保存成功后响应里的 `snapshot` 可直接替换本地状态（不用再 GET）。

## 5. 交互与错误处理清单

| 响应 | 前端处理 |
|---|---|
| 401 `AUTH_REQUIRED` | 引导登录（既有 session 过期事件也适用） |
| 404 `NOT_FOUND` | 提示项目/计划不存在或无权限（不要区分「不存在」和「不是你的」） |
| 409 `STALE_PLAN` / `MISSING_INPUT` | 展示提示 → 让用户重新预览 |
| 422 `UNSUPPORTED_PLAN` | 展示 error.message（后端说明为什么不支持） |
| 422 pydantic JSON | 表单校验提示（字段级） |
| 400 `VALIDATION_ERROR` | memory：展示 error.message |
| 403 `PLAN_LIMIT_REACHED` | 沿用既有会员升级提示（details: tier/metric/used/limit） |

## 6. 不要依赖（未实现）

step 状态机 / `/knowledge*` / `/copilot/*` / `/admin/agent/metrics` / 新 SSE 事件 / POST corrections。
已实现可用的只读观测接口（详见 API 文档 §7）：`GET /api/v1/projects/{id}/context`、
`GET /api/v1/agent/tasks/{id}/trace`、`…/findings`、`…/corrections`、`…/tool-calls`；
既有 `GET /api/v1/tasks/{id}/execution` 仍可用。


## 7. Phase 4 观测接口用法（只读）

- 任务详情「执行记录」页：`GET /api/v1/agent/tasks/{id}/trace` → `steps[]`（按 `started_at` 升序）渲染时间线；
  `steps[].status` ∈ `running|completed|failed`；`attempt>0` 表示重试/修复轮次；`error_code` 非空时显示失败原因。
- 审查结果：`GET …/findings` → 用 `problem_type`/`severity`/`status`/`original_content`/`correction_suggestion`
  做问题卡片；`auto_fix_allowed=true` 表示流水线会自动尝试定向修正（最多 `repair_limit` 轮）；
  `human_review_required=true` 或 `status∈{BLOCKED,NEEDS_REVIEW}` → 需要人工复核，不能显示「已通过」。
- 纠错历史：`GET …/corrections` → `repairs[].changes[]`（before/after 片段）做对比视图。
- 商品项目总览：`GET /api/v1/projects/{id}/context` → 一次拿到资料、版本、审查状态、资产计数、记忆。
- 无需 SSE：这些接口是请求即时的只读快照。
