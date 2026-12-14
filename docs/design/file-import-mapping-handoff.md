# 文件拖入与表格识别 · 码道后端接口交接

商品工作台与仓库风险已接入第一版文件导入 Agent。当前运行契约见 [文件导入 Agent 接口](file-import-agent.md)。下文保留为完整映射能力的设计草案。

## 实施范围

实现从上传附件、提取表格到返回结构化草稿的后端链路。四层都交付，处理顺序为 **同义词 → 模糊匹配 → 用户可手动校正 → 按需 AI 建议 → 用户确认回到手动映射**。前三层在没有任何模型时仍可使用。

优先覆盖商品工作台、仓库库存与税费、日销量历史、竞品表格。图片和扫描 PDF 负责提取表格，提取后的字段映射仍走同一套四层。所有响应只返回草稿，业务保存、风险计算和发起报告继续走现有接口。前端由后续任务接入。

现状以代码为准。后端 `POST /api/v1/files/extract` 已提取 XLSX、CSV、TSV、DOCX、文字 PDF、TXT、Markdown 的文本及部分表格；前端 `fileFields.ts`、`warehouseFile.ts` 实现词表和基础识别。复用现有解包、编码、文件尺寸、图片解码、模型配置和业务校验。保留原路径、请求和 `{text,tables,truncated}` 响应，翻译、聊天附件等调用方继续使用它。原 `/api/v1/translate/ocr`、`/api/v1/images/analyze-table` 也保持兼容。

## 1. HTTP 接口

新增两个 v1 接口，成功响应直接返回对象，失败沿用现有 `ApiError` 包装。访问控制沿用同类文件入口和既有模型权限，默认上传不触发模型。拖入和点击选文件统一发同一请求。

| 方法和路径 | 请求 | 结果 |
| --- | --- | --- |
| `POST /api/v1/files/import-preview` | `multipart/form-data`，`file` 必填，`profile` 必填，`allow_ocr` 可选且默认 `false` | 解析文件得到 `source`，执行第 1、2 层，返回映射、草稿和问题 |
| `POST /api/v1/files/import-resolve` | JSON，`profile`、原样回传的 `source` 必填，`overrides` 默认 `[]`，`ai_assist` 默认 `false` | 用同一份表格快照重算；校正表头、确认映射或按需取 AI 候选 |

接口无状态。`source` 是原始文件提取后的表格快照，由客户端在当前导入交互中持有。改映射只传快照，无需再次读取原文件或重复 OCR。服务器不保存上传文件、快照或跨账号映射。resolve 重新校验所有客户端数据，快照和坐标只代表导入输入，不作为身份、授权或合规证据。每次 resolve 都从原始快照和**完整覆盖项**重算，AI 建议不进入下一次的已确认映射。相同快照与覆盖项的规则部分可复现，AI 留在独立建议状态。

### 上传与提取

- **表格**：沿用 XLSX、CSV（含引号内分隔符、UTF-8/BOM、GB18030）、TSV、DOCX 原生表格。支持说明行、空行、双行表头、多工作表、重复表头和纵向键值表。保留工作表名和实际行列位置，XLSX 编码保留前导零；公式只读缓存，未缓存时按空值处理，不执行公式、宏、外链。
- **文档**：文字 PDF 用现有 PDF 库按可确认的边界提取表格，并标记页码；边界不可信时提示校正或改传原表。DOCX、TXT、Markdown 无原生表格时，可识别清晰的 `字段：值` 键值对。普通段落、任意空格列不强行拼成数据行。
- **扫描 PDF / JPG / PNG**：先区分是否需要视觉识别。未显式传 `allow_ocr=true` 时返回 `OCR_REQUIRED`，不发送文件给模型；同意后复用图片解码和已配置视觉模型，输出逐页行列、原文及不确定单元格。扩展结构化提取适配器，避免把现有商品识别接口的摘要当原表。无视觉模型、超时或无法辨认时给出原表或清晰原图的恢复提示。演示模式不调用真实模型、不用固定样例假装读取上传文件。混合 PDF 有未处理页时在问题列表标明，状态不得为 `ready`。
- **边界**：两接口请求体上限 8 MiB（multipart 允许少量封装开销，文件本体仍为 8 MiB），最多 8 张表、每张 1,000 个非空行、64 列、单元格 24,000 字符、所有表单元格总共 400,000 字符。Office 解压规则沿用现有保护。文字 PDF 最多 40 页，需 OCR 的页最多 5 页，超过上限请拆分。拒绝加密、损坏、格式伪装及不支持的 XLS。超限整次失败，不能静默漏行。显式限制 JSON 原始字节和 OCR 渲染像素，防止解析或模型请求放大。

