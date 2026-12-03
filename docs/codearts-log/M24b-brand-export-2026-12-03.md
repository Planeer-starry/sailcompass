# M24b 品牌运营方案导出（Word / PDF）

- 日期：2026-12-03
- 分支：feat/m24b-brand-export（自 origin/feat/v6-baseline = d5404fe 创建，867 passed 基线）
- 交付方式：git worktree m24b-wt 隔离交付（主仓库 feat/v6-baseline 有外部前端未提交改动，全程未触碰）
- 状态：未 commit，停等确认

## 交付内容

POST /api/v1/agents/brand-operations/export：品牌运营方案导出 Word / PDF 二进制文件。

- 请求：`{format: "docx"|"pdf", product: ≤120字符, plan_markdown: 去空白非空≤16000 UTF-16 单元, demo: bool}`
- 成功 200 + 非空二进制；Word MIME `application/vnd.openxmlformats-officedocument.wordprocessingml.document`、PDF MIME `application/pdf`
- `Content-Disposition: attachment; filename*=UTF-8''<percent-encoded>`（RFC 5987，urllib.parse.quote）
- 失败沿用项目 JSON 错误结构：422 VALIDATION_ERROR / 403 FORBIDDEN / 401 SESSION_EXPIRED / 500 EXPORT_RENDER_FAILED

### 权限口径（用户确认的折中方案）

任务描述中「沿用 plan 校验逻辑」与硬性用例「未登录/无权限 → 401/403」存在冲突（plan 接口本身不拒绝任何身份，前端品牌页无登录守卫、访客可导出示例方案）。经确认采用折中：

| 身份 | 行为 |
| --- | --- |
| visitor（无 Cookie） | 200 可导出（含示例方案，前端访客场景不破坏） |
| 失效 Cookie | 401 SESSION_EXPIRED |
| machine（X-App-Key）/ legacy（未启用账号） | 403 FORBIDDEN |
| user / admin | 200 |

## 实现要点（复用而非重写）

1. **渲染复用现有 exporters 包**：`backend/app/exporters/docx.py`（python-docx）与 `pdf.py`（PyMuPDF）新增 `build_plan_docx` / `build_plan_pdf`，复用现有 `_init_styles` / `_style_run` / `_add_footer` / `_Writer` 等基建；报告导出（build_report_*）零改动。
2. **Markdown 渲染规则**：保留标题分级（#/##/###+ → 16/13/11.5pt）、段落、行内 `**加粗**`（docx 真 bold run；pdf 片段级 insert_text）、无序/有序列表（List Bullet/List Number）、表格（docx 真 Table Grid 表格，pdf 行拼接）、换行。原始 HTML（含 `<img>` 远程图片标签）整行忽略——纯文本管线天然不访问网络（安全红线：禁止渲染进程访问任意网址）。
3. **PDF 粗体实现**：惰性探测粗体中文字体（Windows 微软雅黑 Bold msyhbd.ttc / Linux NotoSansCJK-Bold），逐片段 insert_text + font.text_length 折行；字体缺失时降级为标题色普通字（内容保留）。**实测完整字体嵌入达 16.8MB，保存前 doc.subset_fonts() 子集化后降至 263KB**。
4. **示例标注**：demo=true 时文档首页标题下标注「示例方案」（docx 琥珀色加粗段 / pdf 琥珀色文字），不影响正文。
5. **文件名**：`{产品名}-品牌运营方案.{ext}`；复用报告导出的 `_safe_filename_docx` 非法字符清洗；product 为空用默认名「品牌运营方案」；截 60 字符（与前端 `slice(0,60)` 一致）。
6. **导出绝不调用模型**：handler 纯排版渲染，不触碰 llm_config / call_llm / stream；测试断言 llm_calls == 0。
7. **参数校验**：`domain/brand_operations.py` 新增 `normalize_export_payload`（product ≤120 字符按 len、plan_markdown ≤16000 按 UTF-16 单元与生成接口同口径）；format 非法由 Pydantic Literal → FastAPI 422 VALIDATION_ERROR。

## 测试（真实执行）

