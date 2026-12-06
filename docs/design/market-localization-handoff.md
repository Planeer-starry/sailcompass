# 商品链接填表与分市场生成 · 码道交接

## 商品链接填表

首页的「链接填表」入口打开 `/#/report?mode=link`，报告工作台也可直接切换到该方式。前端复用 `POST /api/v1/competitors/import`，提交 `{"url":"https://example.com/products/bottle"}`。接口沿用当前的会话、演示模式和公开页面抓取限制。

| 响应字段 | 填入报告表单 | 前端长度上限 |
| --- | --- | --- |
| `product.name` | `product` 商品名称 | 100 |
| `product.specs` | `params` 关键参数 | 240 |
| `product.selling_points` | `selling_points` 主要卖点 | 240 |

返回缺失字段时使用 `null` 或省略。页面预览默认勾选空白字段，用户确认后才写入。报价与币种仍供竞品对比消费。网址仅用于当次导入，报告的类目、目标站点、平台与语言由用户核对填写。演示数据继续返回 `demo: true`。

保留现有错误码，例如 `PRODUCT_NOT_FOUND`、`PRODUCT_DATA_UNAVAILABLE`、`UPSTREAM_TIMEOUT`。沿用安全抓取入口及其重定向验证。提取时应以页面中的当前商品为准，保留明示单位、型号和变体限定。页面禁止访问或没有可靠资料时返回对应错误，给用户保留手动填写路径。

## 翻译与生图共用的市场协议

- `market` 使用 `GET /api/v1/catalog` 返回的市场名称，如 `日本`。每次生成选一个市场。切换市场后，前端使用新市场的推荐风格，用户可再选。
- `market_style` 是稳定的英文值，中文标签与提示语集中在 `frontend/src/data/marketStyles.ts`。下列市场组合是项目推荐预设，仍需以商品资料和适用的平台规则为准。
- 服务端按端点校验风格枚举。有 `market_style` 时要求有效的 `market`，旧请求省略新字段时走现有逻辑。无效组合沿用现有 400/422 错误信封，`error.code` 为 `VALIDATION_ERROR`，`details.field` 指向有问题的字段。服务端允许同一端点内的全部合法风格，市场推荐由 UI 控制。
- 成功响应附加可选的 `localization: { "market": "日本", "market_style": "soft" }`，仅在该次生成实际用了对应指令时返回。演示和通用降级结果省略该字段。前端匹配原请求后显示应用状态。

| 市场 | 默认文案风格 | 默认图片风格 |
| --- | --- | --- |
| 美国、加拿大 | `benefit` 卖点先行 | `studio` 清晰棚拍 |
| 英国、德国 | `evidence` 参数与证据 | `detail` 材质特写 |
| 日本、韩国 | `usage` 使用细节 | `soft` 柔光简约 |
| 其他目录市场 | `lifestyle` 生活场景 | `context` 场景实拍感 |

### 风格推荐理由

选市场时前端立即显示预设风格及适用理由。点击「AI 解析理由」才复用 `POST /api/v1/ask` 请求文本模型。请求用 `Accept: application/json`，提交 `{question, history: []}`。问题包含市场、选中风格、文案或商品图用途，以及可用的目录平台或图种与场景。前端仅发送这些选择项。

服务端按既有会话和模型配置返回 `{answer, demo}`。理由说明具体好处与适用条件，缺少市场依据时按通用创作建议说明。前端以纯文本展示，保留演示标记与重试；当前选择变更时丢弃旧结果。解析与翻译、生图提交相互独立，推荐理由本身不会修改风格。

### 翻译 `POST /api/v1/translate`

沿用 `text`、`doc_type`、`languages`、`terms`、`market`、`platform`。当材料为「商品上架文案」且已选市场时，前端加发 `market_style`。另选语言只改变输出的语言，仍按用户指定的市场和风格组织内容。其他材料保留原有翻译流程。

接受 `benefit`、`evidence`、`usage`、`lifestyle`。将选中风格用于卖点排序、场景侧重和表达语气。品牌、型号、规格、单位、认证及原文限定条件按现有规范处理。保持 `translation` 中的 `## 目标语言` 和 `### 中文对照` 分节，以及现有的演示标记。

```json
{
  "text": "500 mL 不锈钢保温杯，旋拧杯盖",
  "doc_type": "商品上架文案",
  "languages": ["English"],
  "terms": "",
  "market": "日本",
  "platform": "Amazon",
  "market_style": "usage"
}
```

实现时先看 [分市场上架文案 Skill](../../.codeartsdoer/skills/market-localized-copy/SKILL.md)，将选中的风格经 `translate_v1.py` 传入现有文本 Agent 的本地化指令，保留原有调用、分节和错误处理。

### 生图 `POST /api/v1/images/generate`

沿用 `product`、`image_kind`、`scene`、`description`、`count` 和参考图相关字段。已选市场时，在每个图种请求中加入 `market` 和 `market_style`。部分图种失败时，重试使用原提交的市场及风格。

接受 `studio`、`detail`、`soft`、`context`。风格描述用于构图、布光、背景和环境道具。参考图与已知商品资料决定商品本体、规格及标识。主图、详情图和场景图各自的既有约束优先。保留 `images`、`demo`、一致性降级提示及图集保存机制。当前前端以单次响应为单位确认应用状态，同一请求内的所有返回图应共享风格，减少重试时的结果混淆。

```json
{
  "product": "500 mL 不锈钢保温杯",
  "image_kind": "scene",
  "scene": "home",
  "count": 1,
  "market": "日本",
  "market_style": "soft"
}
```

实现时参考 [分市场商品图 Skill](../../.codeartsdoer/skills/market-localized-imagery/SKILL.md)，在 `images_v1.py` 与现有生图提示词构造函数间传递所选值。项目 Skill 清单用于设置页展示。接入时把规则写入现有提示词流程，沿用当前的模型配置。

## 验收

1. 链接解析能返回部分字段。预填过的字段保留原值，主动勾选后可覆盖。图文和价格相互独立。并发换链接时，上一请求结果不会写进新预览。
2. 同一商品固定输出语言，分别提交美国 `benefit` 和日本 `usage`。比较卖点顺序与表达，核对原始参数、约束及每种语言的中文对照。
3. 同一参考图、图种和场景提交 `studio` 与 `soft`，检查实际模型指令、构图和布光方向，以及商品外观一致性。验证部分失败重试的请求字段。
4. 验证旧请求、演示和降级输出；验证错用另一端点的风格值、未知市场等返回字段级错误。同步 OpenAPI，覆盖服务端提示词参数传递，向前端返回实际应用的 `localization`。

## 外部 Skill 调研

- 跨境区域化方案涵盖文案、视觉派生和逐市场验收。取其同一商品基准生成多个市场版本的做法。[dLazy 的 cross-border-localize](https://github.com/dlazy-ai/ecommerce-skills/blob/main/skills/cross-border-localize/skill.md)
- 商品摄影方案涵盖真实参考图、差异化布光和商品一致性复核。取其保留商品主体和区分图种的做法。[Scenario Product Shots](https://github.com/scenario-labs/skills/blob/main/skills/scenario-product-shots/SKILL.md)
- Amazon 多市场管理面向 Amazon 专用工作流。SailCompass 的文案和图片 Skill 沿用项目的多平台目录与当前模型链路。[Amazon International Listings](https://github.com/nexscope-ai/Amazon-Skills/blob/main/amazon-international-listings/SKILL.md)