### 字段白名单与草稿用途

| `profile` | `kind` | 可映射目标字段 |
| --- | --- | --- |
| `product` | `product` | `product`、`selling_points`、`params`、`category`、`platform`、`market`、`languages` |
| `warehouse` | `stock` | `warehouse`、`sku`、`product`、`market`、`platform`、`stock_as_of`、`on_hand`、`reserved`、`lead_days`、`safety_stock`、`tax.status`、`tax.due_on`、`tax.amount`、`tax.currency`、`tax.reference` |
| `warehouse` / `sales_history` | `sales` | `day`、`units`，可选 `sku`、`warehouse`、`market`、`platform` 用于分组 |
| `competitor` | `competitor` | `name`、`price`、`currency`、`specs`、`sellingPoints`、`source` |

`product`、`competitor` 分别以 `product`、`name` 作为主字段；`stock` 完整校验复用 `WarehouseStock`；销量至少有 `day` 和 `units`。允许输出带缺项提示的部分草稿。单商品表多记录时逐条返回，由调用方选择；仓库多记录分别保留；竞品最多选自家商品和四条竞品后再交给现有对比页面。超出页面容量时返回 `SELECTION_REQUIRED` 提示及所有候选，不静默裁剪或替换顺序。

### 共享数据形状

以下 TypeScript 仅描述 JSON 契约。字段路径受上述白名单约束，金额和日期都按业务校验规则序列化。

```ts
type Profile = "product" | "warehouse" | "sales_history" | "competitor"
type Kind = "product" | "stock" | "sales" | "competitor"
type Axis = "column" | "row"
type Method = "alias" | "fuzzy" | "manual" | "ai"
type CellRef = { table_id: string; row: number; column: number }
type Source = {
  tables: {
    id: string                         // 本次快照内唯一，例如 t1
    name: string
    origin: "spreadsheet" | "document" | "pdf_text" | "ocr"
    page: number | null
    rows: { row: number; cells: string[] }[]
    uncertain_cells: { row: number; column: number }[]
  }[]
  unread_pages: number[]              // 已明确未读取的页码
}
type Binding = {
  axis: Axis
  index: number
  field: string | null                // null 表示主动忽略该位置
}
type Override = {
  table_id: string
  kind?: Kind
  layout?: "columns" | "key_value"
  header_rows?: number[]              // columns 模式一行或相邻两行
  bindings?: Binding[]
  ignored?: boolean                  // 整表忽略；为 true 时不传其他覆盖
}
type ResolveRequest = {
  profile: Profile
  source: Source
  overrides?: Override[]
  ai_assist?: boolean
}
type Mapping = {
  axis: Axis
  index: number
  label: string
  field: string | null
  method: Method | null
  state: "selected" | "suggested" | "unmapped" | "ignored"
  candidates: { field: string; method: Method; score: number | null }[]
}
type Issue = {
  code: string
  severity: "info" | "warning" | "error"
  message: string
  table_id?: string
  row?: number
  column?: number
  field?: string
}
type Preview = {
  profile: Profile
  status: "ready" | "needs_review" | "no_match"
  source: Source
  tables: {
    table_id: string
    kind: Kind | null
    layout: "columns" | "key_value" | null
    header_rows: number[]
    mappings: Mapping[]
  }[]
  records: {
    kind: Kind
    table_id: string
    row: number | null                 // 键值表整表一条，传 null
    values: Record<string, unknown>    // 税费字段以 tax 对象输出
    evidence: Record<string, CellRef>  // 以白名单字段路径为键
  }[]
  issues: Issue[]
  ai: {
    status: "not_requested" | "no_candidates" | "suggested" | "unavailable" | "failed"
    reason: string | null
  }
}
```

