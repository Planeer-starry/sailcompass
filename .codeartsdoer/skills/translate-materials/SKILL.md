---
name: translate-materials
description: 跨境电商翻译材料类型规范。当翻译商品上架文案、产品说明书、商务合同、包装标签或自定义材料时，按对应类型的语气、结构、必保留元素和禁做事项处理。每条规范附可核验的官方依据。
---

# 翻译材料类型规范

## 适用

翻译 Agent 收到 `doc_type` 时，按下面第五节对应规范处理。
接入位置：`backend/app/agents/prompts/translate.md`（提示词 +
`backend/app/domain/translate_types.py`（类型到规范的映射）。

## 通用规则（所有材料类型）

1. **型号、数字、计量单位、认证编号原样保留**。不做本地化换算（英寸→厘米、
   华氏→摄氏），除非原文明确要求换算；即使换算也必须保留原文数值。
2. **认证标识文字不改写**：CE / FCC / UL / RoHS / PSE / KC / UKCA / RCM
   等标记本身及其编号保持原样。
3. **不确定的法律或技术术语**：保留原文 + 括号注释，不臆测。
   例：`Force Majeure（不可抗力）`。
4. **原文缺字或模糊**：用 `［无法辨认］` 标注，不补全、不猜测。
5. **不缩写、不合并原文段落**：段落结构对应原文。
6. **中文对照必须给出**：每种目标语言后附「中文对照」小节（产品既有格式）。

## 一、商品上架文案（product_listing）

**适用**：标题、五点描述（bullet points）、详情描述、A+ 页面文字。

**翻译原则**
- 有卖点、可读性强，符合目标市场表达习惯
- 短句优先；标题控制在平台字符上限内
- 不夸大、不承诺无法证明的效果

**必保留元素**
- 产品型号、规格数字、单位
- 认证编号（如有）
- 品牌名（不音译，保留原文或官方译名）

**禁做事项**
- ❌ 编造数据、测试结果、销量、排名
- ❌ 使用「最好」「第一」「100%」「guaranteed」「no.1」等绝对化用语
- ❌ 添加原文没有的认证标识或医疗/功效宣称
- ❌ 超过平台字符上限（如 Amazon 标题 75 字符）

**平台字符限制（Amazon 2026 新政）**
- 商品名称（Item name）：≤75 字符（含空格）
- 商品亮点（Item highlights）：≤125 字符
- 大写规则：每个单词首字母大写，不得全大写

**依据**

| 依据 | URL | 核验 |
|---|---|---|
| 中国《广告法》第九条（禁止"国家级/最高级/最佳"等绝对化用语） | https://scjgj.cq.gov.cn/zz/jjq/zwgk/fdzdgknr_146781/lzyj_146821/fg/202012/W020230106412780163509.pdf | verified（2026-12-02 curl 200） |
| Amazon 商品详情页面规则（标题 75 字符 / 要点 125 字符 / 大写规则） | https://sellercentral.amazon.co.za/help/hub/reference/external/G200390640 | verified（curl 200） |
| Amazon 标题 75 字符新规公告 | https://sellercentral.amazon.ca/help/hub/reference/external/GQHQGBTD7XB7EECN | verified（curl 200） |
| 美国 FTC Act §5（广告真实性，禁止欺骗性表述） | — | **待核实**：ftc.gov 实测 404 且反爬，需浏览器人工核验 |
| 欧盟 UCPD 2005/29/EC（不公平商业行为指令） | https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32005L0029 | **待核实**：EUR-Lex 返回 202 挑战页，需浏览器人工核验 |

## 二、产品说明书（user_manual）

**适用**：安装步骤、使用方法、维护保养、安全警告、故障排除。

**翻译原则**
- 步骤清楚、短句、祈使句、可操作
- 一条步骤一件事，不用复合长句
- 安全警告**必须完整保留**，不得简化或合并
- 术语前后一致（同一概念全文同一译法）

**必保留元素**
- 型号、规格、电压/功率/容量等参数与单位
- 安全警告等级词（Danger / Warning / Caution 对应危险/警告/注意）
- 认证编号、批次号
- 图号、步骤编号

**禁做事项**
- ❌ 省略或合并安全警告
- ❌ 意译技术术语（如 torque 不能译成"力气"）
- ❌ 改动参数数值或单位
- ❌ 删除原文的警告图标说明文字

**依据**

