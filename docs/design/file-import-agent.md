# 文件导入 Agent · 第一版接口

商品工作台与仓库风险复用同一个导入预览。工作台的独立拍照填表入口继续使用现有拍照接口。原 `POST /api/v1/files/extract` 合约可用于尚未迁入预览的功能。

| 接口 | 请求 |
| --- | --- |
| `POST /api/v1/files/import-preview` | Multipart 的 `file`、`profile=product\|warehouse`，可选 `allow_ocr`、`ai_assist`，均默认关闭。 |
| `POST /api/v1/files/import-resolve` | JSON 的 `profile`、上一次返回的 `source`、完整 `overrides` 列表。可选 `ai_assist`，默认关闭。前端改映射时不重复上传原文件。 |

响应中 `source` 是这次导入的可重放快照，包含 `tables`（表名、原值、原始行号、OCR 标记）、`chunks`（文本及页号或正文来源标签）和 `truncated`。界面拿着快照发下一次校正请求。服务器逐次校验文件及快照限额。

- `kinds` 为识别结果。可自动分类商品、库存、销量，也能提示发现竞品表或普通文档。第一版支持商品、库存和日销量填表。
- `sections` 是各张表的分类、表头行、字段映射和逐条草稿。草稿的 `fields[field]` 带原值 `value`、行号 `line`、列号 `column`。
- `highlights` 为带来源的要点，`issues` 为需核对的问题。`proposals` 是可勾选的 AI 正文候选，每个值必须来自原文指定片段。`ai_status` 表示本次 AI 是否可用。
- 告警、缺失字段和 OCR 候选需要核对。导入和校正只生成预览，写进表单由用户确认，保存、预测及报告生成走原流程。

校正示例。表索引、表头序号和列索引均从 0 开始，展示的物理行号从 1 开始。

```json
{"profile":"warehouse","source":{"tables":[{"name":"库存","rows":[["SKU","备货量"],["A-1","30"]],"positions":[1,2],"ocr":false}],"chunks":[],"truncated":false},"overrides":[{"table":0,"kind":"stock","header":0,"columns":[{"column":1,"field":"on_hand"}]}]}
```

`field:null` 表示忽略列。手动覆盖优先，两个手动列绑定同一目标返回 400。在途、可售、预留列不能绑定为账面库存。

错误沿用项目 `ApiError`。未同意 OCR 返回 `OCR_REQUIRED`，未配置识图返回 `VISION_UNAVAILABLE`，附件或快照超限返回 413。部署时前端与后端同时发布。源码验收用例见 `backend/tests/api/test_file_import_agent.py` 和 `frontend/tests/e2e/file-import-assistant.spec.ts`。