- 行列、页码均从 1 开始。XLSX/CSV 保留物理行号及列坐标；DOCX/PDF/OCR 以所选表格内提取结果为准，`page` 存在则是源文档页码。空行可以省略但后续行号不压缩。列式表的 `Binding.axis=column`；两列纵向键值表使用 `axis=row`，索引为键所在行，值从同一行第二列取。
- 自动通过和人工确认的映射为 `selected`。待选的最佳候选可放在 `field`，状态为 `suggested`，仅展示，不写入 `records.values`。无法识别用 `unmapped`。记录可部分返回，证据只包含实际读取出的值。用户最终选用的 AI 建议按 `method=manual` 返回。
- `ready` 表示至少一条草稿可用且没有阻断性问题；有部分结果或可校正的表头/类型/值问题，用 `needs_review`；读到了内容但未找到能处理的结构或字段，用 `no_match`。可校正的问题走 200 和 `issues`；缺少业务关键信息不能通过自动补零来变成 `ready`。原样回传 `source`，不要把草稿或模型文本拼回源表。

## 2. 四层规则

| 层 | 处理 | 结果边界 |
| --- | --- | --- |
| 1 · 同义词 | 按 profile/kind 登记标准字段和中英别名，以现有前端词库为基线。表头做 NFKC、去首尾空白、大小写归一和分隔符归一。保留括号单位参与语义校验。例：`货号 / Seller SKU → sku`，`Qty on hand / 账面库存 → on_hand`，`已预留 / Reserved Qty → reserved` | 表头、目标均唯一且语义确认时选中。库存在手、可售、锁定、在途各有含义。在途不得作为账面，已可售不得直接当账面，`数量 / Qty` 仅作为不确定候选 |
| 2 · 模糊匹配 | 仅处理未解决表头；按目标聚合别名得分，比较不同目标的最佳和次佳分数。可先用标准化 Damerau-Levenshtein 相似度 `1 - distance / max(len(a),len(b))`，按 Unicode 字符计数，取同目标最佳分。默认高分阈值 0.90、候选阈值 0.72、最小领先差 0.10，对短词和全数字标签只跑精确规则。阈值集中配置并固化样本测试 | 普通字段达到高分且满足领先差、表类型清楚、样本类型一致、无冲突时可选中。SKU、库存、销量、日期、金额、币种等关键字段经模糊匹配只给候选。低分不猜，分数可重算，禁止用重复列后者覆盖前者 |
| 3 · 手动映射 | 支持指定表类型、列式/键值式、首行或双行表头、目标字段及忽略。手动覆盖同一源位置的先前建议；更新自动映射后重跑冲突和字段值校验。需要忽略某自动邻列时显式传 `field:null` | 两列绑定同一字段时，确定的手动映射优先于自动匹配，落选列提示；两个手动绑定撞同一字段返回 422。手选只改映射，从原单元格取值，坏值仍保留待核对 |
| 4 · AI 辅助 | 仅显式 `ai_assist=true` 且有未决映射时执行，复用现有模型配置、权限及超时。每请求最多一次、默认 8 秒超时、最多 24 个待识别表头。只发送裁剪后的表头、目标字段定义和本地统计的值类型比例。返回 `{table_id,axis,index,field}` 白名单候选，不采纳模型生成的值 | 模型不能覆盖确定映射、不能补数、不能保存记录。拒绝越界位置及输出正文，模型分数不转换成确定匹配。未配置、超时、模型失败或演示模式时仍返回已有草稿和手动通道，不把整次请求变成 5xx |

