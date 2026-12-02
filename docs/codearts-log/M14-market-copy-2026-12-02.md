# M14 分市场上架文案 Skill 验收日志

日期：2026-12-02
范围：同一商品按目标市场、平台、语言输出有明确差异的上架文案，并接入现有生成与翻译链路
状态：实现与自动化验收完成，停等人工确认

## 一、交付物

| 类型 | 路径 |
|---|---|
| Skill 规范（权威文本） | `.codeartsdoer/skills/market-localized-copy/SKILL.md` |
| 运行时规则模块 | `backend/app/agents/market_copy.py` |
| 上架文案提示词 | `backend/app/agents/prompts/listing.md` |
| 翻译提示词 | `backend/app/agents/prompts/translate.md` |
| 上架文案生成接入 | `backend/app/agents/pipeline_agents.py:17-24` |
| 翻译接入 | `backend/app/agents/chat_agents.py:46-69` |
| 翻译 API 字段 | `backend/app/api/v1/schemas.py:44-52` |
| 翻译 API 透传 | `backend/app/api/v1/translate_v1.py:38-49`、`backend/app/api/v1/translate.py` |
| 翻译页市场/平台选择 | `frontend/src/views/Translate.vue:52-72, 197-198, 351-359` |
| 验收脚本 | `backend/scripts/verify_market_copy.py` |
| 规则与接入测试 | `backend/tests/unit/test_market_copy.py`、`test_listing_market_wiring.py`、`test_translate_market_wiring.py` |

## 二、运行时接入方式

应用运行时不会读取 `.codeartsdoer/skills`。本次把 Skill 中的市场规则复用到运行时模块，
再由提示词注入块进入现有链路，保证生产镜像不依赖 Skill 目录也能生效。

1. **上架文案生成**
   `localize_listing()` 在原有「产品信息 + 市场洞察」之后追加
   `build_listing_market_brief(info)`，把市场、平台、语言、标题切入点、卖点顺序、
   场景、用词、关键词、单位、已确认规格和待确认项作为硬约束交给模型。
2. **商品上架文案翻译**
   `translate_text()` 新增 `market`、`platform` 参数；仅当材料类型为上架文案时追加
   `build_translation_brief()`，其它材料保持原有翻译规则。
3. **API 与页面**
   `TranslateRequest` 新增可选 `market`、`platform`；翻译页新增两个选择器，
   用户不选时按空值走通用规则。
4. **输出结构**
   报告仍保留「标题、五点描述、详情描述、后台关键词」，并新增 `### 中文对照`
   与 `### 审阅备注`。中文对照使用 `####` 四级标题，生图页仍从第一个
   `### 五点描述` 提取卖点。
5. **翻译结构**
   仍为 `## <语言>` + `### 中文对照`，每种语言一节，多语言顺序与用户选择一致。

## 三、四市场验收

同一款商品、同一组已确认信息：

- 商品：316 不锈钢保温杯
- 卖点：双层真空隔热、防漏杯盖、适合日常通勤
- 规格：容量 500 mL；重量 280 g；杯身 316 不锈钢；型号 SC-500
- 平台：Amazon
- 认证：未提供证书编号或检测报告

### 3.1 逐份差异

| 市场 | 标题切入点 | 五点顺序 | 用词变化 | 场景 |
|---|---|---|---|---|
| 美国 / English | 通勤场景 + 防漏结果前置；`SC-500 Insulated Water Bottle, 500 mL, Leak-Proof Lid for Commute` | 防漏 → 保温 → 材质 → 规格 → 通勤 | 美式 `insulated water bottle`、`on the way to work`、`16.9 US fl oz` | 日常通勤 |
| 英国 / English | 日常通勤 + 保温与防漏并重，语气克制；`SC-500 Insulated Flask, 500 mL, Leak-Proof Lid for Commutes` | 保温 → 防漏 → 材质 → 规格 → 通勤 | 英式 `insulated flask`、`whilst commuting`、`practical`、`17.6 UK fl oz` | 日常通勤 |
| 德国 / Deutsch | 已确认规格前置（容量、双层、密封）；`Isolierflasche SC-500, 500 mL – doppelwandig, auslaufsicher` | 容量与重量 → 材质与结构 → 密封 → 保温 → 通勤 | `Isolierflasche`、`Fassungsvermögen`、`dicht schließender Deckel`、`Arbeitsweg`；无英制单位 | 日常通勤 / Arbeitsweg |
| 日本 / 日本語 | 具体用途 + 防漏细节前置；`保温ボトル SC-500 500 mL 真空断熱・漏れにくい 通勤に` | 通勤场景 → 规格 → 防漏 → 保温 → 材质 | `保温ボトル`、`真空断熱`、`漏れにくい`、`通勤に`；无 oz、inch、合 | 通勤 |

