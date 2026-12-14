# SailCompass 后台管理 · 码道实现规范

前端入口为 `/#/admin`。本次交接包含后台接口、数据迁移、权限检查、审计和验收。页面使用项目现有账号体系、蓝色 Bento 组件和动效，管理员可从设置、账号页或账号抽屉进入。

管理台 2.0 的新增读取接口与部署联调见 [2.0 接口交接](admin-console-v2-api-handoff.md)。

## 1. 页面与交互

| 页面 | 地址 | 数据与交互 |
| --- | --- | --- |
| 运营概览 | `/#/admin` | 四个真实指标，展示统计更新时间，支持刷新，并提供合规规则库和项目 Skill 快捷入口。 |
| 账号管理 | `/#/admin?section=users` | 按用户名或编号搜索。显示账号角色、状态和创建时间。普通账号可启用和停用。管理员行无操作按钮。 |
| 专业版权益 | `/#/admin?section=memberships` | 按用户名或编号搜索。显示普通账号的账号状态、权益状态和到期时间。支持开通、续期、撤销。开通和续期可选 30 或 90 天。 |
| 平台模型 | `/#/admin?section=models` | 只读展示平台模型、服务商、能力和可用状态。部署配置仍是平台模型来源。 |
| 模型用量与成本 | `/#/admin?section=usage` | 复用已有全局模型用量接口。支持近 7、30、90 天，分别查看每天、账号排行、能力的用量和已核算费用。 |
| 审计日志 | `/#/admin?section=audit` | 搜索操作者、动作或目标编号，显示结果、操作时间和请求编号。 |

- 标签切换更新 URL，支持返回、前进和直接访问。当前标签用弹性移动的高亮与 `aria-current` 标识。移动端标签栏和表格可各自横向滚动。
- 未确认身份时显示读取会话状态。访客可登录后返回后台，普通账号直达时显示权限提示。两类访问均不发起管理数据请求。
- 列表支持加载、空结果、失败重试、刷新和游标分页。未接入接口时显示失败提示。有效空表返回空数组，真实零值以数字 0 展示。
- 写操作通过居中对话框确认，说明影响并要求填写原因。提交时锁定按钮，成功后提示并刷新列表，失败时保留输入。对话框支持键盘操作及 Esc 关闭，动效遵循系统减少动态效果设置。
- 合规规则库和项目 Skill 跳转现有页面。Skill 快捷入口继续使用现有目录及本人导入能力。模型用量只读取聚合调用和已核算金额。私人 Skill 内容、报告、图片、凭据和支付明细均不在后台管理数据范围内。

## 2. 会话和通用响应

- 接口与页面同源，管理前缀为 `/api/v1/admin`。正常管理会话沿用已有账号 Cookie。服务端在每次管理请求中解析会话、查询当前用户状态与角色，仅允许启用中的管理员。前端可能因公共请求客户端附带旧版 `X-App-Key`，该头对管理授权没有效力。现有网关和部署验证规则继续适用。
- 未登录返回 `401 AUTH_REQUIRED`，沿用已存在的用量接口。存在失效或撤销的会话返回 `401 SESSION_EXPIRED` 并清理会话 Cookie，前端据此退出登录态。有效普通账号返回 `403 FORBIDDEN`。机器凭据或旧版访问密钥单独使用时不得取得管理权限。
- 管理写入只接收 `application/json`。复用现有跨站请求防护，验证浏览器写入的 `Origin` 或受信任同源请求标记。管理数据响应使用 `Cache-Control: private, no-store`。日志及响应避免记录 Cookie、密码哈希、密钥、供应商内部地址、模型输入输出和真实账单。
- 前端发送 `X-Request-ID`。服务端校验长度和允许字符，无效时生成新值，响应、应用日志与审计记录使用同一个有效编号。
- 日期字段统一为 UTC ISO 8601（如 `2026-12-03T02:00:00Z`），前端按北京时间显示。ID 是非空字符串，版本是非负整数。

成功响应见各接口。失败使用既有错误结构，`details` 可省略。

```json
{"error":{"code":"VERSION_CONFLICT","message":"记录已被更新，请刷新后重试","details":{"field":"expected_version"}}}
```

