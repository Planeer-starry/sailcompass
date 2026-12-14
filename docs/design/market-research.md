# SailCompass 联网市场调研

## 使用方式

在「智能选品与销量预测」的「AI 选品机会」填写市场、销售平台、商品关键词或类目和观测窗口，再选择「联网分析」。例如选择美国和 Amazon，输入花生酱。Open Food Facts 在这个例子中提供美国市场有记录的食品目录，Amazon 上架状态由其他获准来源核验。

分析完成后可查看商品来源、采集时间、竞品样本、同币种报价统计、证据覆盖与 AI 建议。上传的带日期市场观测可绘制趋势。窗口适用于日期序列和搜索新鲜度。商品目录或在售接口提供采集当时的样本。历史记录里可以按相同输入条件对照两个任务的可比报价样本。

## 数据源与授权

| 来源 | 实际实现 | 配置和数据限制 |
| --- | --- | --- |
| Open Food Facts | `GET https://world.openfoodfacts.org/api/v2/search`，按市场标签及食品分类筛选。真实验收取得目录数据。 | 公共只读接口，使用专用 UA。全局间隔至少 6.5 秒。运营部署可配置联系信息，遵循来源署名、ODbL 及使用条件。目录不提供平台挂牌报价。 [接口文档](https://openfoodfacts.github.io/openfoodfacts-server/api/) |
| Brave Search | `GET https://api.search.brave.com/res/v1/web/search`，指定市场、关键词和时间窗口。只提取线索标题和链接。 | 要求 `MARKET_RESEARCH_BRAVE_API_KEY` 和 `MARKET_RESEARCH_BRAVE_STORAGE_RIGHTS=1`。使用本模块前确认订阅允许搜索线索保留、AI 处理及导出。费用按当前计划及合同。 [接口参数](https://api-dashboard.search.brave.com/api-reference/web/search/get) · [价格与存储条款](https://brave.com/search/api/) |
| eBay Browse | `POST https://api.ebay.com/identity/v1/oauth2/token` 获取应用令牌，`GET https://api.ebay.com/buy/browse/v1/item_summary/search` 获取可用市场的在售固定价样本。 | 要求生产应用密钥、eBay 的生产审核及覆盖研究、存储、AI 处理与导出的许可。设置 `MARKET_RESEARCH_EBAY_CLIENT_ID`、`MARKET_RESEARCH_EBAY_CLIENT_SECRET` 和 `MARKET_RESEARCH_EBAY_RESEARCH_RIGHTS=1`。条款或授权有差异时按协议约定调整可保存范围、时长与用量。 [API 文档](https://developer.ebay.com/develop/api/buy/browse_api/item/search) · [生产要求](https://www.developer.ebay.com/api-docs/buy/buy-requirements.html) · [调用配额](https://developer.ebay.com/develop/api/sell/api_call_limits) · [许可条款](https://developer.ebay.com/join/api-license-agreement) |
| 获准的公开商品页 | 请求运营方配置的固定链接。先读同主机 `robots.txt`，再读取允许的 HTML，提取 JSON-LD 商品和固定报价。 | `MARKET_RESEARCH_PUBLIC_URLS` 最多四个获准的 HTTPS 地址。只读校验域名及公开网络，拒绝重定向、访问拒绝和机器人限制。平台或市场未知时字段留空。 |
| 用户已导入资料 | 复用账号现有的市场观测数据和查询逻辑。 | 用户声明来源和口径，查询日期范围内匹配商品。没有可靠的采集时刻时该字段为空。 |

P2 调研结论。Google Trends 官方 API 当前需要申请 Alpha；Amazon SP-API 应先核对应用的角色、卖家授权和允许的数据范围；TikTok Shop Open API 按应用和店铺授权；Etsy 根据应用用途审查访问级别。现阶段这些连接器与自动定时监测均未启用。 [Google Trends](https://developers.google.com/search/apis/trends) · [Amazon Catalog Items](https://developer-docs.amazon.com/sp-api/docs/catalog-items-api) · [TikTok Shop](https://partner.tiktokshop.com/docv2/page/tts-developer-types) · [Etsy](https://developers.etsy.com/documentation/)

## 评分口径

- 需求和趋势使用同名商品、市场、渠道中可匹配的用户观测证据。只有市场需求序列可进入对应需求维度。
- 竞争分在同来源、同市场、同销售平台、同类目中计算。其他可比商品样本数为 `n` 时，得分 `max(0, 100 − 2n)`。单条样本记为待补充。
- 价格空间至少需要三条同组同币种报价，中位价格为 `m` 时按 `100 − 50 × 报价 / m` 计算，结果限制在 0–100。报价分与成本利润分别计算。
- 覆盖度按可评分维度的权重占比计算。至少两项已评分，且覆盖达到 50% 才计算综合分。缺值在 API 和页面均保留为空或待补充。
- AI 建议使用现有账号的文字模型。服务端只接受有实际商品、搜索线索或观察序列证据编号的条目。模型结果显示为建议或推测。

## 新增接口

统一前缀 `/api/v1/selection/research`。现有路由和 `selection_record` 表继续使用，新增记录类别 `internet_research`。数据按登录账号读取。

| 方法与路径 | 用途 |
| --- | --- |
| `POST /jobs` | `202` 创建任务。请求包含 `market`、`platform`、`category`、`query`、`days` 和可选 `weights`。 |
| `GET /jobs` | 最近 40 条历史调研及状态。 |
| `GET /jobs/{id}` | 当前任务状态和报告。 |
| `GET /jobs/{id}/events` | SSE `job` 事件输出阶段与来源状态。报告由任务接口读取。 |
| `POST /jobs/{id}/cancel`、`POST /jobs/{id}/retry` | 取消当前任务，或按原条件创建重试任务。取消后结果不会发布。 |
| `GET /jobs/{id}/products/{product_id}` | 带原始来源链接的商品详情、评分依据和相关建议。 |
| `GET /jobs/{id}/export/{pdf或docx}` | 导出十节报告，包括来源、限制及模型证据。 |

现有单进程 Uvicorn 部署支持持久化任务状态。采集在后台并行处理，受超时、限流、短期缓存和并发保护。HTTP 认证失败、拒访、限流均显示成来源状态。服务中断 3 分钟后可重试未完成任务。反向代理需允许长连接并关闭 SSE 缓冲，任务详情查询可在 SSE 中断后接续。水平扩容时应接入共享任务队列和全局限流。

## 助手验收记录

- 原 8020 端口 `GET /api/v1/selection/datasets` 和 `GET /api/v1/selection/pool` 均实测返回 HTTP 404。服务的 OpenAPI 当时没有选品路径。加载新代码后，游客访问返回 HTTP 401；隔离服务中登录后验证 API 可以正常使用。
- 真实联网搜索「美国／Amazon／花生酱」取得 15 条食品目录记录。例子包括 [Carmy Richards · 100% Peanuts! Creamy](https://world.openfoodfacts.org/product/0074822610631) 和 [Jif · CREAMY PEANUT BUTTER](https://world.openfoodfacts.org/product/0051500720011)。没有来源报价时保持空值。
- 项目现有文字模型在相同任务返回 5 条带证据编号的建议。该次浏览器同时验证 SSE、历史恢复、商品详情、PDF、Word 和 390px 手机布局。
