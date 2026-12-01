# 出海罗盘工作台后端交接

工作台已复用现有 API 提供近期报告、表单填报、审阅操作和「小罗盘」问答。码道可按以下优先级独立交付服务端能力，并同步 OpenAPI 与测试。

## P0 按版本核对合规再导出

当前 `POST /api/v1/tasks/{task_id}/export` 先读取任务当前的红黄待处理数，再合并前端通过 `contents` 传入的历史内容。同一任务的历史内容可能对应另一份风险清单。入口在 [tasks_v1.py](../../backend/app/api/v1/tasks_v1.py)，前端调用在 [ExportDialog.vue](../../frontend/src/components/report/ExportDialog.vue)。

- 为导出请求增加可选的 `versions` 字段，格式为 `{ "listing": 2 }`。服务端按任务 ID、段落和版本号取正文。未提供版本的段落继续使用当前版本。
- 为可导出的版本关联其合规快照或不可变的快照引用。按将要导出的内容核验相关快照。历史版本缺少合规快照时，返回明确的业务错误，提示用户恢复版本并重跑合规。
- 保留当前版请求与三个导出格式。旧客户端发送历史 `contents` 时，如果内容不能对应到一份已核实的版本，返回可解释的业务错误。红黄项仍待处理时返回 422，详情保留 `pending` 字段。
- 验收覆盖当前合规通过而历史版未通过、历史版缺快照、版本不存在、版本属于其他任务、选取历史版本成功导出五种情况。核对下载正文和风险快照来自同一次校验所选版本。

## P1 提供可展示的模型调用证据

数据库已有 `llm_call` 表，网关已有写入逻辑。建议按任务书补充 `GET /api/v1/tasks/{task_id}/trace`，报告侧栏可据此展示各段生成证据。相关代码在 [models.py](../../backend/app/storage/models.py) 和 [client.py](../../backend/app/agents/client.py)。

- 返回 `calls` 和 `tools`。调用记录包含段落、能力类型、供应商、模型、提示词版本、耗时、输入与输出 token、结果和时间。未上报的测量值用 `null` 表示。工具证据来自当前任务的实际记录。
- 继续使用统一错误结构。任务不存在时返回 404。遵循任务读取权限，响应仅提供展示所需元数据。
- 验收覆盖真实模式有记录、演示模式调用列表为空、同一任务多个段落、任务不存在，以及响应中不存在密钥、请求头或原始提示词。前端在服务端交付后再接入。

## P1 从失败段重试

当前 `POST /api/v1/tasks/{task_id}/retry` 接收 `from_stage`，执行时从首段重跑。实现位置在 [tasks_v1.py](../../backend/app/api/v1/tasks_v1.py)，进度来自 [stream.py](../../backend/app/api/v1/stream.py)。

- 缺省从任务记录的失败段恢复。合法的起始段使用既有前置结果，保留此前段落的正文、版本、追问和生成时间。在前置结果缺失时返回明确的 409。
- 让演示与真实模式共用恢复规则。同时提交的重复重试只启动一次，返回已有运行状态或 409。继续通过现有 `/stream` 报送状态和段落完成事件。
- 验收覆盖四个阶段分别失败后的恢复、进度推送、前置版本保持、非法起始段及并发重复点击。更新 OpenAPI 后，前端可将通用「重试」改为带段落名称的操作。

## P1 小罗盘问答接口

当前悬浮助手通过 `POST /api/ask` 进行通用问答。聊天留在当前前端会话，关闭面板后可继续。正式接口可增加 `POST /api/v1/ask`，复用同一回答、演示和模型配置逻辑。当前实现见 [ask.py](../../backend/app/api/v1/ask.py)，前端请求封装见 [ask.ts](../../frontend/src/api/endpoints/ask.ts)。

| 项目 | 接口约定 |
| --- | --- |
| 请求 | `question` 为去除首尾空白后 1～200 字符的字符串。`history` 可省略，内容为最近 3 轮已成功问答，最多 6 条，按时间升序排列。每条含 `role`（`user` 或 `assistant`）与非空字符串 `content`。 |
| 成功 | HTTP 200，返回 `{"answer":"…","demo":false}`。`answer` 是用于展示的 Markdown，演示模式返回 `demo: true`。 |
| 失败 | 沿用 v1 统一错误结构。输入无效返回 400，限流返回 429，模型暂不可用或回答为空时返回 503。面向用户的错误信息应可用于直接展示。 |
| 兼容 | 保留 `/api/ask` 的既有请求和响应格式，前端在 v1 完成联调后切换。 |

请求仅包含当前问题与已发送的对话历史。需要报告上下文时，另行约定用户主动选择的任务和段落，以及服务端的访问校验。

验收覆盖首问、三轮上下文、200 字边界、空回答、限流、模型失败及演示模式。核对演示回复的标记和旧路由兼容性。