| HTTP | 建议错误码 | 用途 |
| --- | --- | --- |
| 400/422 | `VALIDATION_ERROR` | 参数或字段校验失败。 |
| 401 | `AUTH_REQUIRED` / `SESSION_EXPIRED` | 区分未登录与会话失效。 |
| 403 | `FORBIDDEN` | 缺少管理权限、目标账号受保护或规则库只读。 |
| 404 | `NOT_FOUND` | 写操作目标不存在。 |
| 409 | `VERSION_CONFLICT` / `STATE_CONFLICT` | 版本过期或当前业务状态不允许该操作。 |
| 429 | `RATE_LIMITED` | 超限，可附 `Retry-After`。 |
| 5xx | `SERVICE_UNAVAILABLE` 或既有服务错误码 | 服务异常，保留追踪编号。 |

## 3. 接口合同

以下接口成功统一返回 HTTP 200。GET 列表统一返回 `{"items":[],"next_cursor":null}`，`limit` 默认 20、范围 1–50。仅账号、权益、审计接受可选 `q`（去首尾空格后最多 100 个字符）。账号和权益按用户名不区分大小写匹配或按编号匹配。审计匹配操作者、动作代码或其中文名称、目标编号。筛选需参数化查询。游标是绑定列表和筛选条件的不透明值，非法或不匹配返回参数错误。使用稳定排序并以唯一 ID 兜底。末页游标为 `null`，列表响应不需要总条数。切换搜索词时从首屏加载。

### 3.1 运营概览

`GET /api/v1/admin/overview`

```json
{"accounts":128,"active_pro":23,"tasks_24h":46,"failed_tasks_24h":3,"updated_at":"2026-12-03T02:00:00Z"}
```

- `accounts` 统计账号表中的所有用户，含管理员和已停用账号。
- `active_pro` 仅统计启用中、权益为 `active` 且到期时间晚于统计时刻的普通账号。管理员平台权限不计入。
- `tasks_24h` 统计 `Task.created_at` 在 `(updated_at - 24h, updated_at]` 内的非演示任务，软删除任务仍计入历史运行量。`failed_tasks_24h` 使用同一批任务并筛选 `status='failed'`。`updated_at` 是统计使用的服务端时间。
- 指标都是非负整数，仅返回汇总。统计失败返回服务错误，避免将异常显示为 0。

### 3.2 账号管理

`GET /api/v1/admin/users?q=demo&limit=20&cursor=…` 按 `created_at DESC, id DESC` 稳定排序。

```json
{"items":[{"id":"usr_42","username":"demo","role":"user","status":"active","created_at":"2026-12-01T02:00:00Z","version":1}],"next_cursor":null}
```

`role` 取 `admin | user`，`status` 取 `active | disabled`。

`PATCH /api/v1/admin/users/{user_id}`

```json
{"status":"disabled","reason":"账号持有人申请暂停使用","expected_version":1}
```

返回 `{"user": AdminUser}`，字段与列表项一致，版本递增。拒绝修改管理员（含本人），不开放角色提升、改密码、新建账号或删除账号。停用与撤销该账号已有登录会话需要同一事务，停用后拒绝再次登录；服务端恢复会话和读取受保护资源时也检查账户状态。重新启用后需重新登录，保留用户原有业务数据、模型配置和权益记录，停用期间权益有效期继续计算。

### 3.3 专业版权益

`GET /api/v1/admin/memberships?q=demo&limit=20&cursor=…` 按普通账号 `created_at DESC, id DESC` 排序。以普通账号表为主左连接 `PlanMembership`，保证从未开通的用户可以被搜索到。

```json
{"items":[{"user_id":"usr_42","username":"demo","account_status":"active","status":"none","expires_at":null,"version":0}],"next_cursor":null}
```

`account_status` 取 `active | disabled`。`status` 取 `none | active | expired | revoked`。`none` 表示从未开通或历史无权益，`version=0` 保留给不存在的权益记录。权益行状态为 `active` 且到期时间等于或早于当前时刻时，读取派生为 `expired`，无需定时任务。撤销可保留原到期时间供核对，状态应一直为 `revoked` 直到重新开通。`expires_at` 表示权益日期，启用状态需同时满足才能使用。

`POST /api/v1/admin/memberships/{user_id}/actions`

```json
{"action":"grant","duration_days":30,"reason":"开通合作方试用权益","expected_version":0}
```

