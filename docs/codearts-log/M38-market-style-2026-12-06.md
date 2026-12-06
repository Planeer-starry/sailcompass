# M38 市场风格（market_style）交付日志 · 2026-12-06

## 一、任务与分支

- 分支：`feat/m38-market-style` 自 `origin/feat/v6-baseline`（384eadd，任务书口径 1233 passed）
- 契约：`docs/design/market-localization-handoff.md`（81 行）+ 前端 `frontend/src/data/marketStyles.ts`（8 风格预置）
- Skill：`.codeartsdoer/skills/market-localized-copy/SKILL.md`、`.codeartsdoer/skills/market-localized-imagery/SKILL.md`
- 主工作区有一批与本任务直接对应的预置改动（handoff 文档、marketStyles.ts、MarketStyleField.vue、translate.ts/images.ts 契约等），按 M30 惯例分支自预置改动上建立、随工作区带入，未触碰无关预置文件

## 二、实现清单

### 新增

| 文件 | 内容 |
| --- | --- |
| `backend/app/domain/market_styles.py` | 文案四风格（benefit/evidence/usage/lifestyle）+ 图片四风格（studio/detail/soft/context）枚举与中文指令文本（与前端 marketStyles.ts 逐项对齐）；`validate_market_style(market, market_style, allowed)` 校验矩阵；`copy_style_instruction` / `image_style_instruction` 纯函数提示词段；纯数据无 IO |
| `backend/tests/api/test_v1_m38_market_style.py` | 32 个新用例 |
| `backend/acceptance/m38_market_style_acceptance.py` | 真实验收脚本（真实模型 + 真实 HTTP 栈） |

### 修改

| 文件 | 要点 |
| --- | --- |
| `backend/app/api/v1/schemas.py` | `TranslateRequest.market_style`、`GenerateImageRequest.market` / `market_style` 可选字段（默认空串） |
| `backend/app/api/v1/translate_v1.py` | 风格校验（先于演示分支）→ 422 VALIDATION_ERROR + `details.field`；`market_style` 经 `translate_text` 传入本地化约束块；实际应用（真实模式 + 商品上架文案）时响应附加 `localization: {market, market_style}`；新增手工 200 响应 schema |
| `backend/app/api/v1/images_v1.py` | 同上校验；`market_style` 关键字传 `generate_scene_image`；同一请求所有图共享同一风格；真实模式响应附加 `localization`（部分成功仍返回）；openapi 200 schema 加 `localization` + 422 声明 |
| `backend/app/agents/market_copy.py` | `build_translation_brief` 加 `market_style` 参数：风格段追加（「文案风格（market_style=…）」+ 执行边界：开头/卖点顺序/场景侧重按风格组织，市场用词、单位、事实底线、合规约束不变）；导出 `is_listing_doc` |
| `backend/app/agents/chat_agents.py` | `translate_text` 加 `market_style=""` 透传 |
| `backend/app/agents/image_gen.py` | `_build_prompt` 加 `market_style=""`：风格段插入场景词之后、质量句之前（既有模板约束优先）；风格段带「商品本体、颜色、材质与配件保持一致，不新增认证标志、促销字样或标签」声明；`generate_scene_image` 透传；空串时提示词与既有六段结构逐字符一致（零破坏） |

### 测试适配（断言不放松，仅 mock 签名跟随真实签名）

- `test_v1_m22_image_consistency.py` / `test_v1_m33_image_persist.py`：`_install_generate_spy` 的 fake 加 `market_style=""`
- `test_translate_market_wiring.py::test_v1_translate_forwards_market_and_platform`：fake_translate 加 `market_style=""`

## 三、校验规则（market-localization-handoff.md 第 21 行）

| 情况 | 结果 |
| --- | --- |
| `market_style` 提供但 `market` 为空 | 422 VALIDATION_ERROR，`details.field="market"` |
| `market_style` 提供但 `market` 不在 GET /api/v1/catalog 目录（含别名如 jp） | 422，`details.field="market"` |
| `market_style` 不在当前端点枚举（跨端点错用：翻译传 studio / 生图传 benefit） | 422，`details.field="market_style"` |
| 两字段省略（旧请求） | 走现有逻辑（翻译宽松市场处理保留；生图无新行为） |
| 有 market 无 market_style（旧语义） | 走现有逻辑，无 localization |
| demo 模式无效组合 | 同样 422（校验先于演示分支） |

`localization` 返回条件：真实模式 + 实际使用对应指令。翻译 = 真实模式 + 商品上架文档（其他材料类型保留原有翻译流程，不注入不返回）；生图 = 真实模式（同一请求全部图共享同一风格，部分成功仍返回）。演示/降级结果一律省略。