悬浮快捷入口的帮助与介绍摘要由前端提供。完整内容分别走 `#/help` 和 `#/about`，快捷入口和摘要窗无需调用问答接口。

## P1 竞品链接导入接口

前端已接入 `POST /api/v1/competitors/import` 的请求和预览。用户核对并应用后，导入的资料才会进入表单。当前服务需要实现该路由。前端调用见 [competitors.ts](../../frontend/src/api/endpoints/competitors.ts)。

| 项目 | 接口约定 |
| --- | --- |
| 请求 | `{ "url": "https://shop.example/product/123" }`，接收长度不超过 2048 字符的公开 HTTP 或 HTTPS 商品链接。 |
| 成功 | HTTP 200，返回 `{ "product": { "name": "…", "quote": null, "specs": "…", "selling_points": null } }`。识别到的字段遵守下文对比字段限制。报价和币种必须同时可核实时才返回 `quote`。缺少依据的字段返回 `null` 或省略。 |
| 失败 | 输入或目标无效返回 400。无访问权限返回 403。商品页不存在时用 404 和 `PRODUCT_NOT_FOUND`，与路由未开通的 `NOT_FOUND` 区分。页面无可识别商品资料用 422 和 `PRODUCT_DATA_UNAVAILABLE`，上游不可用或超时返回 502 或 504。沿用统一错误结构与可直接展示的中文提示。 |

服务端只读取公开商品资料。限制网络请求至可访问的公网目标，对重定向应用同样的目标校验，并设置请求时限和响应大小约束。无需传递用户会话或向前端返回整段网页。商品页内容作为待提取数据处理。

提取优先使用网页公开的结构化商品资料。价格绑定页面明确的商品变体、币种与可见报价。价格区间、规格不明或无法核实的字段保留为空。导入失败时前端保留已有资料并允许手动录入。

## P1 竞品对比与 AI 分析接口

`#/compare` 在浏览器内计算差价并展示对比表。用户点击「生成 AI 分析」后，前端向 `POST /api/v1/competitors/compare` 发送当前对比快照和 `analyze: true`。服务端需要实现该路由。页面见 [CompetitorCompare.vue](../../frontend/src/views/CompetitorCompare.vue)。

| 项目 | 接口约定 |
| --- | --- |
| 请求 | `own_product` 为自家商品，`competitors` 为 1–4 个竞品，保留录入顺序。每项含必填的 `name`，以及可选的 `quote`、`specs`、`selling_points` 和 `source_url`。前端以 `analyze: true` 请求 AI 分析。 |
| 字段约束 | `name` 去除首尾空白后为 1–100 字符。`specs` 和 `selling_points` 各最多 240 字符。`source_url` 为最多 2048 字符的 HTTP 或 HTTPS 链接，仅用于展示来源。 |
| 报价 | `quote` 缺失时为 `null`。有效报价使用 `{ "amount_minor": 2490, "currency": "USD" }`，金额为整数最小货币单位且允许为 0。首版币种为 USD、EUR、GBP、JPY、CAD、AUD、CNY、HKD。JPY 使用整数日元，其余按两位小数转换。 |
| 成功响应 | HTTP 200，返回 `own_product`、有序 `comparisons` 和 `demo`。每项包含原竞品资料 `competitor` 及价差 `price_difference`。请求分析时同时返回 `analysis`。 |
| 分析结构 | `analysis.summary` 为简短总览。`analysis.strengths` 与 `analysis.opportunities` 为数组，每项包含 `title`、`detail` 和 `evidence`。`analysis.caveats` 为待核实事项的字符串数组。允许空数组。 |
| 证据结构 | 每条 `evidence` 含整数 `product_index` 和 `field`，自家商品下标为 0，竞品按录入顺序从 1 定位。字段可用 `quote`、`specs`、`selling_points`，引用须对应实际提供的内容。 |
| 价差 | `price_difference` 包含 `status` 和 `delta_minor`。两条有效同币种报价返回 `status: "comparable"`，`delta_minor` 是竞品金额减自家金额，正值表示自家更低，0 表示同价。币种不同返回 `currency_mismatch`，任一报价缺失返回 `missing_quote`，这两种状态的 `delta_minor` 均为 `null`。 |
| 失败 | 沿用 v1 统一错误结构。字段或数量不合法返回 400，并在 `details` 中给出字段路径，例如 `competitors[1].quote`。模型暂不可用或分析为空返回 503，限流返回 429。 |

分析只依赖本次已核对的资料与计算结果。证据不足时写入待核实事项。`source_url` 用于引用，分析请求无需再次读取来源页。演示响应使用 `demo: true`。接口按项目既有的授权、限流和模型配置规则接入。

验收覆盖局部字段导入、价格与币种缺失、非商品链接、上游拒绝与超时。对比覆盖空名称、数量上下限、零价、精确小数、JPY 整数、同价、缺报价和跨币种。分析覆盖证据索引、缺失依据、模型失败、演示标记及旧响应不会覆盖新快照。
