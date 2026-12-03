# M22 生图主体一致性（拍照原图参考 + 主体锚定）实施日志

- 日期：2026-12-03
- 分支：`feat/m22-image-consistency`（自 `feat/v6-baseline` 343c799）
- 设计依据：`.codeartsdoer/plans/m22-image-consistency/design.md`（§2.2 四合同 C-STORAGE-SOURCE@1 / C-API-SOURCE@1 / C-API-GENERATE@1 / C-AGENT-ANCHOR@1，全部 READY）

## 一、目标

打通「拍照识别原图 → 生图参考」链路，提升多图生成的商品主体一致性：

1. 识图成功时把上传原图存入 `image_asset`（kind="source"，原图字节随 DB 记录），响应返回 `source_asset_id`；
2. 提供拍照原图列表与内容读取两个端点（跨账号隔离）；
3. 生图参考图三级优先级解析（手动参考 → 指定 source → 最近 source），count>1 时首图作后续张参考；
4. 确定性主体锚定短语注入生图提示词（无 LLM 调用，零命中零破坏）。

## 二、接口契约

| 方法与路径 | 行为 |
| --- | --- |
| `POST /api/v1/images/analyze` | 非 demo 识别成功时原图随记录保存（`data` 二进制列），响应注入 `source_asset_id`；demo / 识别失败不保存不注入 |
| `GET /api/v1/images/sources?limit=10` | 当前用户最近 source 图 `{"sources": [{id, url, created_at}]}`，limit 路由层夹取 1..60，跨账号隔离（legacy/machine 不隔离） |
| `GET /api/v1/images/sources/{asset_id}/content` | 归属校验后返回原图字节 + 正确 Content-Type；未命中 / 非 source / 非本人一律 `404 NOT_FOUND`（不泄露存在性） |
| `POST /api/v1/images/generate` | 参考图三级解析逐级回退；`source_asset_id` 非法 400 / 不存在 404；首图参考失败收敛为 `consistency_degraded=true` + note，不中断；demo 分支行为完全不变 |

响应新增字段：`generate` 恒返回 `consistency_degraded: bool`（未降级为 false），降级时额外 `note: "首图生成失败，后续图已降级为文生图，主体一致性不保证"`。

## 三、实现要点

- **存储层**：`ImageAsset.data`（`LargeBinary nullable`）列 + db.py 幂等 ALTER 迁移（与 owner_id 行同模式）；仓储三处同步 `add_image(..., data: bytes = b"")`、`get_image(asset_id)`、`list_source_images(limit, owner_id)`；`list_images` 过滤 kind=="source"（图集语义不变）。
- **API 层**：analyze 保存与识别同一成功路径内完成（DB 异常冒泡 500 不吞识别结果）；generate 三级解析在路由层逐级进行，`int(req.source_asset_id)` 校验链最前，校验错误在任何生图调用之前抛出（无半次生成）。
- **Agents 层**：`subject_lock.build_subject_anchor(product, description, kind)` 纯函数（材质/颜色/容量/结构四类词表，确定性，零命中空串）；`_build_prompt` 开头注入锚定语（零命中逐字符一致）；`extract_reference_bytes(item)` 三形态（image_b64 / image_path(GEN_DIR) / image_url）任一失败收敛 None。
- **seed 逻辑不实现**：Seedream seed 实测不可靠，用户明确不做。
- **原图存储唯一方案**：DB 二进制列，storage 字段仅作后端标识记录，不做 OBS 上传原图。

## 四、改动文件清单

