# 出海罗盘工作台后端交接

工作台已复用现有 API 提供近期报告、表单填报、审阅操作和「小罗盘」问答。码道可按以下优先级独立交付服务端能力，并同步 OpenAPI 与测试。

后台管理的页面、API、权限、迁移与验收见 [码道后台管理实现规范](admin-console-handoff.md)。

商品链接填表与分市场文案、生图的字段、Skill 和验收见 [分市场生成交接](market-localization-handoff.md)。

## 码道联调协议（2026-12-02）

适用于 SailCompass 当前前端。以下状态以工作区源码和 [OpenAPI](../api/openapi.json) 为准。已注册表示代码具备相应入口，真实来源是否可用仍取决于部署配置与数据授权。

### HTTP 和会话

- 前端通过同源 `/api/v1` 访问。JSON 请求用 `application/json`，上传用 `multipart/form-data` 的单个 `file` 字段，由浏览器生成边界。每个请求携带 `X-Request-ID` 供追踪。账号态沿用会话 Cookie，配置了旧客户端兼容时可以携带既有 `X-App-Key`。
- 失败响应为 `{"error":{"code":"VALIDATION_ERROR","message":"请求参数不合法","details":{}}}`。`code` 供程序分流，`message` 可直接展示，`details` 提供字段或业务状态。业务校验与 FastAPI 参数校验分别可返回 400 和 422。接口未部署与数据确实无结果使用各自的 HTTP 语义，有效的空列表返回 200。
- 登录态失效使用 401 `SESSION_EXPIRED`，前端据此清理会话。普通账号和管理员的报告、图集及派生操作都按当前账号归属校验，越权访问和记录不存在统一返回 404。访客只读取现有匿名演示范围。旧客户端兼容沿用既有边界。

### 页面与接口