表类型和表头先用有界规则判定。在前 20 个非空行尝试一至两行列式表头，同时识别两列键值模式，优先比较 profile 匹配的独立列数、关键字段及后续行类型一致性。标题说明和合计行不作为数据；不能确认的汇总行返回 `SUMMARY_ROW_REVIEW`，不把它自动并入明细。同分或语义冲突返回候选供手选。仓库多表按 sheet 分开，文件里多仓、同 SKU 或同名列不能靠顺序拼接。跨表关联仅按可唯一核对的身份组 `warehouse + sku + market + platform`；缺某字段时只在其余条件唯一匹配时建议关联，多候选需人工确认。`sales_history` 可以独立返回销量行，不假定归属。

### 取值、校验与错误

- **源值**：数量使用严格非负整数，库存和销量上限 10,000,000，`lead_days` 范围 1–365。支持明确的千分位分组，`1,5` 不解析为 15。保留显式 0，空白不默认 0。SKU 和凭证编号按字符串处理，保留前导零。保留原始列标签和单元格以供查看。OCR 不确定单元格返回 `OCR_VALUE_UNCERTAIN` 并从草稿跳过，手选列不消除单元格的不确定性，需更清晰的资料或人工录入。
- **日期和金额**：规范为有效的 `YYYY-MM-DD` 和十进制字符串。来源为无歧义的 XLSX 日期或明确年月日格式；`01/02/2026` 提示复核，不能猜日月顺序。存在金额时要求明确币种，`$` 不自动当 USD。保留税费金额/币种成对、`reserved <= on_hand` 校验。盈亏、税费状态或已可售数量无明确来源时不补。竞品链接只验证和返回文本，无需请求外站。
- **销量**：按明确的身份组和日期去重检查。同组同日冲突报 `DUPLICATE_SALES_DAY`，不累加；分组冲突时不跨组取值。14–90 天连续且为已结束日期（含零销量日）仍由当前预测流程校验，预览应提示缺日、重复或范围不足，不补日期、不做预测。库存草稿只有部分字段时提示缺项，仓库/税费业务模型的默认项由提交时原有逻辑决定。
- **问题码**：预览至少支持 `TABLE_KIND_AMBIGUOUS`、`HEADER_AMBIGUOUS`、`DUPLICATE_TARGET`、`REQUIRED_FIELD_MISSING`、`INVALID_FIELD_VALUE`、`OCR_VALUE_UNCERTAIN`、`SOURCE_INCOMPLETE`、`DUPLICATE_SALES_DAY`、`SUMMARY_ROW_REVIEW`、`SELECTION_REQUIRED`。返回可定位坐标和字段。AI 状态原因使用 `model_not_configured`、`demo_mode`、`timeout`、`invalid_output`、`provider_error` 等固定值。
- **HTTP 错误**：空文件、损坏及伪装内容 `400 VALIDATION_ERROR`；文件、JSON、表格或 OCR 页超限 `413 PAYLOAD_TOO_LARGE`；扩展不支持 `415 UNSUPPORTED_MEDIA_TYPE`；越界坐标、重复 table ID、手动重复目标或非法 kind/字段 `422 VALIDATION_ERROR`；需要 OCR 授权 `422 OCR_REQUIRED`；启用后无可用视觉服务 `503 VISION_UNAVAILABLE`，超时或供应商失败且无法形成有效提取用 `502 OCR_FAILED`。已有可解析表时用 200 与 `SOURCE_INCOMPLETE` 标明不可用的页。字段识别 AI 失败仅写进 `ai`；OCR 和字段建议的降级口径不同。
- **模型输入**：表头属于数据。模型禁用工具、联网和任意命令，只在后端枚举内返回结构化建议。清理 Markdown/HTML 等包装，屏蔽原始数据和模型凭证进入日志。上传、解压、PDF 和图片处理复用现有安全校验与限流。