返回 `{"membership": AdminMembership}`，字段与列表项一致，版本递增。

| 动作 | 允许的条件 | 写入 |
| --- | --- | --- |
| `grant` | 启用的普通账号且权益为 `none / expired / revoked` | 套餐为 `pro`，从服务端当前时刻开始。 |
| `extend` | 启用的普通账号且权益为 `active` | 保留开始时间，从当前到期时刻追加。 |
| `revoke` | 普通账号且权益为 `active` | 立即置为 `revoked`，允许撤销已停用账号的有效期限。 |

开通和续期的 `duration_days` 仅支持数值 30、90，每天 86,400 秒。撤销请求省略该字段。统一复用现有专业版权益判断，撤销、停用或到期后阻止新增付费 Skill 导入及继续使用专业版平台模型；本人已导入的 Skill、个人 API 配置和历史数据继续按原有归属规则管理。管理员继续使用部署预配模型，既有管理员权益逻辑照常运行。

当前 `/api/v1/plans/upgrade-requests` 首次有效申请会激活 30 天权益。沿用现有申请入口和同账号同套餐幂等语义，共用同一权益记录与版本写入事务。已有效的权益不得被旧入口缩短。撤销不得因重复领取已有申请而自动恢复。当前交接不增加审核或支付流程。

### 3.4 平台模型

`GET /api/v1/admin/models?limit=20&cursor=…`。按能力 `text / vision / image` 顺序再按 ID 排序。

```json
{"items":[{"id":"platform:text:default","label":"平台默认文本模型","provider_label":"已配置服务商","capability":"text","status":"available"}],"next_cursor":null}
```

`id` 在列表范围内稳定且唯一，`label` 与 `provider_label` 为可展示名称。使用现有 `platform_model_options()` 和平台能力配置。配置就绪且无已知故障可记 `available`，明确禁用、配置失效或有已知故障记 `unavailable`，缺乏可信状态记 `unknown`。状态来自配置或现有健康信号，页面刷新只读取状态。当前没有记录时返回空列表。本期不提供模型写接口，也不把个人 API 和用户选择放进平台列表。

### 3.5 已有接口 · 模型用量与成本

`GET /api/v1/admin/usage?days=7`。码道当前实现位于 `backend/app/api/v1/admin_v1.py` 和 `backend/app/domain/admin_usage.py`。页面使用 `days=7 | 30 | 90`。服务端也支持 `from`、`to`（`YYYY-MM-DD`，两端均包含，采用北京时间），完整日期区间优先于天数。该接口返回用量对象，不使用列表分页格式。

```json
{
  "demo": false,
  "range": {"from":"2026-11-27","to":"2026-12-03","days":7},
  "totals": {"calls":3,"input_tokens":null,"output_tokens":420,"unpriced_calls":1,"costs":[{"currency":"USD","amount_micros":12500}]},
  "by_day": [{"date":"2026-12-03","calls":3,"input_tokens":null,"output_tokens":420,"costs":[{"currency":"USD","amount_micros":12500}]}],
  "by_user": [{"user_id":"usr_42","username":"demo","calls":3,"input_tokens":null,"output_tokens":420,"costs":[{"currency":"USD","amount_micros":12500}]}],
  "by_capability": [{"capability":"text","calls":3,"input_tokens":null,"output_tokens":420}]
}
```

- 金额使用调用当时记录的入库计费结果。前端将 `amount_micros` 除以 1,000,000 后按原币种分别显示。部分调用缺少价格时提示 `unpriced_calls`，某侧 token 缺值以 `null` 返回并显示「未上报」。
- `by_day` 按日期升序，跳过缺测日。`by_user` 返回调用量最多的 20 个账号，缺失用户名允许 `null`。`by_capability` 使用 `text | vision | image | other`，当前只返回调用次数和 token。数据为空或强制演示时回 `demo:true` 与空分组，前端显示「暂无真实计费数据」。
- 该接口沿用管理端管理员权限边界。账号停用功能落地后统一使用更新后的管理员会话校验和响应缓存策略。

### 3.6 审计日志

`GET /api/v1/admin/audit?q=usr_42&limit=20&cursor=…`，按 `occurred_at DESC, id DESC` 稳定排序。