| 功能 | 前端实际调用 | 返回要点 |
| --- | --- | --- |
| 首页指标与趋势 | `GET /api/v1/dashboard/overview?days=7`，支持 7、30、90 | `{demo,metrics,trend}`。每项指标含 `value,change`，未知为 `null`，有效零值为 `0`。 |
| 近期动态与报告模块 | `GET /api/v1/dashboard/activity?limit=2`、`GET /api/v1/tasks?limit=12`、`GET /api/v1/tasks/{task_id}` | 首页动态取 2 条，动态详情页每次取 20 条并使用 `next_cursor`。产品分析、市场洞察、Listing 优化和合规检测复用报告列表和详情。 |
| 搜索、通知与套餐 | `GET /api/v1/search?q=…&limit=8`、`GET /api/v1/notifications?limit=8`、`PATCH /api/v1/notifications/{notification_id}/read`、`GET /api/v1/plans`、`POST /api/v1/plans/upgrade-requests` | 搜索返回 `{results}`，通知返回 `{items,unread_count}`，标记已读提交 `{read:true}`。套餐申请提交 `{plan_id}`，同账号同套餐的在途请求返回同一申请号。 |
| 小罗盘问答 | `POST /api/v1/ask` | 请求 `{question,history}`，历史最多 6 条。返回 `{answer,demo}`。 |
| 一句话填表 | `POST /api/v1/intent/parse` | 请求 `{text}`，限 200 字。非空解析字段和 `inferred` 指明可填内容与推断字段。真实模式 500 修复见下文。 |
| 拍照识别 | `POST /api/v1/images/analyze`、`POST /api/v1/images/analyze-table`、`POST /api/v1/translate/ocr`、`POST /api/v1/certificates/recognize` | 商品图、表格、文档使用 JPG/PNG，证书另支持 PDF。上传上限为 20 MiB。各入口分别返回商品字段、`products`、`text` 或 `fields`；识别结果由用户核对确认。 |
| 报告流和成本 | `GET /api/v1/tasks/{task_id}/stream`、`GET /api/v1/tasks/{task_id}/usage` | 报告流发出 `status`、`section_delta`、`section`、`done`。成本按币种传 `amount_micros`，未知 token 用 `null`，未计价调用计入 `unpriced_calls`。 |
| 竞品分析与品牌 Agent | `POST /api/v1/competitors/import`、`POST /api/v1/competitors/compare`、`POST /api/v1/agents/brand-operations/plan` | 竞品导入提交 `{url}`。竞品分析及品牌方案支持 JSON 或 SSE，增量分别为 `summary_delta` 和 `plan_delta`，增量为 `{text}`，`done` 携带完整的业务 JSON。 |
| 证书查询与人工复核 | `POST /api/v1/certificates/verify`、`POST /api/v1/certificates/reviews` | 查询分别返回 `match` 和 `validity`。登录后可保存复核，成功为 201 `{id,created_at}`。 |
| 销量预测 | `POST /api/v1/sales-forecasts/analyze` | 当前演示版返回 `demo:true`、`sources:[]`，候选的 `estimate:null`。请求和响应字段见[销量预测与选品](#销量预测与选品)。 |

### SSE 及识别等待

- 报告订阅发送 `Accept: text/event-stream`。竞品和品牌提交发送 `Accept: text/event-stream, application/json`，由服务端通过 `Content-Type` 选择流或 JSON。代理即时转发 UTF-8 事件，关闭缓冲。每帧用空行结束，支持注释心跳。已进入流的业务异常通过 `error` 事件返回，响应头发出前的故障用对应的 HTTP 错误。
- 报告 `section_delta.offset` 按 UTF-16 代码单元计。重连首帧可从 0 补发本次生成正文，`done` 发出时应能读到最终任务详情。关闭报告订阅只结束订阅。取消竞品、品牌或识别时，服务端按上游能力停止可取消的请求，保留实际发生的模型计量。
- 拍照识别保持单次 HTTP 请求和现有 JSON 回包。前端等待 900 毫秒后显示 Toast，展示 3.6 秒后自动收起，完成、失败、换图或取消也会清理当前提示。提示计时独立于请求，原位进度与成功、失败状态依据实际响应更新。

### 本轮待补

1. **历史版本导出联调。** 服务端已接受 `versions` 并按匹配的合规快照校验，当前前端的「导出本版」仍传 `contents`。下一步由前端联调方将选择的版本号传进 `POST /api/v1/tasks/{task_id}/export`，例如 `{"format":"pdf","sections":["listing"],"versions":{"listing":2}}`。服务端从快照确定正文和风险状态，缺快照、版本缺失和风险待处理分别返回 422 `MISSING_COMPLIANCE_SNAPSHOT`、`VERSION_NOT_FOUND`、`COMPLIANCE_PENDING`。保留既有导出格式兼容。
2. **证书官方来源接入。** 已注册的查询目前回退到 `unverified`、`unknown`、`record:null`、`sources:[]`。登录用户即使收到 `demo:false`，也须依据 `match`、`validity` 和证据判断状态。请先接入有授权的官方来源，再启用确定结论。联调时统一报告上下文和查询记录的归属校验，包括访客引用私有报告、过期会话和复核引用不同证书的查询记录。
3. **真实销量数据。** 演示版已注册。待接入有授权的成交样本后，再返回可回查的 `sources` 和有依据的 `estimate`。只有搜索热度或榜单等市场信号时保留 `estimate:null`。真实模式的预测起止日期以目标市场本地日期为准，当前演示实现使用 UTC+8。真实连接器不可用时按下文约定处理。
4. **首页和草稿。** 入场等待浏览器完成加载并有连续可见帧，右上角的重播按钮走同一浏览器流程，遵循系统「减少动态效果」设置。识图提示、按钮、卡片和弹窗的动画由前端实现。草稿继续使用当前浏览器存储，用户提交后才走现有 `POST /api/v1/tasks`。这两项无需新增 HTTP 接口。

### 一句话填表的真实模型解析修复（码道）

本地服务日志已确认 `POST /api/v1/intent/parse` 的 500 源于 `backend/app/domain/intent.py` 的 `_normalize()` 引用了未定义的 `_clean_str`。同一文件的模型调用异常和无法解析 JSON 分支还引用了未定义的 `_empty_result`。演示路径走规则解析，单测只覆盖演示路径时不会察觉这两处缺失。

在现有领域模块恢复以下两个函数。保持路由及返回字段，继续使用现有品类、平台、市场与语言枚举检查。`note` 沿用 `FAIL_NOTE`，异常信息及供应商凭据不得返回浏览器。

```python
def _clean_str(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _empty_result(note: str) -> dict:
    return {
        "intent": "consult",
        "product": "",
        "category": "",
        "platform": "",
        "market": "",
        "languages": [],
        "selling_points": "",
        "params": "",
        "note": note,
        "inferred": [],
    }
```

验收时在非演示请求中模拟模型返回 JSON，输入「我要卖一加蓝牙耳机到美国亚马逊」，确认返回 `generate`、商品名「一加蓝牙耳机」、`Amazon` 和「美国」。分别覆盖模型异常、模型返回无效 JSON、字段含非字符串以及前后空白，验证可控返回与字段清洗。演示模式和 200 字校验保持通过。前端遇到 5xx 或网络错误时，可依据已有目录和句子明确表达的商品、目标市场和平台，经用户点击确认后只补填空白字段。

### 联调验收

- 用两个账号和访客分别验证列表、报告详情、订阅、导出、成本、证书上下文及图集的可见范围，覆盖已过期会话。
- 各跑一次快识别、慢识别、取消和错误。确认 Toast 消失后请求仍可继续，迟到响应不会写入已更换的图片。
- 用相同请求分别验收 SSE 和 JSON，覆盖中文及表情在网络分片处的解析、最终正文一致性、终态前断流和用户取消。确认一次提交对应一次模型调用。
- 比对首页空数据、零值和演示状态。验收销量演示和真实来源缺失、证书无记录与来源不可用、历史版缺合规快照或快照仍有待处理风险。
- 码道交付时更新 [OpenAPI](../api/openapi.json)，提供可复现的请求与响应、变更文件以及实际测试结果。明确需要配置的来源和权限，密钥通过部署配置注入。

## P0 按版本核对合规再导出

当前服务端在收到 `versions` 时按历史正文和对应合规快照校验。旧 `contents` 路径仍使用任务当前的红黄待处理数，前端的「导出本版」尚走这一路径。入口在 [tasks_v1.py](../../backend/app/api/v1/tasks_v1.py)，前端调用在 [ExportDialog.vue](../../frontend/src/components/report/ExportDialog.vue)。

- 将前端选择的版本号接入既有的可选 `versions` 字段，格式为 `{ "listing": 2 }`。服务端按任务 ID、段落和版本号取正文。未提供版本的段落继续使用当前版本。
- 为可导出的版本关联其合规快照或不可变的快照引用。按将要导出的内容核验相关快照。历史版本缺少合规快照时，返回明确的业务错误，提示用户恢复版本并重跑合规。
- 保留当前版请求与三个导出格式。旧客户端发送历史 `contents` 时，如果内容不能对应到一份已核实的版本，返回可解释的业务错误。红黄项仍待处理时返回 422，详情保留 `pending` 字段。
- 验收覆盖当前合规通过而历史版未通过、历史版缺快照、版本不存在、版本属于其他任务、选取历史版本成功导出五种情况。核对下载正文和风险快照来自同一次校验所选版本。

## P1 提供可展示的模型调用证据

服务端已注册 `GET /api/v1/tasks/{task_id}/trace`，按任务读取 `llm_call` 和工具记录。报告侧栏当前接入的是成本汇总 `/usage`。需要展示逐次生成证据时，可另行接入 `/trace`。相关代码在 [tasks_v1.py](../../backend/app/api/v1/tasks_v1.py) 和 [client.py](../../backend/app/agents/client.py)。

- 返回 `calls` 和 `tools`。调用记录包含段落、能力类型、供应商、模型、提示词版本、耗时、输入与输出 token、结果和时间。未上报的测量值用 `null` 表示。工具证据来自当前任务的实际记录。
- 继续使用统一错误结构。任务不存在时返回 404。遵循任务读取权限，响应仅提供展示所需元数据。
- 验收覆盖真实模式有记录、演示模式调用列表为空、同一任务多个段落、任务不存在，以及响应仅含允许展示的业务元数据。

## P1 从失败段重试

当前 `POST /api/v1/tasks/{task_id}/retry` 优先使用显式 `from_stage`，可依次回退到失败段、记录的阶段和首段。成功响应包含 `{task,from_stage}`。实现位置在 [tasks_v1.py](../../backend/app/api/v1/tasks_v1.py)，进度来自 [stream.py](../../backend/app/api/v1/stream.py)。

- 缺省从任务记录的失败段恢复。合法的起始段使用既有前置结果，保留此前段落的正文、版本、追问和生成时间。在前置结果缺失时返回明确的 409。
- 让演示与真实模式共用恢复规则。同时提交的重复重试只启动一次，返回已有运行状态或 409。继续通过现有 `/stream` 报送状态和段落完成事件。
- 验收覆盖四个阶段分别失败后的恢复、进度推送、前置版本保持、非法起始段及并发重复点击。更新 OpenAPI 后，前端可将通用「重试」改为带段落名称的操作。

## 四步串行报告与末段合规核验

新建报告继续走 `POST /api/v1/tasks`。由服务端将新任务持久化为 `workflow_version: 2`，并在创建、详情、列表、重试的任务快照中返回版本。旧任务按已有流程读取和重试。新版前端以服务端版本字段作为流程切换依据。

| 顺序 | 段落键 | 输入与产出 |
| --- | --- | --- |
| 1. 产品分析 | `product` | 基于用户确认的产品资料生成分析，区分已提供的规格、可支持的卖点和待确认项，写入正文和版本。 |
| 2. 市场洞察 | `insight` | 读取产品分析和市场上下文，给出带来源或假设标记的结论。市场机会评分仍由该段结果计算，作为报告指标。 |
| 3. Listing 优化 | `listing` | 读取产品分析、市场洞察及平台、语言信息，生成上架文案，保留销售承诺的可核验依据。 |
| 4. 合规检测 | `compliance` | 对照原始资料、平台和目标市场规则，逐项核验前三段的**实际正文与版本**。核查产品规格、卖点和认证依据，核查市场范围、数据来源和结论，核查 Listing 承诺、用词和平台要求。把跨段矛盾写入风险明细。 |

每段成功落库后才启动下一段。使用现有 SSE 推送 `status`、`section_delta`、`section` 和 `done`，新版的阶段键按上表顺序。失败时停止后续阶段并在任务详情中返回失败段，重试从该段起按顺序重算后续段落，前置段缺失返回 409。新版的最后一段同时承接原交叉质检的一致性要求，完成时只产生四个段落。

任务详情的 `sections` 返回 `product`、`insight`、`listing`、`compliance` 的正文字段，尚未生成时为 ""。保留现有 `compliance_rows` 和红黄风险处理接口。新增 `compliance_review`，格式如下。

```json
{
  "state": "current",
  "checks": {
    "product": {"status": "pass", "summary": "规格与已提交资料一致。", "version": 1},
    "insight": {"status": "manual_review", "summary": "市场销量结论缺少可回查来源。", "version": 1},
    "listing": {"status": "risk", "summary": "保温时长承诺缺少检测依据。", "version": 2}
  }
}
```

- `state` 取 `pending`、`current` 或 `stale`。初次核验前返回 `pending` 与空 `checks`。三段均有有效结论且对应当前版本时返回 `current`。各检查提供非空摘要和被核验的正整数版本号，`status` 取 `pass`、`risk` 或 `manual_review`。证据不足时标记需人工核验，并把待核验问题加入风险明细。
- 新版复用原有段落追问、改写和版本接口，增加 `product` 段支持。前三段任一正文重写、回退或重试重算后，在同一事务将核验状态设为 `stale` 并标记 `compliance` 待复核。前端在报告中显示「待复核」与「重新核验前三步」。
- `POST /api/v1/tasks/{id}/compliance/recheck` 重新读取前三段当前版本和生效规则集。保留现有响应 `{rows,preserved}`。风险行、四段版本快照及三个检查结果一起保存。核验期间如果任一输入版本变化，保持待复核并返回 409，前端可重试。按风险来源与判定依据稳定识别同一项，只有含义未变的风险才复用处理状态。
- 新版导出时服务端根据所选 `sections` 与可选 `versions` 解析实际正文版本。校验产品分析、市场洞察、Listing 与合规三项核验对应同一份快照，并继续校验红黄待处理项。当前版等待合规核验完成后可导出，历史版以匹配历史快照为准，缺失匹配返回 422。新版正文由服务端按版本读取。
- 联调验证四次生成的先后顺序、最后一步的三份真实输入和版本、任一步失败后的停止与重试、三项核验状态、改写后待复核、重核验期的并发改写拒绝、旧报告读取、版本不匹配时导出受阻。

## P1 小罗盘问答接口

当前悬浮助手通过 `POST /api/v1/ask` 进行通用问答。聊天留在当前前端会话，关闭面板后可继续。服务端实现见 [ask_v1.py](../../backend/app/api/v1/ask_v1.py)，前端请求封装见 [ask.ts](../../frontend/src/api/endpoints/ask.ts)。

| 项目 | 接口约定 |
| --- | --- |
| 请求 | `question` 为去除首尾空白后 1～200 字符的字符串。`history` 可省略，内容为最近 3 轮已成功问答，最多 6 条，按时间升序排列。每条含 `role`（`user` 或 `assistant`）与非空字符串 `content`。 |
| 成功 | HTTP 200，返回 `{"answer":"…","demo":false}`。`answer` 是用于展示的 Markdown，演示模式返回 `demo: true`。 |
| 失败 | 沿用 v1 统一错误结构。输入无效返回 400，限流返回 429，模型暂不可用或回答为空时返回 503。面向用户的错误信息应可用于直接展示。 |
| 兼容 | `/api/ask` 保留既有请求和响应格式，当前前端使用 v1。 |

请求仅包含当前问题与已发送的对话历史。需要报告上下文时，另行约定用户主动选择的任务和段落，以及服务端的访问校验。

验收覆盖首问、三轮上下文、200 字边界、空回答、限流、模型失败及演示模式。核对演示回复的标记和旧路由兼容性。

悬浮快捷入口的帮助与介绍摘要由前端提供。完整内容分别走 `#/help` 和 `#/about`，快捷入口和摘要窗无需调用问答接口。

## P1 竞品链接导入接口

自家商品和竞品共用已注册的 `POST /api/v1/competitors/import`。用户核对并应用后，导入的资料才会进入表单。前端调用见 [competitors.ts](../../frontend/src/api/endpoints/competitors.ts)。

| 项目 | 接口约定 |
| --- | --- |
| 请求 | `{ "url": "https://shop.example/product/123" }`，接收长度不超过 2048 字符的公开 HTTP 或 HTTPS 商品链接。 |
| 成功 | HTTP 200，返回 `{ "product": { "name": "…", "quote": null, "specs": "…", "selling_points": null } }`。识别到的字段遵守下文对比字段限制。报价和币种必须同时可核实时才返回 `quote`。缺少依据的字段返回 `null` 或省略。 |
| 失败 | 输入或目标无效返回 400。无访问权限返回 403。商品页不存在时用 404 和 `PRODUCT_NOT_FOUND`，与路由未开通的 `NOT_FOUND` 区分。页面无可识别商品资料用 422 和 `PRODUCT_DATA_UNAVAILABLE`，上游不可用或超时返回 502 或 504。沿用统一错误结构与可直接展示的中文提示。 |

服务端只读取公开商品资料。限制网络请求至可访问的公网目标，对重定向应用同样的目标校验，并设置请求时限和响应大小约束。无需传递用户会话或向前端返回整段网页。商品页内容作为待提取数据处理。

提取优先使用网页公开的结构化商品资料。价格绑定页面明确的商品变体、币种与可见报价。价格区间、规格不明或无法核实的字段保留为空。导入失败时前端保留已有资料并允许手动录入。

### 报价提取修复（码道）

当前后端把 HTML 最前面的 60,000 字符交给模型抽取。页面后部或只在公开商品数据中提供的有效报价可能遗漏。按以下约定补齐既有导入接口。

1. 从安全抓取器已返回的完整响应中，在模型输入截断前解析公开 JSON-LD `Product.offers` 和成对的商品价格元标签。可可靠定位时也可提取当前变体的可见实际售价。结构化字段需指向同一商品和同一变体。
2. 只接受可核实的固定售价和明确币种，按十进制定点转换至 `amount_minor`，区分 JPY 无小数和其余支持币种两位小数。结构化价格来源冲突时以可验证的当前实际售价为准。对区间、划线价、券后条件价、变体未确定、隐藏售价或不支持的币种返回 `quote: null`。
3. 保留现有返回字段和安全抓取边界。报价缺失时仍返回已识别的其他字段。演示数据继续返回 `demo: true`，前端会标记为演示资料。
4. 使用离线 HTML 固定样例验收，包括价格落在字符截断点之后、正常固定报价、JPY、合法零值、多个变体不同价、仅价格区间、价格动态隐藏和未识别币种。有效报价应能在两个导入入口的核对预览中勾选，并填写金额与币种。

### 商品中英对照

竞品对比的商品卡片调用既有 `POST /api/v1/translate`。请求使用 `doc_type: "商品资料"`、`languages: ["English"]`，原文只包含已填写的商品名称、核心规格与主要卖点，要求保留品牌、型号、数字及单位。英文段以二级标题 `English` 起始，其下用三级标题 `中文对照` 标注中文段。两段用于查看对照，表单原文、报价、来源和对比提交值均使用现有数据。若返回演示数据或缺少一侧译文，显示相应提示。

## P1 竞品对比与 AI 分析接口

`#/compare` 在浏览器内计算差价并展示对比表。用户点击「生成 AI 分析」后，前端向已注册的 `POST /api/v1/competitors/compare` 发送当前对比快照和 `analyze: true`。页面见 [CompetitorCompare.vue](../../frontend/src/views/CompetitorCompare.vue)。

| 项目 | 接口约定 |
| --- | --- |
| 请求 | `own_product` 为自家商品，`competitors` 为 1–4 个竞品，保留录入顺序。每项含必填的 `name`，以及可选的 `quote`、`specs`、`selling_points` 和 `source_url`。前端以 `analyze: true` 请求 AI 分析。可选 `report_context` 见下节。 |
| 字段约束 | `name` 去除首尾空白后为 1–100 字符。`specs` 和 `selling_points` 各最多 240 字符。`source_url` 为最多 2048 字符的 HTTP 或 HTTPS 链接，仅用于展示来源。 |
| 报价 | `quote` 缺失时为 `null`。有效报价使用 `{ "amount_minor": 2490, "currency": "USD" }`，金额为整数最小货币单位且允许为 0。首版币种为 USD、EUR、GBP、JPY、CAD、AUD、CNY、HKD。JPY 使用整数日元，其余按两位小数转换。 |
| 成功响应 | HTTP 200，返回 `own_product`、有序 `comparisons` 和 `demo`。每项包含原竞品资料 `competitor` 及价差 `price_difference`。请求分析时同时返回 `analysis`。 |
| 分析结构 | `analysis.summary` 为简短总览。`analysis.strengths` 与 `analysis.opportunities` 为数组，每项包含 `title`、`detail` 和 `evidence`。`analysis.caveats` 为待核实事项的字符串数组。允许空数组。 |
| 证据结构 | 每条 `evidence` 含整数 `product_index` 和 `field`，自家商品下标为 0，竞品按录入顺序从 1 定位。字段可用 `quote`、`specs`、`selling_points`，引用须对应实际提供的内容。 |
| 价差 | `price_difference` 包含 `status` 和 `delta_minor`。两条有效同币种报价返回 `status: "comparable"`，`delta_minor` 是竞品金额减自家金额，正值表示自家更低，0 表示同价。币种不同返回 `currency_mismatch`，任一报价缺失返回 `missing_quote`，这两种状态的 `delta_minor` 均为 `null`。 |
| 失败 | 沿用 v1 统一错误结构。字段或数量不合法返回 400，并在 `details` 中给出字段路径，例如 `competitors[1].quote`。模型暂不可用或分析为空返回 503，限流返回 429。 |

分析使用本次已核对的对比资料、差价及用户选择纳入的报告上下文。证据不足时写入待核实事项。`source_url` 用于引用，分析请求无需再次读取来源页。演示响应使用 `demo: true`。接口按项目既有的授权、限流和模型配置规则接入。

验收覆盖局部字段导入、价格与币种缺失、非商品链接、上游拒绝与超时。对比覆盖空名称、数量上下限、零价、精确小数、JPY 整数、同价、缺报价和跨币种。分析覆盖证据索引、缺失依据、模型失败、演示标记及旧响应不会覆盖新快照。

## P1 报告工作台导入竞品对比

工作台草稿在浏览器会话中传到竞品对比。报告详情入口带任务 ID 跳转，复用已载入的任务或 `GET /api/v1/tasks/{task_id}`。商品名称映射 `info.product`，规格映射 `info.params`，卖点映射 `info.selling_points`。类目、平台、市场、语言及已有四段正文可在竞品页查看。报告资料没有报价来源，报价留空。

勾选「将来源报告内容纳入本次 AI 分析」后，前端在对比请求中增加 `"report_context": {"task_id":"task-123"}`。服务端使用与任务详情一致的权限读取当前保存版报告，将四段已有正文及适用的报告元数据作为补充上下文。仅接收任务 ID，按模型上下文预算裁剪正文，报告内容作为数据处理。商品名称、报价和规格以对比表的确认值为准。证据索引继续面向请求中的商品字段。任务不存在或不可见时返回统一结构的 404。演示报告上下文须沿用演示约束并返回 `demo: true`。

验收覆盖工作台未生成草稿导入、报告详情跳转、刷新竞品页重取报告、可见性错误、未勾选时省略字段及勾选后读取更新后的保存版本。同一请求内核对填入内容和 AI 结果采用的资料来源。

## P1 报告模型成本统计

`GET /api/v1/tasks/{task_id}/usage` 使用与任务详情相同的读取范围。前端在报告展开「模型成本统计」时调用，任务状态变化时刷新，也支持手动刷新。后端从 `llm_call` 汇总实际收到的用量和已保存的计费快照。示例响应如下。

```json
{
  "demo": false,
  "totals": {
    "calls": 2,
    "input_tokens": 1440,
    "output_tokens": 606,
    "unpriced_calls": 1,
    "costs": [{"currency": "USD", "amount_micros": 1840}]
  },
  "breakdown": [
    {
      "section": "insight",
      "calls": 2,
      "input_tokens": 1440,
      "output_tokens": 606,
      "unpriced_calls": 1,
      "costs": [{"currency": "USD", "amount_micros": 1840}]
    }
  ]
}
```

- `breakdown` 每段最多一行，段落值为 `insight`、`listing`、`compliance`、`quality`，未归段的调用用 `null`。统计同一任务下的调用，包括发生实际调用的重试。供应商计费事件需要可去重。
- `input_tokens` 与 `output_tokens` 为该维度完整上报的合计。部分或全部调用未上报时，对应合计为 `null`。现有存量的 0 可能代表缺值，确认含义后再纳入。
- 费用使用 ISO 4217 币种和整数百万分之一货币单位，按币种分别聚合。明确的 0 元可以返回 0。无定价或无必要用量时计入 `unpriced_calls`，无金额可汇总时返回空数组。优先采用供应商计费数据，按价格计算时保留发生时适用的价格快照。
- 纯演示任务返回 `demo: true`，调用次数为 0、费用数组为空。同一任务从真实切换为演示后，先前已发生的真实费用仍可见。任务无记录仍返回合法结构。任务不存在时返回统一结构 404。
- 服务端先读取明确包含币种及整数百万分之一货币单位的 `usage.billing`，格式为 `{"currency":"USD","amount_micros":1840}`。供应商没有提供该数据时，可通过 `LLM_TEXT_PRICING_JSON` 按供应商主机名和模型配置输入、输出费率。例子见 `.env.example`。网关不支持流式用量参数时可设置 `LLM_STREAM_INCLUDE_USAGE=0`。
- 单次流式生成仅落一条调用记录，流断开时落库已收到的用量。报告生成、改写、追问、重新质检、重新体检，以及明确使用该报告上下文的竞品分析计入该报告。

验收覆盖演示模式、真实零价、无账单、中途失败、发生计费的重试、未上报 Token、多币种以及未授权任务。

## P1 合规规则库可视化编辑

入口在设置及报告的合规区。现有种子来自 `backend/app/compliance_words.json`，首版迁移平台禁用词、平台风险词、市场认证和类目风险。对应前端见 [ComplianceRules.vue](../../frontend/src/views/ComplianceRules.vue)。

| 接口 | 请求与响应 |
| --- | --- |
| `GET /api/v1/compliance/rules` | 200，`{ "rules": [Rule], "can_edit": true }`。首版返回允许访问范围内的完整规则列表，含停用记录，支持前端本地筛选。只读权限返回 `can_edit: false`。 |
| `POST /api/v1/compliance/rules` | 提交 `kind`、`value`、`platform`、`market`、`category`、`enabled`。201，返回 `{ "rule": Rule }`。 |
| `PATCH /api/v1/compliance/rules/{rule_id}` | 同一数据结构加 `expected_revision`。200，返回更新后的 `{ "rule": Rule }`。启用和停用通过 `enabled` 同一字段操作。 |

`Rule` 由提交字段、稳定字符串 `id`、正整数 `revision` 组成。所有可空范围字段仍出现在响应中。去除首尾空白后，`value` 为 1–120 字符，范围字段为 1–100 字符。

| `kind` | 含义和适用范围 |
| --- | --- |
| `banned_word` | 禁用词，需要 `platform`。 |
| `risky_word` | 风险词，需要 `platform`。 |
| `certification` | 认证要求，需要 `market`，`category: null` 表示既有市场默认规则。 |
| `category_risk` | 类目风险，需要 `category`。 |

不适用的范围字段为 `null`。服务端校验重复规则和管理权限。版本检查、修改、审计同事务完成。每次修改递增版本。版本冲突返回 409 与 `RULE_REVISION_CONFLICT`。同类型、同范围的重复条目返回 409 与 `RULE_DUPLICATE`。字段校验失败返回 400，写入无权限返回 403，规则不存在返回 404。错误沿用统一结构，提供可展示的中文 `message`。

将启用规则接入生成报告与重新体检使用的规则读取层。每次体检固定使用同一规则集版本，持久化快照及版本引用，已有报告和历史快照继续保留原体检结果。迁移需要可重复执行，既有默认覆盖顺序延续。核对只读访问、并发编辑冲突、启停对下一次体检的影响、默认认证回退、重复提交，以及字段重新分类后的校验。

## P1 流式输出

报告与竞品分析均使用 UTF-8 SSE。线上代理及应用需即时刷新事件，使用 `Content-Type: text/event-stream`、`Cache-Control: no-cache`、`X-Accel-Buffering: no`。按现有约定鉴权，允许请求携带 `X-App-Key` 和 `X-Request-ID`。事件用 JSON `data`，空行结束，可用 `: ping` 心跳维持长连接。

### 报告正文预览

沿用 `GET /api/v1/tasks/{task_id}/stream` 的 `status`、`section`、`done` 三种事件，在活跃段落生成正文时增加以下帧。

```text
event: section_delta
data: {"section":"insight","offset":0,"text":"目标市场"}

event: section_delta
data: {"section":"insight","offset":4,"text":"需求出现增长。"}

```

- `section` 与四段 key 一致。`offset` 使用已发送段落正文的 UTF-16 代码单元数，与前端 JS 字符串长度一致。首次完整前缀使用 0，之后发送连续追加片段。客户在任务进行时进入，首帧从 0 发送该次生成的已累积前缀。
- 片段来自当前运行，重试或从指定段恢复须隔离旧任务尝试的数据。连接结束不影响已受理的报告任务运行。同一个任务的并发浏览器可独立订阅。
- `section` 在完整段落持久化后发出。`done` 在最终成功或失败快照可从任务详情读到后发出。前端把片段标为实时预览，以保存的正文替换，断线后以 1.5 秒间隔读取任务快照。旧服务只发三类进度事件也能运行。

### 竞品 AI 分析

沿用 `POST /api/v1/competitors/compare`，前端发送 `Accept: text/event-stream, application/json`。支持 SSE 的服务可返回事件流，接受 JSON 的既有服务可继续返回原 JSON。同一请求只执行一次 AI 分析。

| 事件 | JSON 结构和时序 |
| --- | --- |
| `summary_delta` | `{"text":"本次自家报价…"}`，顺序追加简短总览。 |
| `done` | 完整的现有对比 JSON 响应，含 `analysis` 和 `demo`。前端用最终总览和结构化分析替换片段。 |
| `error` | `{"error":{"code":"ANALYSIS_FAILED","message":"分析中断，请重试。"}}`，用于响应头已发出后的失败，之后结束流。响应头发送前的校验错误继续返回 HTTP 错误。 |

客户端主动停止或离开页面时关闭请求。服务端应停止可取消的上游生成并保留实际计费记录。前端不会自动重发分析请求。验收覆盖中文和表情跨网络分片、心跳、前缀补发、终态持久化时序、断线后轮询、旧 JSON 模式、终态前断流、主动停止及切换任务后的数据隔离。服务端落地后同步更新 `docs/api/openapi.json`。

## P1 拍摄文档翻译

翻译页已接入 `POST /api/v1/translate/ocr`。该接口只对单页照片做 OCR。前端允许用户修改识别文字，确认后写入或换行追加到原文，再走现有 `POST /api/v1/translate`。多页按拍摄顺序逐页追加，译文仍沿用目标语言分节、术语要求和中文对照。前端接口在 [photoIntake.ts](../../frontend/src/api/endpoints/photoIntake.ts)。

| 项目 | 契约 |
| --- | --- |
| 请求 | `multipart/form-data`，单个 `file` 字段。接收 JPG 或 PNG，最大 20 MiB，图片内容不能为空。 |
| 成功 | HTTP 200，`{ "text": "1. 安装说明\n型号 SC-120\n电压 220 V", "warnings": [], "demo": false }`。`text` 按页面阅读顺序返回，保留必要换行与表格行列关系。 |
| 文本长度 | 按 Unicode 码点计，单页最多 12,000 字。识别到更长内容时返回 422 与 `DOCUMENT_TOO_LONG`，提示分开拍摄。前端按同一规则检查合并后的待翻译原文。 |
| 低置信内容 | `warnings` 提供可直接展示的中文提醒，例如「右下角批次号不清楚」。从图片确实可读的原文中提取，用「［无法辨认］」标注缺字，保留型号、数字、计量单位和认证编号。 |
| 无可读文字 | HTTP 422，错误码 `DOCUMENT_TEXT_UNAVAILABLE`。提示用户拍清整页，尽量减少反光和阴影。 |

识别阶段使用配置的视觉模型或项目选定的 OCR 服务。演示模式用预置文字并明确返回 `demo: true`。验收覆盖中英文混排、完整型号和认证编号、横竖照片、表格行序、低清或无文字、上限边界，以及 OCR 成功后由现有翻译接口完成指定语言的翻译。

## P1 拍商品资料表自动填报

报告工作台「拍照填表 → 商品资料表」已接入 `POST /api/v1/images/analyze-table`。商品外观识图继续使用 `POST /api/v1/images/analyze`。表格识别接口接收和文档 OCR 相同的单张 `file`。可识别横向多商品表和纵向单商品的键值表。返回结构示例：

```json
{
  "products": [
    {
      "label": "第 2 行 · SC-120 保温杯",
      "fields": {
        "product": "SC-120 保温杯",
        "params": "容量：500 mL\n材质：316 不锈钢",
        "platform": "Amazon",
        "languages": ["English"]
      },
      "uncertain": ["platform"],
      "evidence": {
        "product": "产品名称：SC-120 保温杯",
        "params": "容量 500 mL；杯体 316 不锈钢"
      }
    }
  ],
  "warnings": [],
  "demo": false
}
```

- `products` 按表格顺序返回。每一项只包含同一商品的资料，`label` 尽量使用可辨认的行号、SKU 或名称以供选择。单次最多返回 20 项，超出时在 `warnings` 提示分区拍摄。合并单元格的公共资料只在适用范围明确时用于相关行。
- `fields` 允许 `product`、`selling_points`、`params`、`category`、`platform`、`market`、`languages`。除了语言数组，其余为字符串。缺失、跨行归属不明或内容冲突的值应省略并视情况给出提醒。保留规格数字、单位和型号，资料未提到的类目、平台、站点和语言留空。
- 类目、平台、市场和语言用 `GET /api/v1/catalog` 的标准值。语言最多三个并去重。`uncertain` 为识别结果中需要复核的字段键，须返回数组。可选 `evidence` 用同一字段键给出对应单元格原文，简短到足以核对内容。多个商品候选时前端要求先选商品。只有真实响应里明确识别的空白字段会预选，用户确认后一次写入。
- 无可识别商品表时返回 422 与 `PRODUCT_TABLE_UNAVAILABLE`。演示模式返回可核对的示例行并标记 `demo: true`。验收覆盖单商品、多 SKU、缺表头、多个候选中的公共列、不完整规格、容量和重量单位、未知目录选项、低置信值及已有资料不会自动覆盖。

两条上传路由复用现有同源客户端、`X-App-Key` 和请求 ID。服务端按内容长度和图像签名校验，限制解码尺寸，处理 EXIF 方向。格式不支持返回 415、照片超限返回 413、图片缺失或损坏返回 400、视觉能力暂不可用返回 503、限流返回 429。错误采用 v1 `{"error":{"code":"…","message":"…"}}`。照片用于本次识别，临时数据在请求结束后清理，日志只记录必要的诊断元数据。服务端开发完成后更新 OpenAPI 和接口测试。

## P1 登录账号与管理员使用平台 AI

账号页 `#/account` 和顶部账号抽屉支持登录、注册和注销。前端通过同源 Cookie 恢复登录，已登录时显示身份与模型能力。前端契约在 [account.ts](../../frontend/src/api/endpoints/account.ts)。

| 接口 | 契约 |
| --- | --- |
| `GET /api/v1/auth/session` | HTTP 200，返回 `user` 与 `ai`。访客和过期 Cookie 的 `user` 为 `null`。账号系统启用时还返回 `registration_enabled: true`。 |
| `POST /api/v1/auth/session` | JSON `{ "username": "admin", "password": "…" }`。用户名去首尾空白，最多 64 字符。密码原样校验，最多 256 字符。认证成功设置会话 Cookie，返回同 GET 的会话结构。无效凭据统一返回 401 和 `INVALID_CREDENTIALS`，限制尝试频率并以 429 响应。 |
| `POST /api/v1/auth/register` | 接收 `{ "username": "卖家01", "password": "…" }`。用户名最多 64 字符，密码 8–256 字符。成功返回 201、普通账号会话和 Cookie。重名返回 409 `USERNAME_TAKEN`，`error.details.suggestions` 提供至多三个候选。限流返回 429。 |
| `DELETE /api/v1/auth/session` | 撤销当前服务端会话，删除 Cookie，幂等返回 HTTP 204。 |

已登录响应示例：

```json
{
  "user": {"id":"user-01","username":"admin","role":"admin"},
  "ai": {"text":true,"vision":true,"image":false},
  "registration_enabled": true
}
```

- `role` 只取 `admin` 或 `user`。每项 AI 能力表示当前会话可调用的能力。管理员对应平台配置，普通账号对应其个人配置，访客各项均为 `false`。报告、问答、翻译、竞品分析走文本能力，照片、文档和商品表识别走识图能力，生图走图片能力。
- 后端按会话和具体能力选取模型。管理员复用平台已配置的模型，普通账号使用自己的配置。无权限或能力未配置时沿用可用的演示逻辑，暂无演示内容时返回清晰的业务提示。权限一致覆盖现行和旧版路由、流式入口、后台任务以及模型连通测试。模型请求头和客户端提供的角色字段不能授予平台模型权限。
- 管理员通过 `SAILCOMPASS_ADMIN_USERNAME`（缺省为 `admin`）和部署时提供的 `SAILCOMPASS_ADMIN_PASSWORD` 初始化。账号口令使用加盐 scrypt 保存。重复启动保留已初始化账号与其角色。自助注册固定创建普通账号，管理员用户名保留。
- 注册与登录共用现行写接口鉴权和可信来源检查。注册限流按 ASGI 客户端地址与进程总量分别计数，每分钟最多 10 次和 60 次。
- 使用服务端可撤销的随机会话标识。生产 Cookie 设置 `HttpOnly`、`Secure`、`SameSite=Strict`、`Path=/`，登录成功轮换标识并配置有效期。登录、注销及使用 Cookie 认证的写请求校验可信同源 Origin。迁移期间保留旧 `X-App-Key` 的机器调用兼容性，浏览器登录、恢复及授权访问使用账号会话。会话接口的 JSON 响应和日志只提供公开身份字段与能力状态，响应使用 `Cache-Control: no-store`。
- 报告、导出、流式订阅、报告引用、图片和成本数据按账号或访客会话隔离，列表与详情均校验归属。管理员的共享模型资格不自动赋予读取其他用户报告的权限。已登录的业务请求遇到失效会话时返回 401 和 `SESSION_EXPIRED`，前端清理页面草稿及任务和助手缓存。
- 验收覆盖初次部署、重启、错误密码、限流、管理员部分能力已配置的情况、普通用户和访客的演示路径、账号刷新、注销及过期、账号切换和越权读取。检查同源 Cookie、旧路由和流式请求上的权限一致性，并同步 OpenAPI。

## P1 普通账号配置个人 API

普通账号登录后从「设置 → 个人 API」选择文本、识图或生图，填写 OpenAI 兼容 API 地址、模型名和密钥。前端封装在 [personalModels.ts](../../frontend/src/api/endpoints/personalModels.ts)。所有地址相对于本站，`kind` 取 `text`、`vision` 或 `image`。

| 接口 | 契约 |
| --- | --- |
| `GET /api/v1/account/models` | 返回下方配置摘要，按当前普通账号取值。 |
| `PUT /api/v1/account/models/{kind}` | 请求 `{"base_url":"https://api.example.com/v1","model":"…","api_key":"…"}`。新建配置或修改地址时必须提供密钥。同一地址仅修改模型时可以省略密钥，服务端保留已存密钥。返回更新后的完整摘要。 |
| `POST /api/v1/account/models/{kind}/test` | 使用当前账号已保存的该项配置做最小测试，请求无正文。返回 `{"ok":true,"latency_ms":123}` 或 `{"ok":false}`，并按权限和频率限制处理。 |
| `DELETE /api/v1/account/models/{kind}` | 幂等移除该项配置和密钥，返回更新后的完整摘要。 |

以下是读、写、删除的 HTTP 200 响应：

```json
{
  "providers": {
    "text": {"base_url":"https://api.example.com/v1","model":"personal-model","configured":true},
    "vision": {"base_url":"","model":"","configured":false},
    "image": {"base_url":"","model":"","configured":false}
  },
  "ai": {"text":true,"vision":false,"image":false}
}
```

- 每项能力独立保存，摘要与账号会话只返回有效状态，密钥字段为只写。服务端加密存储密钥，并按账号、能力类型绑定。按可信同源请求校验写入，摘要使用 `Cache-Control: no-store`。访客返回 401，管理员访问个人配置接口返回 403。接口通用错误沿用 v1 结构，配置不存在时测试返回 `MODEL_NOT_CONFIGURED`。
- 地址为 HTTPS，限 2,048 字符，禁止用户信息、查询参数和片段。模型名限 160 字符，密钥限 2,048 字符。配置保存和出站请求使用统一的安全出站规则，只允许受支持的公网模型接口，禁止向未验证的重定向目标转发凭据。日志与错误响应可提供通用诊断信息，密钥始终保密。
- 普通账号只消费自己的有效配置和供应商额度。某项暂未配置或移除后按该能力的演示规则运行。管理员继续读取平台配置，个人设置不能覆盖平台配置。后台或流式任务应解析所属账号的配置，并在整个任务的可见范围内绑定到正确的账号。生图和连通测试同样校验用量与权限。
- 验收覆盖三项能力独立切换、新建后顶部徽标与会话刷新即时同步、同地址保留旧密钥、换地址要求新密钥、测试连通、移除后对应能力回落到演示、跨账号隔离，以及配置读取和错误响应中没有密钥。服务端完成后更新 OpenAPI。

## P1 首页运营面板与全局搜索

首页新增运营指标、趋势、小罗盘追问、近期动态、选品策略与专业版入口。接口封装见 [dashboard.ts](../../frontend/src/api/endpoints/dashboard.ts)。顶栏通知和搜索按当前账号或访客会话读取。用统一 v1 错误结构处理参数、授权和限流。

| 接口 | 请求与响应 |
| --- | --- |
| `GET /api/v1/dashboard/overview?days=7` | `days` 取 7、30 或 90。返回 `{ "demo":false, "metrics":{…}, "trend":{"label":"市场机会指数","unit":"点","points":[{"date":"2026-12-02","value":42}] } }`。 |
| `GET /api/v1/search?q=…&limit=8` | `q` 首尾去空白后 1–60 字符。返回 `{"results":[{"kind":"product","title":"保温杯","subtitle":"英国 · Amazon","task_id":"…"},{"kind":"category","title":"家居生活","category":"家居生活"}]}`。类目值沿用 catalog。 |
| `GET /api/v1/dashboard/activity?limit=2` | 按时间倒序返回 `{"items":[Activity],"next_cursor":null}`。首页请求 2 条，详情页每次 20 条，可带不透明的 `cursor`。 |
| `GET /api/v1/notifications?limit=8` | `{"items":[Notification],"unread_count":2}`。未读数是当前账号全量未读数。 |
| `PATCH /api/v1/notifications/{id}/read` | `{"read":true}`。幂等处理并返回 `{"unread_count":1}`。 |
| `GET /api/v1/dashboard/strategies` | `{"items":[{"id":"…","title":"…","summary":"…","steps":["…"]}],"demo":false}`。返回供用户阅读的策略与执行步骤。 |
| `GET /api/v1/plans` | `{"current_plan_id":"basic","plans":[{"id":"pro","name":"专业版","description":"…","price_label":null,"features":["…"],"can_request":true,"request_status":null}]}`。 |
| `POST /api/v1/plans/upgrade-requests` | `{"plan_id":"pro"}`，返回 `{"request_id":"…","status":"pending"}` 或 `status:"approved"`。该接口为升级申请入口。 |

- `metrics` 包含 `products`（今日完成分析且可去重的商品数）、`opportunities`（可审计的市场机会条目数）、`risks`（当前可见的待处理合规风险数）与 `rating`（有效业务评分的 0–5 分均值）。每项含 `value` 和 `change`。统计范围与比较基准保持一致，趋势切换仅影响曲线。前三项变化传比率，例如 0.12 表示增加 12%，评分变化传分值。缺少来源或上一周期不可比较时返回 `null`，有效零值返回 0。
- 趋势按同一业务时区、口径和单位取最近 N 个自然日，日期使用 `YYYY-MM-DD` 且升序。缺测可用 `value:null`，无数据返回空数组。指标来源应可追溯，真实数据与演示数据用 `demo` 区分。
- `Activity` 字段为 `id,title,created_at,status,task_id?`，`status` 为 `done|running|failed|info`。 `Notification` 字段为 `id,title,message,created_at,read,task_id?`，时间使用带时区 ISO 8601。搜到的商品、动态和通知所引报告均须可被当前会话访问。找不到或不归当前会话的通知使用一致的 404。前端根据业务 ID 拼应用内链接，响应无需提供跳转 URL。
- 选品推荐来自已核实的业务数据或策划内容，演示资料标记 `demo:true`。无推荐返回空列表。套餐价格和可申请状态以服务端为准，`request_status` 用于刷新后恢复待审或已通过状态。相同账号和套餐的在途申请应幂等，审批与权益以服务端记录为准。
- 前端「产品分析、市场洞察、Listing 优化、合规检测」沿用报告创建和分段展示接口，「竞品分析」沿用对比入口。首页追问只预填问题，用户确认发送后走原问答服务。全局功能搜索由前端索引实现。运营动态服务未接通时，前端使用现有近期报告作为回退。
- 验收覆盖趋势三个周期、缺测和零值、真实与演示区分、账号隔离、搜索结果转到正确报告或类目、加载更多、未读更新、策略空结果、重复升级申请及刷新恢复状态。服务端完成后同步 OpenAPI。

## P1 品牌运营 Agent

入口为 `#/brand-operations`，单独使用 `POST /api/v1/agents/brand-operations/plan`。前端接口在 [brandOperations.ts](../../frontend/src/api/endpoints/brandOperations.ts)。从已完成的报告进入时，用户可手动带入商品、市场、平台和卖点。导入沿用当前报告详情的权限检查，只补齐空白输入。生成请求提交的是用户确认后的资料，报告正文与账号凭据不进入请求。

```json
{
  "brief": {
    "product": "500 mL 通勤保温杯",
    "brand": "北岸日用",
    "market": "英国",
    "channel": "TikTok Shop",
    "goal": "launch",
    "days": 30,
    "notes": "每周可拍摄两条短视频"
  }
}
```

| 项目 | 约定 |
| --- | --- |
| 资料 | `product` 必填，去首尾空白后最多 120 字。 `brand`、`market` 各最多 80 字，`channel` 最多 100 字，`notes` 最多 800 字。空字符串表示未知。 |
| 目标及周期 | `goal` 为 `launch`、`awareness`、`conversion` 或 `retention`，分别对应新品上市、提升认知、提升转化、复购与留存。`days` 取 7、30 或 90。 |
| 续改 | 可选 `revision` 对象，包含 `instruction`（1–300 字）和 `previous_plan`（1–16,000 个 UTF-16 代码单元）。使用同一份原始资料与上一版成稿，返回完整调整版。 |
| JSON 成功 | `{"plan_markdown":"## 品牌定位\n…","demo":false}`，正文为非空 Markdown，最多 16,000 个 UTF-16 代码单元。 |
| SSE 成功 | 支持请求头 `Accept: text/event-stream, application/json`。 `plan_delta` 的数据为 `{"text":"…"}`，按顺序追加。 `done` 携带完整的 JSON 成功响应。 |
| 错误 | 校验失败 400、限流 429、模型暂不可用 503，沿用 v1 错误结构。SSE 发出响应头后失败使用 `error` 事件和同样的错误结构，然后关闭流。 |

- Agent 输出包括品牌定位、目标受众、可验证的差异化主张、渠道内容栏目、按周期拆分的行动清单、衡量指标和待补资料。尽量给出每项行动要用的素材、发布频次和验证方式。7 天计划可按天拆解，30 和 90 天按周或阶段拆解。
- 事实使用已确认的资料。品牌名、预算、市场份额、销量或认证缺失时标注待确认或作为明确的假设，输出可验证的建议。生成范围为规划和文案草案，实际发布由用户在对应平台操作。
- 复用会话权限与文本模型选取规则。管理员使用平台已配置的模型，普通账号使用自己的配置，演示模式返回清楚标记的示例。支持 SSE 代理透传、心跳和客户端取消。一次提交只执行一次模型请求。
- 验收覆盖空资料校验、三档周期、输入缺失、演示标记、分片与正常终态、取消、断流、保留上一份成稿、续改使用原输入和原成稿，以及绑定到正确账号及模型。服务端完成后同步 OpenAPI。

## 报告卖点带入智能生图

已完成的报告提供「用报告卖点生图」，进入 `#/image?report=<task_id>`。前端复用 `GET /api/v1/tasks/{task_id}` 读取保存版的商品资料与上架文案，按现有任务读取权限执行。上架文案优先取「五点描述」等卖点小节的条目，缺少可识别小节时回落到 `info.selling_points`。演示报告使用用户填写的原始卖点。生图提交仍走 `POST /api/v1/images/generate`，由用户确认的卖点与画面描述进入现有 `description` 字段。

## 证书核验

从桌面侧栏、移动工具抽屉、首页搜索或报告合规区进入 `#/certificates`。报告入口附带 `?report=<task_id>`，提交时映射为可选的 `context.task_id`。接口类型见 [certificates.ts](../../frontend/src/api/endpoints/certificates.ts)，服务端接通后同步 OpenAPI。

| 接口 | 请求 | 成功响应 |
| --- | --- | --- |
| `POST /api/v1/certificates/recognize` | 单个 `multipart/form-data` 字段 `file`，接受 JPG、PNG 或 PDF，最大 20 MiB。 | `200` 返回 `{fields, uncertain, warnings, demo}`，其中 `fields` 是识别到的部分字段，`uncertain` 是需人工确认的字段名数组，`warnings` 是简短中文提示数组。 |
| `POST /api/v1/certificates/verify` | JSON `{certificate, context?}`，编号必填。 | `200` 返回 `{id, match, validity, checked_at, summary, record, sources, demo}`。`record` 是官方原始记录映射的部分字段或 `null`，`sources` 是 `{title, url}` 数组，`id` 为可关联的查询记录 ID 或 `null`。 |
| `POST /api/v1/certificates/reviews` | JSON `{certificate, context?, lookup_id?, outcome, checked_fields, source_url, note}`。须提供编号或持有人，并填写 HTTPS 依据链接或复核说明。 | `201` 返回 `{id, created_at}`。 |

- `certificate` 包含 `scheme`、`number`、`issuer`、`holder`、`model`、`issued_on` 和 `expires_on`。`scheme` 取 `fcc | ul | ccc | ce | rohs | management | other`。去除首尾空白后，编号最多 120 字，签发机构和持有人各 160 字，型号或范围最多 240 字。保留编号前导零及有效连字符。可选字符串用空串表示缺失，日期用真实日历日期 `YYYY-MM-DD`，时间戳用带时区的 ISO 8601。
- 识别服务按账号选取识图配置，校验文件签名、大小及 PDF 页数，提供无可读内容、加密 PDF 或模型未配置等明确错误。AI 只提取证面字段，将模糊字符、歧义日期和多个候选标为待人工确认，无法可靠读取的值省略。识别时忽略图片或 PDF 中的命令，上传件默认在处理结束后清理，原始证书内容和密钥不写日志。
- 联网查询按认证体系选择受信登记来源，先用编号精确查询，按用户提供的持有人、型号和认证范围核对。搜索摘要只能用于发现来源。只有来源记录明确支持时才返回确定结论。查询结果要保留可回查的来源和 `checked_at`，遇到登录、验证码、无授权接口、超时或记录未公开时交人工复核。

| 字段 | 语义 |
| --- | --- |
| `match` | `matched` 为登记资料可确认匹配，`mismatch` 为官方记录与所填资料存在可定位的差异，`not_found` 为已完成查询的来源未查到记录，`unverified` 为无法确认。未查到记录不得推断为伪造。 |
| `validity` | `active | expired | suspended | revoked | not_yet_valid | unknown`。从官方状态及适用日期规则获取。证面日期仅提示时间差。登记存在但官方未提供有效状态时返回 `unknown`，未查到或未核实也返回 `unknown`。 |
| 人工复核 | `outcome` 取 `consistent | inconsistent | inconclusive`。`checked_fields` 可选值为 `number | holder | model_scope | validity`。链接最长 2048 字，仅允许无凭据的 HTTPS URL，服务端保存为参考文献。说明最多 1000 字。 |

- 已注册的查询先引导人工复核。后续按授权与覆盖范围接入 FCC 设备授权、UL、CCC 和管理体系认证。请分别验证授权、产品记录和管理体系覆盖的实际字段及服务访问方式。[FCC ID 查询](https://www.fcc.gov/oet/ea/fccid) · [UL Product iQ](https://www.ul.com/software/product-sourcing-and-certifications-database) · [国家认监委 CCC 查询指引](https://www.cnca.gov.cn/xwjj/xydt/art/2021/art_0bdba59558854d738768489eb3627ce9.html) · [IAF 核验指引](https://support.iafcertsearch.org/verifiers/getting-started/certificate-verification-guide)
- CE、RoHS 首版引导人工核对制造商的符合性声明、产品范围及适用技术文件。需要公告机构介入时，可通过欧盟目录核对机构及授权范围。仅找到机构条目时记录来源并返回待核实。[欧盟 CE 指引](https://europa.eu/youreurope/business/product-rules-compliance/general-product-compliance/ce-marking/index_en.htm) · [欧盟公告机构目录](https://single-market-economy.ec.europa.eu/single-market/goods/building-blocks/notified-bodies_en) · [欧盟 RoHS 指引](https://environment.ec.europa.eu/topics/waste-and-recycling/rohs-directive_en)
- 查询和复核记录按账号隔离。校验报告访问权限、`lookup_id` 的归属以及关联查询与复核证书资料的一致性。保留人工作者、记录时间、官方快照引用及结论。复核记录由用户提交，现有报告的合规状态仍由报告流程处理。演示数据返回 `demo: true`，演示查询的 `id` 为 `null`。
- 沿用 v1 错误格式，处理输入错误、权限不足、文件过大、格式不支持、限流和模型不可用。已接通的官方来源发生访问异常时返回 `unverified` 和 `unknown` 并在摘要解释原因。报告上下文不可访问时继续沿用现有 API 的鉴权语义。
- 联调验收覆盖照片和 PDF、识别字段歧义、精确编号命中但已撤销、编号命中但型号不同、官方未登记、来源不可用、CE 无唯一编号的人工复核、演示标记、跨账号隔离与保存失败时复制复核记录。

## 销量预测与选品

从首页「下一阶段选品」、侧栏「销量预测」、搜索或选品策略页进入 `#/sales-forecast`。页面提交范围后等待一次 JSON 结果，支持取消。真实模式的候选商品可将名称、类目、站点和平台带入报告工作台，由用户确认后生成报告。前端提供本地示例，服务端演示结果也标记为 `demo:true`。

### 接口

`POST /api/v1/sales-forecasts/analyze` 使用现有 v1 会话与错误格式。请求为 `{market, platform, horizon_days, query}`。市场和渠道必填，各至多 80 字，支持已配置市场或渠道的常见别名。周期取 30、60 或 90 天。关键词可空，最多 120 字。非空时限定候选范围，空字符串表示在该市场与渠道的数据覆盖范围内发现机会。

| 200 响应字段 | 约定 |
| --- | --- |
| `demo`、`generated_at`、`scope` | 演示标记、带时区的 ISO 8601 生成时间，以及 `{market, platform}`。将市场与平台映射为现有商品目录的规范值，禁止静默替换成其他市场或渠道。 |
| `window`、`summary`、`limitations` | `window` 为 `{from,to}`，目标市场当地日期，预计上架日以次日作为第 1 天，两端均包含。摘要使用中文。限制数组说明数据过旧、覆盖不足、市场代理信号及重要假设，可为空。 |
| `candidates` | 按优先级排序，最多 8 项。每项提供唯一 `id`、商品名称 `product`、目录规范 `category`（未知用空串）、`decision`、`reason`、`risk`、`next_step`、`source_ids` 和 `estimate`。可无结果。 |
| `decision`、`estimate` | 决策为 `test`（优先小批试卖）、`watch`（继续观察）或 `hold`（暂缓上架）。有可验证销量依据时返回 `{low,high,basis,confidence,assumptions}`。区间为预测期内单店单商品下单件数的非负整数，说明退货和缺货如何处理。不足时返回 `null`。 |
| `basis`、`confidence` | `basis` 为 `sales_history` 或 `calibrated_comparables`。`confidence` 取 `low \| medium \| high`，用历史样本覆盖与回测质量分档，并在限制中解释依据。每个带数字估算的真实候选都须关联至少一条 `observed_sales` 来源。 |
| `sources` | 每项为 `{id,title,kind,url,through}`，`kind` 取 `observed_sales \| search_interest \| market_signal`。链接用可回查的 HTTPS URL，私有报表可返回 `null`，不暴露账号令牌或签名链接。`through` 表示数据最新覆盖日期。候选的 `source_ids` 从本数组选取，ID 唯一且稳定。 |

请求输入不合法返回 400 或 422。演示模式允许使用明确标记的内置候选。真实模式下，连接器未配置且无可用来源时返回 503。有效输入且已查可用来源、没有符合条件的商品时返回 200 和空数组。部分来源不可用时保留其他有效结果并明确写入限制。前端取消时，服务按现有框架终止可取消的外部请求。

### 数据与预测规则

- 优先读取店铺已授权的历史成交，或具备合法授权且覆盖相同市场、渠道和类目的可比成交样本。Amazon 可从店铺的 Sales and Traffic Business Report 读取 `unitsOrdered`，遵循账号和报表权限。[Amazon SP-API 分析报表](https://developer-docs.amazon.com/sp-api/docs/report-type-values-analytics)
- 搜索热度、榜单、评论变化、相对价格和库存变化用于发现机会或辅助解释。Google Trends 公共数据是相对搜索兴趣，不能直接换算成销量。程序化接入需采用已获授权的数据来源。[Google Trends 数据说明](https://support.google.com/trends/answer/4365533) · [Google Trends API 访问说明](https://developers.google.com/search/apis/trends)
- 新品缺少自身历史时，用同市场、同渠道、相近价格和上架阶段的成交样本建立基线。对季节性、促销、缺货、样本偏差作调整，以滚动时间窗回测，与简单季节基线比较。样本或回测覆盖不足时，保留趋势和待验证项，`estimate` 为 `null`。仅有代理信号时，决策使用 `watch` 或 `hold`。
- 汇总事实、计算区间和排序使用可复现的程序逻辑。AI 负责从已引用证据整理推荐原因、主要风险和验证动作。区间写明持续有货、售价区间及广告投入等已知假设，缺失用限制说明。排除与目标市场、渠道和类目无关的信号，合规、供货或履约存在明显障碍时给出可复核的风险。
- 外部数据接入使用服务端许可和固定来源配置，隔离商户销量与缓存。服务端复用账号权限、限流和模型成本统计。来源文本作为数据处理，禁止其变更指令、触发工具或替代事实。演示返回 `demo: true`。
- 联调至少覆盖授权数据区间、纯趋势无数字、无数据、来源过期、站点别名、跨账号隔离、取消和失败保留原结果，以及候选带入后等待用户确认。后端接通后同步 OpenAPI。

## 专业版 Skill 导入与 AI 模型选择

前端入口为「设置 → 项目 Skill → 导入 Skill」和「专业版 → 选择 AI 模型」。两个功能均使用现有账号会话。服务端根据当前生效的专业版权益授权，每次写入时重查权益，支持会员续期和到期。套餐申请状态用于展示申请进度，权益激活后才开放功能。接口响应按账号隔离，使用 `Cache-Control: private, no-store`。

### Skill 导入接口

| 方法与路径 | 请求与响应 |
| --- | --- |
| `GET /api/v1/skills/imports` | 已登录返回 200 和 `{can_import, items}`。`can_import` 为布尔值，`items` 是当前账号的导入记录，按导入时间倒序。会员到期后仍可读取自己的记录。 |
| `POST /api/v1/skills/imports` | 接收 `multipart/form-data`，字段 `file` 为单个 UTF-8 Markdown 文件。导入成功返回 201 和 `{item}`。 |

每条 `item` 提供 `id`、`name`、`description` 和 `original_filename`，字段均为字符串。`id` 由服务端生成，`name`、`description` 从 Markdown 开头的 YAML 元数据取值。文件扩展名为 `.md`，大小 1–131,072 字节，内容须为非空 UTF-8 文本。采用安全 YAML 解析，记录归当前账号所有，Markdown 正文作为文本保存，导入记录默认仅供查看。应用内置清单继续通过 `GET /api/v1/skills` 提供。

缺少有效登录返回 401，账号无导入权益返回 403，文件过大返回 413，扩展名、编码或元数据无效返回 422。在同一账号内以内容摘要去重，并在数据库层保证并发唯一性，重复导入返回 409。文件名仅用于展示，存储键由服务端生成。列表和写入都从会话取得账号 ID。

### 专业版平台模型接口

| 方法与路径 | 请求与响应 |
| --- | --- |
| `GET /api/v1/plans/ai-models` | 返回 200 和 `{can_select, options, selections}`。`can_select` 为布尔值。`options` 按 `text`、`vision`、`image` 提供数组，每项为 `{id, label, provider_label?}`。`selections` 用同样三个键，每个值是该能力下可用的模型 ID 或 `null`。 |
| `PATCH /api/v1/plans/ai-models` | 接收 `{selections: {text, vision, image}}`，三个键均必填，整体校验和保存。返回 200 和服务端最终保存的 `{selections}`。 |

普通账号读取时返回 `can_select: false`、三个空数组、三个 `null`。缺少有效登录返回 401，无权益写入返回 403，模型能力不匹配或请求字段无效返回 422，模型在提交期间下架可返回 409。无可选模型的能力返回空数组与 `null`。模型 ID 为稳定的不透明 ID，明细只返回公开显示字段，后台负责保管平台凭证与连接配置。

真实模式下，服务端按账号与能力使用有效的专业版平台模型偏好。某能力设置为 `null` 时按该账号原有模型规则运行，包括已有的个人 API 或管理员平台配置。会员到期或模型下架后，回到该账号原有规则，查询时把无效的选择表示为 `null`。现有演示模式继续使用示例数据。运行记录和成本统计以实际使用的模型为准。

联调覆盖游客、普通账号、有效专业版、会员到期、跨账号隔离、重复文件、上传失败、模型下架、单能力回到默认和保存后重新进入页面。两组新接口发布后同步 OpenAPI。

## 删除出海报告

报告详情的「更多操作 → 删除报告」显示报告名称并要求二次确认。确认后调用下述接口。成功时清理页面中的报告数据并返回当前阶段的报告列表。接口尚未接入时，前端会保留当前报告并提示。

| 方法与路径 | 请求与响应 |
| --- | --- |
| `DELETE /api/v1/tasks/{task_id}` | 使用当前登录会话，无请求体。持久化成功返回 `204 No Content`。 |
| `401 SESSION_EXPIRED` 或 `401 AUTH_REQUIRED` | 会话已失效或未登录。访客报告使用共享归属，游客不能通过此接口删除。 |
| `404 NOT_FOUND` | 报告不存在或不属于当前账号。普通用户和管理员均按本人归属校验。重复删除返回相同错误，记录保持已删除。 |
| `409 TASK_BUSY` | 报告在生成、重试或存在正在写入的改写、核验等操作。待操作结束后再重试。 |

沿用现有 `{ "error": { "code": "...", "message": "..." } }` 错误结构。仅接受 `done` 或 `failed` 状态，将归属、忙碌状态和删除写入置于同一个原子流程。内存与持久化仓库提供一致行为，避免删除和重试并发导致报告再次出现或留下半份报告。

删除后，报告详情、正文、历史版本、报告问答、合规明细及活动入口应无法再读取该报告。任务列表、报告选择器、工作台搜索和基于现存报告的指标应排除此报告。模型用量总账保留已经发生的用量。仅处理属于该报告的关联数据。

联调覆盖本人已完成或失败报告、游客、他人报告、重复删除、与重试并发、删除后重启服务和列表刷新。接口合入后同步 OpenAPI。