## 3. 联调样例

首调 `multipart/form-data`：`profile=warehouse`，`file=warehouse.csv`，文件内容如下。

```csv
Seller SKU,仓库,商品,目标市场,平台,盘点日期,Qty on hand,锁定库存,到仓天数
0042,深圳仓,保温杯,美国,Amazon,2026-12-05,30,0,10
```

预期 `status=ready`。`records[0].values` 为 `{"sku":"0042","warehouse":"深圳仓","product":"保温杯","market":"美国","platform":"Amazon","stock_as_of":"2026-12-05","on_hand":30,"reserved":0,"lead_days":10}`。`evidence.sku` 为 `{"table_id":"t1","row":2,"column":1}`，锁定库存对应 `row=2,column=8`。AI 状态是 `not_requested`，也不会创建仓库记录。

遇到供应商用「备货量」作为内部表头，用户已确认它代表仓库账面量且文件里没有其他可用列，按原始位置发送手动映射。下例仅有两个字段，因此应返回部分草稿和 `REQUIRED_FIELD_MISSING`。

```json
{
  "profile": "warehouse",
  "source": {
    "tables": [{
      "id": "t1",
      "name": "表格",
      "origin": "spreadsheet",
      "page": null,
      "rows": [
        {"row": 1, "cells": ["SKU", "备货量"]},
        {"row": 2, "cells": ["0042", "30"]}
      ],
      "uncertain_cells": []
    }],
    "unread_pages": []
  },
  "overrides": [{
    "table_id": "t1",
    "kind": "stock",
    "layout": "columns",
    "header_rows": [1],
    "bindings": [{"axis": "column", "index": 2, "field": "on_hand"}]
  }],
  "ai_assist": false
}
```

要取 AI 候选，初次 resolve 可传同一份 `source`、去掉待判断位置的手动绑定、设置 `ai_assist: true`。AI 候选仅展示。用户核对后再发上例一类的请求完成确认。再次拖入附件时以前端新请求为准，避免先前的慢请求把新结果覆盖。

## 4. 码道验收

1. **兼容**：原文件提取 API 与 OCR/商品识图旧端点的请求、响应、错误及测试照旧；新增写入 OpenAPI 导出。确认两个新接口都不写业务记录、不触发报告或预测。
2. **四层**：用一份脱敏样表串起精确别名、可纠正的错拼、两个近似字段冲突、手选与忽略、AI 建议确认。断言 AI 开关默认关闭，提供商未配置、超时和非法结果都保留前三层；AI 建议不会让关键字段自动填入。
3. **表格**：多 sheet、双行表头、说明/空行、重复表头、两列键值表、DOCX、PDF、OCR 分别测试坐标和稳定性。验证不执行公式、OCR 低置信值不写草稿、扫描页未读明确提示。
4. **仓库和销量**：覆盖 `0042`、显式 0、日期、税费成对校验、同 SKU 跨仓、重复日期、预留大于库存、库存与在途/可售混淆、缺字段不补零；错误映射校正后，数值仍来自同一张快照。
5. **额度与隔离**：测试原始请求字节上限、压缩包解压上限、假文件、加密 PDF、坐标越界、目标字段白名单、未授权的模型调用和日志脱敏。以现有测试客户端和模型 stub 复跑，提交新增测试结果与一份跨四层的接口响应样例。

建议实现拆在现有 `backend/app/api/v1/file_intake.py` 路由、`backend/app/domain/file_intake.py` 提取与独立映射模块。领域代码只处理稳定数据和确定性校验，视觉/语言模型接入由 agents 与现有配置层负责。