## 四、测试

- **全量 pytest：1266 passed / 0 failed（278.32s）**
- 数字对账：1266 = 1233（baseline 384eadd）+ 1（预置改动净增：test_v1_m15_account.py 新增 `test_saved_text_config_reaches_ask_stream_...`；test_v1_m17_skills.py 为改名 `six_skills`→`project_skills` 净 0）+ 32（M38 新增）
- M38 用例覆盖：翻译 12（校验 4 / 兼容 3 / localization 2 / 风格注入与差异 2 / 非上架忽略 1）、生图 10（校验 3 / demo 形状 2 / 真实接线 4 / 参考图保持 1）、提示词单元 5、brief/域校验 3、链接填表 2

## 五、openapi

- paths 103 → 103（零新路径，零漂移）
- `TranslateRequest` + `market_style`；`GenerateImageRequest` + `market` / `market_style`
- 翻译与生图 200 响应 schema 均含 `localization`（`{"market", "market_style"}`，enum 对应端点风格）；生图新增 422 声明
- `python scripts/export_openapi.py` 导出并逐项核对通过

## 六、真实验收（backend/acceptance/m38_market_style_acceptance.py，17/17 PASS）

真实配置：文本 DeepSeek（api.deepseek.com）、生图智谱 BigModel（open.bigmodel.cn）、admin 真实登录、内存仓储。

1. **翻译美国 benefit vs 日本 usage**（同一文案「500 mL 不锈钢保温杯，旋拧杯盖，双层真空，保温 12 小时」）：输出显著不同——美国版标题卖点先行（Insulated Stainless Steel Water Bottle… Leak Proof Screw Lid for Commute & Gym，防漏→保温→材质顺序）+ localization `{美国, benefit}`；日本版按使用顺序组织（Product Title + 通勤・通学/通学场景 bullet，Screw Lid 操作细节）+ localization `{日本, usage}`
2. **生图 studio vs soft**：提示词不同（studio「明亮背景与利落构图，光线均匀」vs soft「柔和扩散光，低对比，简化背景，留出呼吸空间」），风格段位于场景词后、质量句前，均带商品本体保持声明；真实生图各 1 张成功（main/1024x1024）+ localization 正确
3. **旧请求**（不传新字段）：翻译 200 keys=[translation]、生图 200 keys=[consistency_degraded, images]，无 localization，行为不变
4. **无效组合 6 例**：跨端点错用（field=market_style）、缺 market（field=market）、未知市场（field=market）全部 422 VALIDATION_ERROR + details.field 正确
5. **链接填表**：演示链路（未登录访客 + X-Force-Mode）200，product 含 name/quote/specs/selling_points/source_url 五键，三字段非空；真实抓取 Amazon 返回 404 PRODUCT_NOT_FOUND（目标站反爬，错误码语义正确保留）
6. **部分失败重试**：首图注入失败 → 第二张仍用原 market/soft，localization 正常返回

## 七、局限（诚实记录）

1. **真实抓取受目标站限制**：Amazon 商品页 404（反爬），链接填表真实抓取验收以演示链路 + pytest mock 部分字段用例为准；三字段映射逻辑本身在 `extract_product`/`demo_product` 已存在（M30 批次已含 JSON-LD 报价提取），本任务未改动
2. **翻译 localization 判定为确定性规则**（真实模式 + is_listing_doc），模型是否真正「服从」风格指令由提示词约束；实测美/日两市场输出差异显著
3. **生图 localization 在全部失败时无响应**（400 IMAGE_GENERATE_FAILED 路径，无 localization 可言）；部分成功（≥1 张）仍返回
4. **market 严格目录校验仅在 market_style 激活时生效**：有 market 无 style 时保留现有宽松语义（resolve_market 通用规则 + 待确认备注），旧客户端不受影响
5. ruff 未执行
6. 主工作区预置改动未提交（与本任务契约文件同批），交付内容 staged 与否由用户决定，本任务未 commit

## 八、红线自检

- ✅ 未改现有提示词核心约束（只加风格段；M24 六段顺序/锚定/参考约束测试全绿）
- ✅ 风格不改变商品本体（风格段带商品本体声明；参考图约束 Preserve 保留；M22 主体锚定测试全绿）
- ✅ 翻译分节保留（## 目标语言 / ### 中文对照；demo 译文与 M30 对照测试全绿）
- ✅ 旧请求完全兼容（省略新字段 → 现有逻辑；无 localization）
- ✅ 演示/降级省略 localization
- ✅ 错误码 PRODUCT_NOT_FOUND / PRODUCT_DATA_UNAVAILABLE / UPSTREAM_TIMEOUT / UNSAFE_URL 保留未动