| 文件 | 改动 |
| --- | --- |
| `backend/app/storage/models.py` | `ImageAsset` 新增 `data` 列（LargeBinary nullable） |
| `backend/app/storage/db.py` | image_asset.data 幂等 ALTER 迁移 |
| `backend/app/storage/repository.py` | Protocol/Memory/Sql 三处 add_image data 参数、get_image、list_source_images、list_images 过滤 source |
| `backend/app/api/v1/images_v1.py` | analyze 保存 source + 注入 source_asset_id；sources 列表与 content 端点；generate 三级参考解析与降级标注 |
| `backend/app/api/v1/schemas.py` | `GenerateImageRequest` 追加 `source_asset_id: str = ""`、`auto_source: bool = False` |
| `backend/app/agents/subject_lock.py` | 新文件：build_subject_anchor 纯函数 |
| `backend/app/agents/image_gen.py` | _build_prompt 锚定语注入；新增 extract_reference_bytes |
| `backend/tests/api/test_v1_m22_image_consistency.py` | 新增 22 个 API 行为用例 |
| `backend/tests/unit/test_subject_lock.py` | 新文件：22 个锚定语/提示词用例 |
| `backend/tests/unit/test_image_asset_repo.py` | 追加 13 个仓储双实现用例 |
| `frontend/src/stores/photoSource.ts` | 新文件：Pinia store（sourceAssetId/previewUrl，set/clear） |
| `frontend/src/api/endpoints/images.ts` | source_asset_id/auto_source/consistency_degraded/note 类型与 listSources 封装 |
| `frontend/src/components/fill/PhotoFill.vue` | 识别成功存 source_asset_id 与本地预览 |
| `frontend/src/views/ImageStudio.vue` | 无手动参考自动带 source_asset_id、参考来源徽标、清除参考、降级 note 展示 |
| `docs/api/openapi.json` | 重新导出（68 → 70 paths） |

## 五、新增测试（共 57 个）

API 行为（22，`tests/api/test_v1_m22_image_consistency.py`）：

| 分组 | 用例 |
| --- | --- |
| analyze 保存 | 识别成功保存并返回 source_asset_id；demo 不保存；识别失败不保存 |
| sources 列表 | 形状与最新在前；limit 夹取；跨账号隔离 |
| content 端点 | 字节与 Content-Type；空 data 200+空 body；不存在/非 source 404；跨账号 404；machine key 不隔离 |
| 三级优先级 | reference_image 最高；source_asset_id 次之（非法 400 / 不存在 404 / 空 data 400）；auto_source 最近一张 |
| 首图参考 | count=3 第 2/3 张带首图参考；首图 error 降级 + note 精确文案；提取失败降级 + note；count=1 恒 false；demo 形状不变 |

主体锚定（22，`tests/unit/test_subject_lock.py`）：全要素命中拼接、单要素命中、零命中空串、空输入（空串/空白/None）、kind 仅变措辞（detail「同主体可变换构图」）、容量变体（500ml/1.5L/12 oz/500克/3kg/800g/500kg）、确定性同输入同输出、_build_prompt 锚定语注入最前、零命中与既有措辞逐字符一致。

仓储双实现（13，`tests/unit/test_image_asset_repo.py`，memory+sql 参数化）：data 往返、get_image 未命中 None、get_image 默认空 data、list_source_images 过滤 kind/owner 与排序、limit 夹取、list_images 排除 source、memory 与 sql source 行为等价。

## 六、验收记录（真实执行）

### 6.1 pytest（基线 767 + 新增 57 = 824）

```
824 passed, 2 warnings in 181.59s (0:03:01)
```

- 0 failed / 0 error，与 T4 两次全量结果一致，本任务复跑确认。
- 新增 57 = API 22 + 主体锚定 22 + 仓储 13。

### 6.2 真实流程（TestClient 脚本 + .env 真实模型配置，admin 会话）

- 脚本为临时文件（系统临时目录，不入仓库），走 .env 真实配置：VISION（open.bigmodel.cn 智谱）与 IMAGE（ark.cn-beijing.volces.com 火山方舟，Seedream doubao-seedream-5-0-pro-260628）。
- `generate_scene_image` 仅加观测包装（只记录实参，真实调用不变），image_gen logger 全量捕获作为日志证据。

**a) analyze 识图并保存 source —— 真实成功**

```
登录: 200 {"user": {"id": "user-b3e1845a7cf342a4", "username": "admin", "role": "admin"}}
analyze: 200 耗时 2.0s
{"image_type": "product", "product": "", "category": "食品饮料", "selling_points": [],
 "params": {}, "source_text": "", "uncertain": [], "source_asset_id": 7}
>>> source_asset_id = 7
GET /sources: 200 {"sources": [{"id": 7, "url": "/api/v1/images/sources/7/content",
 "created_at": 1796277339.1227436}]}
```

- 原图字节已随 source 记录落库；`url` 恒为 content 端点相对路径。
- 测试照片为脚本用 PIL 绘制的蓝色保温杯产品图（JPG，模拟拍照原图）；vision 模型识别 category 正常但 product 未识别出名称，属识图模型对简笔画的正常局限。
- 复跑说明：脚本共运行两次（第一次发现生图欠费，第二次复跑确认欠费未解除）。第二次 analyze 亦真实成功（`source_asset_id = 13`），且 `GET /sources` 返回 `[{id:13,...},{id:7,...}]`——最新在前排序与「重复 analyze 产生多条 source 记录」的合同语义均可见（id 7→13 之间的记录来自 T4 验收运行，同为真实数据）。