- 新增 `backend/tests/api/test_v1_m24b_brand_export.py`：20 用例
  - 权限 5：visitor 200 / user+admin 200 / 失效会话 401 SESSION_EXPIRED / machine 403 / legacy 403
  - 校验 5：空正文 422 / 超 16000 UTF-16 → 422 / 恰 16000 → 200（边界）/ product 超 120 → 422 / format 非法 422
  - 成功 4：docx（MIME+PK 魔数+文件名）/ pdf（MIME+%PDF 魔数+文件名）/ 默认文件名 / 非法字符清洗
  - 排版 3：docx 元素（标题分级/真加粗/列表样式/表格行列与单元格/HTML 忽略/无 demo 标注）/ pdf 元素与分页（>1 页、<5MB 子集化）/ demo=true 双格式标注「示例方案」
  - 失败与约束 3：monkeypatch 渲染失败 → 500 EXPORT_RENDER_FAILED / llm_calls==0 / openapi 含新路径
- **全量 pytest：887 passed / 0 failed（867 基线 + 20 新增，约 190s）**

## 真实验收（全栈 TestClient + 真实登录会话，产物在 backend/acceptance/）

| 验收项 | 结果 |
| --- | --- |
| 登录 user 导出 docx | 200、MIME 正确、37,715 字节、12 项排版检查全过（标题/加粗 run/列表/4 行 3 列表格/HTML 忽略） |
| 登录 user 导出 pdf | 200、application/pdf、273,170 字节、粗体字体子集化嵌入（Microsoft YaHei Bold） |
| 长方案 PDF 分页 | 7 页自动分页、344,377 字节 |
| demo=true | docx 与 pdf 首页均含「示例方案」标注 |
| 访客（无 Cookie）导出 | 200、37,738 字节（前端访客示例导出场景可用） |
| 空正文 / 超长 | 422 VALIDATION_ERROR |
| product 为空 | 默认文件名「品牌运营方案.docx」 |
| 中文文件名编码 | `filename*=UTF-8''%E4%B8%8D%E9%94%88...` 解码 == 不锈钢保温杯-品牌运营方案.docx |
| llm_call 记录 | 0 条（导出不调用模型） |

落盘文件（backend/acceptance/）：不锈钢保温杯-品牌运营方案.docx / .pdf、长方案-品牌运营方案.pdf、示例-不锈钢保温杯-品牌运营方案.docx / .pdf、访客-示例-品牌运营方案.docx、品牌运营方案.docx。

## openapi

- `docs/api/openapi.json` 已重新导出：paths 71 → 72（+1：/api/v1/agents/brand-operations/export）

## 局限（诚实说明）

1. PDF 表格沿用报告导出的行拼接渲染（非真表格线），docx 为真表格；如需 PDF 真表格线需后续扩展 `_Writer`。
2. PDF 粗体依赖系统粗体中文字体（本机 msyhbd.ttc 实测可用）；Linux 无 Noto Bold 时降级为标题色普通字（内容不丢、无粗体形态）。
3. docx 行内加粗按 `**text**` 解析；残缺/嵌套标记按纯文本清洗（与报告导出 `_clean` 行为一致）。
4. 验收采用 TestClient（完整 ASGI 栈：中间件/路由/响应头真实），未起独立 uvicorn 进程；文件「打开确认排版」以 python-docx / PyMuPDF 读回结构断言代替人工目检。
5. ruff 本机未预装（历史同样局限），验证以 py_compile + 全量 pytest 为准。
6. `backend/acceptance/` 验收产物当前未跟踪（untracked），由确认后决定入库或清理。

## 变更文件清单

- 修改：backend/app/api/v1/brand_operations_v1.py（export 端点 + 文件名 helper + import）
- 修改：backend/app/api/v1/schemas.py（BrandPlanExportRequest）
- 修改：backend/app/domain/brand_operations.py（normalize_export_payload）
- 修改：backend/app/exporters/docx.py（build_plan_docx + 渲染辅助）
- 修改：backend/app/exporters/pdf.py（build_plan_pdf + rich_text/rich_markdown + 粗体字体探测 + save(subset)）
- 修改：docs/api/openapi.json（+1 路径）
- 新增：backend/tests/api/test_v1_m24b_brand_export.py（20 用例）
- 新增：本日志