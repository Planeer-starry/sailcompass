# 生图预览与原图下载 · 码道后端交接

## 交付目标

生图工作台已经支持点击生成结果、历史图集和参考图查看大图。生成结果与历史图集都从响应里的 `url` 加载图片，「保存原图」也使用同一个地址。后端需要让已生成的图片在本次生成、刷新页面、重新登录及服务重启后仍可读取，并按会话校验图片归属。上传参考图的本地预览已由浏览器处理。

把生成图统一保存为持久资产，再返回由应用提供的同源图片地址。保持生图请求参数、历史图集响应结构、批量删除协议与多图生成策略兼容。已有前端可直接使用以下 `url`，无需联动改版。

## 接口约定

### `POST /api/v1/images/generate`

保留现有请求。每张成功图片先保存字节、写入 `image_asset` 并取得 `id`，然后返回可直接访问的 `url`。在一次生成多张时，响应中成功图片保持生成顺序。演示结果使用同样的保存和访问流程，保留 `demo: true`。正常结果保留现有 `consistency_degraded` 和可选的 `note`。

```json
{
  "images": [
    {"id": 42, "url": "/api/v1/images/42/content/original.png"},
    {"id": 43, "url": "/api/v1/images/43/content/original.jpg"}
  ],
  "demo": false,
  "consistency_degraded": false
}
```

允许部分成功。`images` 仅返回确实能读取的图片，前端按请求张数和成功张数的差值提供重试。全部失败时使用现有 `IMAGE_GENERATE_FAILED` 错误响应。失败图片不写入历史图集。若文件已写入但记录提交失败，应清理该次产生的独占文件。

### `GET /api/v1/images?limit=60`

保留现有账号范围、倒序排序和 `limit` 行为。图集里的 `url` 与生成时返回的地址一致，且不会随供应商签名过期。继续排除已删除的记录，并保留现有拍照原图列表接口。以下是生成图条目。

```json
{
  "images": [
    {
      "id": 42,
      "kind": "main",
      "scene": "outdoor",
      "url": "/api/v1/images/42/content/original.png",
      "demo": false,
      "created_at": 1796443200.0
    }
  ]
}
```

`created_at` 沿用 Unix 秒。暂时无法恢复原图的旧记录可保留，`url` 返回空字符串，前端会显示「图片暂不可用」。

### 新增 `GET /api/v1/images/{asset_id}/content/{filename}`

| 项目 | 约定 |
| --- | --- |
| `asset_id` | `image_asset.id`，正整数 |
| `filename` | 固定使用 `original.png` 或 `original.jpg`，与资产实际格式一致。前端从 URL 末尾读取下载扩展名 |
| 身份 | 使用同源会话 Cookie 与现有图片访问范围。浏览器的图片请求和下载链接不发送自定义 `X-App-Key` 请求头 |
| `200` | 返回原图二进制，`Content-Type` 为 `image/png` 或 `image/jpeg`，`Content-Disposition: inline`。同一 URL 供图片预览和同源下载使用 |
| 缓存 | `Cache-Control: private, no-store`，并发送 `X-Content-Type-Options: nosniff` |
| `404 NOT_FOUND` | ID 不存在、图片不在当前会话范围、已删除、格式后缀不匹配或该文件无法恢复 |
| `401 SESSION_EXPIRED` | 复用当前失效会话的处理方式 |
| `503 SERVICE_UNAVAILABLE` | 存储暂时不可用，便于和永久缺失区分 |

先校验会话范围和软删除状态，再从存储读取文件。`filename` 只用于校验和展示，读取位置由资产记录里的存储键决定。管理员预览遵循图集现有归属规则。访客按现有演示范围读取，无法读取登录账号的图片。`GET` 只读取已经保存的内容，不调用模型或供应商。

## 存储、兼容与删除

1. **新增图片**。把供应商临时 URL 或 Base64 转成字节。远程图片复用现有安全下载和大小限制，Base64 解码后也验证大小和图片格式。保留完整原图，响应和图集字段均使用应用自己的内容地址。
2. **持久化**。本地使用服务端持久挂载目录，避免部署或前端重新构建时丢失文件。对象存储使用私有对象，由内容接口读取。数据库记录实际写入位置和后端，避免把仅落盘的资产标成 OBS。新私有资产避开 `/static/generated/` 等公开静态挂载。
3. **旧图**。现存本地文件和库内 Base64 可按资产归属迁移并补齐同源 `url`。供应商旧链接仅在受控迁移中尝试下载，已失效且无原始字节时返回空 `url`。涉及现有公开静态地址的资产迁移后，确认旧地址不能绕开新的账号检查。
4. **删除**。保留 `POST /api/v1/images/batch-delete` 的幂等回执。逻辑删除成功后，立即从图集剔除，旧内容 URL 返回 `404`。物理回收在提交后执行，考虑其他记录对同一内容的引用。

## 验收

- 分别覆盖演示图、供应商返回临时 URL、供应商返回 Base64。生成后点击结果能看到原图，刷新、重新登录和服务重启后仍可从图集打开。
- 验证 JPG 和 PNG 均能通过现有「保存原图」下载，文件扩展名与实际字节类型匹配。
- 同批请求 3 张，仅有 2 张成功时返回 2 张可读图片，图集新增 2 条，页面可重试缺失的 1 张。全部失败时不增加空记录。
- 账号 A 能直接打开其图片 URL，账号 B 和未登录访客访问相同链接返回 `404`。删除后，A 使用旧 URL 也返回 `404`。
- 旧图记录覆盖本地文件仍在、仅剩 Base64、供应商地址失效三类。前两类仍可查看，失效且无法恢复的条目显示不可用。
- 更新项目 OpenAPI，补充内容路由的二进制响应及 `404` 等错误，并用现有前端完成浏览器联调。

实现参考 `backend/app/api/v1/images_v1.py`、`backend/app/agents/image_gen.py`、`backend/app/storage/repository.py`、`backend/app/storage/objects.py`。前端回归入口是 `frontend/src/views/ImageStudio.vue`。