| 依据 | URL | 核验 |
|---|---|---|
| IEC/IEEE 82079-1:2019《产品使用信息编制 第1部分：原则与一般要求》 | https://webstore.iec.ch/en/publication/29075 | verified（curl 200；标准正文付费，仅可引用标准存在与适用范围） |
| 欧盟通用产品安全法规 GPSR (EU) 2023/988 | https://legilux.public.lu/eli/reg_ue/2023/988/jo | verified（curl 200） |
| 欧盟机械指令 2006/42/EC（说明书需用目标国官方语言） | https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32006L0042 | **待核实**：EUR-Lex 返回 202 挑战页，需浏览器人工核验 |

## 三、商务合同（business_contract）

**适用**：销售合同、采购合同、代理协议、保密协议、订单条款。

**翻译原则**
- 条款严谨、正式、法律语体
- **法律术语用固定译法**，不创造新译法
- 条件句、限定语、除外条款必须完整对应
- 数字（金额/日期/期限）双重核对

**必保留元素**
- 金额、币种、日期、期限
- 责任条款、违约责任、争议解决方式
- 适用法律、管辖法院/仲裁机构
- 贸易术语（FOB/CIF/EXW 等**不翻译**，保留英文缩写）
- 合同编号、双方名称

**禁做事项**
- ❌ 意译法律术语（如 "shall" 译为"应该"而非"应"）
- ❌ 模糊化责任条款（不得把"承担全部责任"译为"负有一定责任"）
- ❌ 省略限定语（"including but not limited to" 不能只译"包括"）
- ❌ 改动金额、期限、比例
- ❌ 把贸易术语译成中文（FOB 就是 FOB）

**依据**

| 依据 | URL | 核验 |
|---|---|---|
| Incoterms 2020（ICC 官方国际贸易术语解释通则） | https://iccwbo.org/business-solutions/incoterms-rules/ | verified（curl 200） |
| CISG《联合国国际货物销售合同公约》状态 | https://uncitral.un.org/en/texts/salegoods/conventions/sale_of_goods/cisg/status | verified（curl 200） |
| CISG 公约文本（联合国官方） | https://legal.un.org/Avl/ha/ccisg/ccisg.html | verified（curl 200） |
| 中国《民法典》涉外合同规定 | — | **待核实**：未找到可直接访问的官方条文页，需人工核验 |

## 四、包装标签（packaging_label）

**适用**：产品包装、标签、吊牌、说明书首页的标签区。

**翻译原则**
- 短、清晰、符合目标国标签法规
- 强制标注项一个不能少
- 警示语用法规认可的固定译法

**必保留元素**
- 成分/材质清单
- 原产地（Made in China 等）
- 净含量/规格
- 警示语（如 "Keep out of reach of children"）
- 认证标识与编号
- 生产日期/保质期/批次号

**禁做事项**
- ❌ 漏掉强制标注项
- ❌ 改动认证标识文字或图形说明
- ❌ 把原产地改成目标国
- ❌ 简化成分表

**依据**

| 依据 | URL | 核验 |
|---|---|---|
| 美国 21 CFR Part 101（食品标签法规，FDA） | https://www.ecfr.gov/on/2024-11-12/title-21/chapter-I/subchapter-B/part-101/ | verified（curl 200） |
| 日本 JIS 标准（经济产业省关东局） | https://www.kanto.meti.go.jp/seisaku/jis/ | verified（curl 200） |
| 日本 JIS 标记制度（JISC 官网） | — | **待核实**：jisc.go.jp 返回 502 |
| 欧盟 GPSR 标签要求 | https://legilux.public.lu/eli/reg_ue/2023/988/jo | verified（curl 200） |
| 美国 FDA 消费品标签要求（化妆品/器械等分品类） | — | **待核实**：未找到单一官方汇总页，需按品类分别核验 |

## 五、其他 / 自定义（other / custom）

**适用**：不属于以上四类的材料，或用户自定义类型。

**翻译原则**
- 通用商务翻译，保持原文语气与结构
- 不擅自套用上述任一类型的严格规则
- 用户自定义类型名保留原文

**依据**：无特定规范。

## 六、依据核验状态汇总

```
总计 16 条依据
  verified（curl 实测 200）: 11 条
  unverified（待核实）:       5 条

待核实清单与原因：
1. FTC Act §5            — ftc.gov 404 / 反爬
2. EU UCPD 2005/29/EC    — EUR-Lex 202 挑战页
3. EU 机械指令 2006/42/EC — EUR-Lex 202 挑战页
4. 中国《民法典》涉外合同  — 未找到可直接访问的官方条文页
5. 日本 JISC 标记制度页    — jisc.go.jp 502
6. 美国 FDA 分品类标签    — 无单一官方汇总页
```

**核验方法**：`curl -s -o /dev/null -w "%{http_code}" -L -A "<浏览器UA>" <url>`，
返回 200 才标 verified。202（挑战页）/ 404 / 502 一律标待核实，
**不编造 URL、标准号或条款编号**。