差异不只体现在拼写和单位：四份标题切入点不同、卖点顺序不同、场景不同、关键词不同。

### 3.2 商品事实一致性

| 事实 | 美国 | 英国 | 德国 | 日本 |
|---|---|---|---|---|
| 型号 `SC-500` | 有 | 有 | 有 | 有 |
| 容量 `500 mL` | 有 | 有 | 有 | 有 |
| 重量 `280 g` | 有 | 有 | 有 | 有 |
| 材质 `316` | 316 stainless steel | 316 stainless steel | Edelstahl 316 | 316ステンレス |
| 单位换算 | 16.9 US fl oz / 9.9 oz | 17.6 UK fl oz / 9.9 oz | 不做英制换算 | 不做英制换算 |
| 未确认认证 | 审阅备注待确认 | 审阅备注待确认 | 审阅备注待确认 | 审阅备注待确认 |

换算核对：500 ÷ 29.5735 = 16.9067 → 16.9 US fl oz；500 ÷ 28.4131 = 17.5972 → 17.6 UK fl oz；
280 ÷ 28.3495 = 9.876 → 9.9 oz。原值 500 mL、280 g 在四份文案中均保留。

## 四、边界情况验证

| 场景 | 运行结果 |
|---|---|
| 未知市场「火星站」 | `resolve_market` 返回通用规则、`recognized=False`；语言回退 English 并写「待确认：目标语言」；不编造当地购买动机 |
| 缺少卖点 | 注入块写入「卖点缺失：不得编造卖点」与「待确认：补充核心卖点」 |
| 用户指定语言 | 美国站指定 Deutsch 时，目标语言为 `Deutsch（来源：用户指定）`，不被站点默认 English 覆盖 |
| 未确认认证 | 输入「已通过 CE 认证」但无证书编号 → 标记「认证「CE」缺少证书编号或检测报告依据」，正文不得写已通过 |
| 有证书编号 | 输入「证书编号 CE-2026-001」→ 不误判为待确认 |
| 平台未填写 | 通用写法 + 「待确认：平台标题与五点限制」 |
| TikTok Shop | 切换到短句、可拍摄场景钩子规则，与 Amazon 分开判断 |
| 非上架文案翻译 | `产品说明书` 不注入市场改写规则，保持原翻译结构 |
| 缺少目标语言且有站点默认 | 德国站空语言 → Deutsch；日本站空语言 → 日本語；英国站空语言 → English |
| 生图带入 | 报告保留第一个 `### 五点描述`，中文对照使用 `####`，不打断 `reportImagePrompt` 提取 |

## 五、真实执行结果

文本模型未配置：仓库无 `.env`，环境中 `API_BASE_URL`、`API_KEY`、`MODEL` 均为空。
因此**没有调用真实大模型生成四份正文**。四份正文由 `backend/scripts/verify_market_copy.py`
用运行时同一套市场规则做确定性样例渲染，并执行事实、单位、禁止用语、边界检查；
真实模型链路通过捕获 `call_llm` 的提示词注入测试验证。

### 5.1 后端

```text
python -m pytest -q
542 tests collected
exit=0
```

新增用例：

```text
test_market_copy.py                 34 passed
test_listing_market_wiring.py       9 passed
test_translate_market_wiring.py     6 passed
```

### 5.2 验收脚本

```text
cd backend && python scripts/verify_market_copy.py
===== 验收结果 =====
四市场样例：4 份
事实一致：SC-500 / 500 mL / 280 g / 316 不锈钢
单位换算：500 mL = 16.9 US fl oz = 17.6 UK fl oz；280 g = 9.9 oz
运行时接入：localize_listing + translate_text 已注入市场规则
检查全部通过：市场差异、事实一致、边界回退、平台分离、翻译结构
exit=0
```

### 5.3 前端

```text
npm run lint    # exit=0
npm run test    # 19 files, 155 tests passed
npm run build   # vue-tsc --noEmit + vite build, exit=0
```

### 5.4 OpenAPI

```text
python scripts/export_openapi.py
paths=49
TranslateRequest fields = text, doc_type, languages, terms, market, platform
```

`frontend/src/api/types.ts` 已按新 OpenAPI 重新生成。

## 六、待人工确认

1. 当前四份样例是离线规则渲染，不是真实模型输出。配置文本模型后，建议用同一组保温杯信息
   跑一次真实生成，核对模型是否稳定遵守标题切入点和卖点顺序。
2. Amazon 75 字符标题、五点 125 字符沿用项目已核验规则；若运营账号后台显示更严限制，
   以后台为准。
3. 美国/英国/德国/日本的市场购买动机目前是文案假设，未用用户资料验证；有资料后应回填 Skill。
4. 未新增认证、销量、价格、保修或功效依据；需要时由业务提供证书编号或检测报告后再写入正文。

停止等待人工确认，不继续扩大改动。