```json
{"items":[{"id":"audit_42","occurred_at":"2026-12-03T02:00:00Z","actor":"platform-admin","action":"user.disable","target_id":"usr_42","outcome":"success","request_id":"c7f58198-c354-436d-8f2b-442f5b865003"}],"next_cursor":null}
```

动作代码用 `user.enable`、`user.disable`、`membership.grant`、`membership.extend`、`membership.revoke`、`compliance_rule.create`、`compliance_rule.update`。结果取 `success | rejected`。保存授权管理员执行的成功写入和业务拒绝事件，匿名或越权访问进入现有安全日志。内部审计保存操作者不可变 ID、用户名快照、目标、动作、结果、失败码、前后状态或版本、追踪编号。操作原因作为受限内部字段，列表不回传原因。审计记录追加写入，管理页面无删除和改写入口。

## 4. 写入并发与迁移

- 账号和权益变更都要求填写 `reason`。去掉首尾空白后，账号启停需 5–300 字符，权益开通、续期或撤销需 2–300 字符。限制字段与枚举，日志仅保留经批准的必要数据。成功前检查状态和 `expected_version`，条件更新、版本递增、会话撤销和成功审计在同一事务完成。任何一步失败时回滚。服务端在事务内的同一时钟点计算权益状态。
- 首次权益开通使用账号唯一约束，同一账号并发开通只有一次成功。重复提交同一个旧版本不能重复叠加期限。版本冲突返回 409，前端刷新获取最新版本后由操作者重新确认。网络中断后应先读取最终状态。
- 为 `User` 增加启停状态与版本，已有用户回填 `active` 与版本 1。为 `PlanMembership` 增加记录版本，已有行回填 1，同时允许 `revoked`。保留原有效期、外键及每账号唯一约束。新增审计表及查询索引，评估账号和任务统计的索引。迁移应覆盖项目支持的数据库和历史数据，遵循现有迁移机制。
- 合规规则复用 `GET/POST /api/v1/compliance/rules` 与 `PATCH /api/v1/compliance/rules/{rule_id}`。保留读取权限、响应结构、版本冲突与部署只读开关。在写路由增加管理员会话校验，`can_edit` 仅在管理员有效会话与部署允许写入时为真。规则写入和成功审计一起提交。
- 不改变报告、个人模型 API、图片、草稿和 Skill 导入内容按账号归属读取的规则。管理员新获得的仅是本规范定义的后台元数据和管理操作。

## 5. 码道验收清单

| 验收项 | 预期 |
| --- | --- |
| 权限 | 访客和过期会话读写均 401。普通账号、机器与旧版密钥无法读取后台或修改规则。启用中的管理员按规范可访问。 |
| 会话撤销 | 停用普通账号后，其现有浏览器会话不能继续访问，登录被拒。重新启用后新的登录有效，原报告、模型配置和草稿完整。 |
| 权益 | 从未开通可显示、搜索和开通。分别验证 30 天及 90 天、按旧到期续期、即时撤销、到期边界和已停用账号。旧领取入口不得缩短或重复发放。 |
| 并发 | 两个管理员持同一版本提交，只有一个生效，失败返回 409。重放不能叠加期限。模拟审计写入失败时业务写入与会话撤销一同回滚。 |
| 列表与查询 | 边界参数、空结果、过滤和分页通过，游标不会跨搜索使用。时间相同的多条记录顺序稳定。 |
| 模型与隔离 | 状态随部署配置变化，刷新不调用供应商。管理响应及审计无密钥或用户内容，原业务接口仍执行归属隔离。 |
| 用量与成本 | 切换 7、30、90 天请求对应数据。验证空统计、缺失 token、未计价调用、多币种及三个分组。 |
| 审计 | 成功及业务拒绝可追踪到请求编号，操作与最终业务结果一致，账号和权益的旧值与新值可核对。 |
| 页面 | 设置和账号入口仅管理员可见。刷新、分页、状态提示移动端可用。键盘可完成查询与确认，系统减少动态效果生效。 |

在联调环境先验证迁移与角色判断，再部署管理路由及规则写入权限更新。同步更新 `docs/api/openapi.json`、重新生成前端类型，运行服务端权限、事务和端到端回归测试。前端合同见 `frontend/src/api/endpoints/admin.ts`。