**锚定语真实证据（R4，纯函数真实调用）**

```
product='保温杯', description='蓝色不锈钢保温杯，500ml，带盖便携'
  有要素 prompt 开头: 主体锚定：材质不锈钢、颜色蓝、容量500ml、结构带盖；多张图须保持同一主体外观、颜色与材质。一张商品主图，主体居中，干…
  零命中 prompt 开头: 一张商品主图，主体居中，干净背景，适合平台首图：XX，温馨家居场景，如木桌、客厅一角，光线柔和，画面干净、主体清晰、真实…
```

- 有要素命中时锚定语注入最前面；零命中时与既有提示词逐字符一致（零破坏）。

**b) 生图主图（带 source_asset_id）—— 参考解析真实生效，出图被账号欠费阻塞**

```
观测: calls = [{"call_index": 1, "has_reference": true, "ref_head": "data:image/jpeg;base64,/9j"}]
```

- source_asset_id=7 被真实解析为 data URL 传入生图调用（参考图通道生效）。
- 生图模型返回 `403 - The request failed because your account has an overdue balance`（火山方舟账号欠费），未产出图片；`images.edit` 同时返回 404（Ark 无该端点，见局限说明）。

**c) auto_source 场景图 —— 解析生效，出图同被欠费阻塞**

```
观测: calls = [{"call_index": 1, "has_reference": true, "ref_head": "data:image/jpeg;base64,/9j"}]
```

- auto_source=true 且无手动参考时，最近一张 source（id=7）被自动解析为参考图传入。

**d) count=3 无任何参考 —— 降级路径真实验证**

```
consistency_degraded = True | note = '首图生成失败，后续图已降级为文生图，主体一致性不保证'
观测: calls = [call1 has_reference=false, call2 has_reference=false, call3 has_reference=false]
logger 记录数: 3（3 条 WARNING：生图 403 欠费）
```

- 首图为 error dict → `extract_reference_bytes` 收敛 None → 第 2/3 张降级纯文生图，响应标注与合同精确一致。
- 首图成功时第 2/3 张应带参考（has_reference=true）；欠费场景首图即失败，走的是降级分支。

**e) 两图下载对比 —— 未执行（无图可下载）**

生图账号欠费导致 b/c/d 五张图全部未产出，两图一致性对比缺少素材。

### 6.3 openapi

- 重新导出 `docs/api/openapi.json`（`python scripts/export_openapi.py`）。
- paths 总数 **68 → 70**，新增：
  - `/api/v1/images/sources`（GET）
  - `/api/v1/images/sources/{asset_id}/content`（GET）
- 说明：content 端点是 sources 列表 `url` 字段可用的必要补充（+2 路径，与设计决策一致）。

## 七、范围与已知局限（诚实说明）

1. **生图账号欠费（本次验收主要阻塞）**：火山方舟返回 403 overdue balance，真实生图未产出图片，两图一致性对比与生成图 URL 暂缺。降级链路（首图失败 → 文生图 + note）经真实欠费响应验证，与合同一致。
2. **参考图通道在火山 Ark 后端下的既有局限**：`image_gen` 参考图走 OpenAI SDK `images.edit` 端点，Ark 返回 404（无该端点），自动降级 `images.generate` 纯文生图——即参考图字节实际不会传给 Ark 生图接口（既有逻辑，M22 未改动）。参考图的实际收益依赖后端是否支持 edit 类端点；在 Ark 下多图一致性主要靠主体锚定短语保障。
3. **参考图提升一致性但不保证 100%**：锚定语与参考图均为概率性提升手段，主体外观仍可能出现偏差。
4. **Seedream seed 不可靠**：未实现 seed 逻辑（设计决策）。
5. 识图模型对脚本绘制的简笔画照片识别 product 为空（category 正常），真实照片识别效果更佳。

## 八、状态

- 代码、测试（824 全绿）、openapi、日志均已就绪；真实流程中 analyze/sources/锚定语/降级路径有真实证据，真实生图出图被火山方舟账号欠费阻塞（403），**未 commit**，停等人工确认（充值后可一键重跑补齐 b/c/d/e 步真实输出）。