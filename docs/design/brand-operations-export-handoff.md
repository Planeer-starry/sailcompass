# 品牌运营方案 Word 和 PDF 导出接口

品牌运营页可导出当前展示的完整方案，包括示例和用户生成或调整后的版本。Markdown 由浏览器直接下载。Word 和 PDF 接入下列后端接口。

## 请求

`POST /api/v1/agents/brand-operations/export`

```json
{
  "format": "docx",
  "product": "不锈钢保温杯",
  "plan_markdown": "# 品牌定位\n\n正文……",
  "demo": false
}
```

- `format` 接受 `docx` 或 `pdf`。浏览器传当前显示的方案内容，接口只负责排版与渲染，沿用品牌运营页的会话权限校验。
- `plan_markdown` 必填，去除首尾空白后须非空，最长 16,000 字符，与运营生成接口相同。`product` 最长 120 字符，用于文档标题与文件名。`demo` 为真时在文档首页标注“示例方案”。
- Markdown 作为文本处理。保留标题、段落、加粗、列表、表格和换行，忽略原始 HTML 与远程图片，禁止渲染进程访问任意网址。

## 响应

成功返回 200 和非空二进制文件，并使用 UTF-8 文件名。建议复用现有报告导出模块的 Word、PDF 渲染及文件名处理。

| 格式 | Content-Type | 文件名示例 |
| --- | --- | --- |
| Word | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | 不锈钢保温杯-品牌运营方案.docx |
| PDF | `application/pdf` | 不锈钢保温杯-品牌运营方案.pdf |

设置 `Content-Disposition: attachment`，携带 `filename*=UTF-8''...`。失败使用项目现有 JSON 错误格式，参数无效返回 422，无权限返回 403，渲染失败返回可追踪的错误码。

## 验收

同一份中文方案分别导出为 Word 和 PDF，核对展示的版本、标题、列表、表格及分页。导出请求无需调用模型。验收还需覆盖示例标识、空内容、超长内容、特殊文件名和中英文混排。
