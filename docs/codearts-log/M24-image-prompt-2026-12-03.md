# M24 · 生图提示词接入 Skill 方法论 — 验收与交付

- 日期：2026-12-03
- 分支：`feat/m24-image-prompt`（自 `feat/v6-baseline` be29992 新建，be29992 = 基线 + PR#26 即 M21 + UI 重构）
- 任务：T4 验收与交付 —— pytest 全绿、verify 脚本真实执行、改造前后对比、码道日志
- 约束：不 commit（停等人工确认）；生图账号欠费（IMAGE_API_KEY 返回 403 overdue balance），本里程碑只验证提示词文本，不调用任何真实模型、无网络请求

---

## 一、验收执行清单（真实执行记录）

| # | 验收项 | 命令（真实执行） | 结果 |
| --- | --- | --- | --- |
| 1 | 全量 pytest | `python -m pytest`（backend 目录） | **788 passed, 2 warnings, 0 failed**（194.45s） |
| 2 | M24 新增用例单独统计 | `python -m pytest tests/unit/test_m24_image_prompt.py`（backend 目录） | **21 passed** |
| 3 | 提示词验证脚本 | `python scripts/verify_image_prompt.py`（仓库根） | **11/11 命中，PASS，exit 0** |

### 统计口径说明

- 基线测试数 **767**：M22 实现未随 PR#26 合入、工作区改动已丢失（详见第六节），故本分支改造前全量为 767，非交接文档曾提的 824。
- 任务计划预估新增 20（767 + 20 = 787）；T3 实际交付 14 个测试函数，经参数化展开为 **21 个用例条目**，故全量真实统计为 **767 + 21 = 788 passed**。偏差 +1 来自参数化展开条目数，全部通过、无失败。
- 2 条 warnings 均为第三方库弃用提示（anyio 的 `PytestRemovedIn10Warning`、fitz 的 `FutureWarning`），与本次改动无关。

---

## 二、改造后提示词：`python scripts/verify_image_prompt.py` 真实输出

固定测试商品：`product="不锈钢保温杯 500ml 带盖"`，`description="双层真空隔热，户外便携"`，`scene="outdoor"`。脚本只读验证、零副作用、不调用任何模型。

```text
===== main 提示词 =====
主体锚定：不锈钢、500ml、带盖；多张图须保持同一主体外观、颜色与材质，一张商品主图，主体居中，干净背景，适合平台首图：不锈钢保温杯 500ml 带盖，双层真空隔热，户外便携，商品居中，占画面 85%，完整入画不裁切，纯白色无缝背景（RGB 255,255,255），softbox 主光加 strip light 侧光，主体上一条清晰 strip highlight，底部干净接触阴影，户外自然场景，如草地、山野，自然光线明亮，画面干净、主体清晰、真实质感，突出产品本身，无道具、无文字、无水印、无边框、无 logo、无虚构认证标识。

===== detail 提示词 =====
主体锚定：不锈钢、500ml、带盖；多张图须保持同一主体外观、颜色与材质，同主体可变换构图，一张商品详情介绍长图，纵向构图，可留出卖点分区空白，适合电商详情页：不锈钢保温杯 500ml 带盖，双层真空隔热，户外便携，商品偏左侧三分之一，对侧保留大面积干净留白，留白区无纹理、无高对比元素，留白区供后期叠加卖点文案，柔和侧光加浅景深，突出主体真实质感，户外自然场景，如草地、山野，自然光线明亮，画面干净、主体清晰、真实质感，突出产品本身，画面里不生成任何文字、标签、箭头、水印。

===== scene 提示词 =====
主体锚定：不锈钢、500ml、带盖；多张图须保持同一主体外观、颜色与材质，一张电商产品场景图：不锈钢保温杯 500ml 带盖，双层真空隔热，户外便携，商品在真实场景中，与其他参照物保持合理物理尺度，商品仍是视觉主体且清晰，真实使用场景，环境可信、不喧宾夺主，自然光，窗边柔和侧光，户外自然场景，如草地、山野，自然光线明亮，画面干净、主体清晰、真实质感，突出产品本身，不把商品放大成巨物、不缩小成玩具、不变形、不生成文字与 logo。

===== detail 提示词（带参考图，展示 Change / Preserve）=====
主体锚定：不锈钢、500ml、带盖；多张图须保持同一主体外观、颜色与材质，同主体可变换构图，一张商品详情介绍长图，纵向构图，可留出卖点分区空白，适合电商详情页：不锈钢保温杯 500ml 带盖，双层真空隔热，户外便携，商品偏左侧三分之一，对侧保留大面积干净留白，留白区无纹理、无高对比元素，留白区供后期叠加卖点文案，柔和侧光加浅景深，突出主体真实质感，户外自然场景，如草地、山野，自然光线明亮，画面干净、主体清晰、真实质感，突出产品本身，画面里不生成任何文字、标签、箭头、水印，参考图约束：Change 只改背景、场景、光线与构图裁切；Preserve 保留商品外形、颜色、材质、纹理、logo 位置与朝向；不改变商品设计、不新增配件、不新增文字、不变形。

===== 关键词命中清单 =====
[HIT] main 含 85%
[HIT] main 含 softbox
[HIT] main 含 纯白色无缝背景
[HIT] main 以 主体锚定 开头
[HIT] detail 含 留白
[HIT] detail 含 三分之一
[HIT] scene 含 物理尺度
[HIT] scene 含 真实使用场景
[HIT] detail 带参考图 含 Change
[HIT] detail 带参考图 含 Preserve
[HIT] detail 无参考图 不含 参考图约束

全部命中（11/11）
PASS
```

---

## 三、改造前提示词：be29992 原始 `_build_prompt` 真实执行输出

取法：`git show be29992:backend/app/agents/image_gen.py` 取基线旧实现，用 ast 从真实源码提取模块级 `SCENE_WORDS` 与旧 `_build_prompt` 后真实调用（临时探针脚本执行，用后即删，未手写编造）。同一测试商品、同一 scene，旧函数无 reference_image 参数。

```text
### 改造前 main 提示词
一张商品主图，主体居中，干净背景，适合平台首图：不锈钢保温杯 500ml 带盖，户外自然场景，如草地、山野，自然光线明亮，双层真空隔热，户外便携，画面干净、主体清晰、真实质感，突出产品本身，不要出现任何文字，不要出现品牌 logo，不要出现人脸。

### 改造前 detail 提示词
一张商品详情介绍长图，纵向构图，可留出卖点分区空白，适合电商详情页：不锈钢保温杯 500ml 带盖，户外自然场景，如草地、山野，自然光线明亮，双层真空隔热，户外便携，画面干净、主体清晰、真实质感，突出产品本身，不要出现任何文字，不要出现品牌 logo，不要出现人脸。

### 改造前 scene 提示词
一张电商产品场景图：不锈钢保温杯 500ml 带盖，户外自然场景，如草地、山野，自然光线明亮，双层真空隔热，户外便携，画面干净、主体清晰、真实质感，突出产品本身，不要出现任何文字，不要出现品牌 logo，不要出现人脸。
```

---

## 四、改造前后对比

改造前：仅 4 段（商品句 → 场景词 → 描述 → 质量句 + 一句泛化禁令），五 kind 只在 role 一句话上不同，无任何构图/背景/灯光规范；改造后：六段结构（锚定 → 商品句+描述 → composition/background/lighting → 场景词 → 质量句+forbidden → 参考约束），全部由 `IMAGE_TEMPLATES` 单一数据源按 kind 注入。

| 对比维度 | 改造前（be29992） | 改造后（M24） |
| --- | --- | --- |
| 主体锚定 | 无（多图主体外观无保障） | 最前段注入：材质/颜色/容量/结构确定性提取，本例命中"不锈钢、500ml、带盖"；detail/detail_square 尾句追加"同主体可变换构图" |
| main 构图/背景 | 无占比、无背景要求 | "占画面 85%，完整入画不裁切" + "纯白色无缝背景（RGB 255,255,255）" |
| main 灯光 | 无 | "softbox 主光加 strip light 侧光，主体上一条清晰 strip highlight，底部干净接触阴影" |
| detail 构图 | 仅 role 里一句"可留出卖点分区空白" | "商品偏左侧三分之一，对侧保留大面积干净留白，留白区无纹理、无高对比元素" + 留白区供后期叠加卖点文案 |
| scene 尺度约束 | 无 | "与其他参照物保持合理物理尺度，商品仍是视觉主体且清晰" + "真实使用场景，环境可信、不喧宾夺主" |
| 禁止项 | 一句泛化："不要出现任何文字，不要出现品牌 logo，不要出现人脸"（五 kind 完全相同） | 按 kind 细化：main 七项禁令（含无道具/无边框/无虚构认证标识）、detail "不生成任何文字、标签、箭头、水印"、scene "不放大成巨物、不缩小成玩具、不变形" |
| 参考图约束 | 提示词中不存在（仅 API 层用参考图） | 有参考图时末段注入 Change/Preserve 约束；无参考图时零注入（[HIT] 已验证） |
| size 来源 | 代码内联 `"768x1344" if image_kind == "detail" else "1024x1024"` | 模板 `size` 字段单一真源，取值逐项一致（detail=768x1344，其余=1024x1024），行为不变 |
| 不变项 | — | 商品句格式、`SCENE_WORDS` 三条原文、通用质量句、demo 分支（不经 `_build_prompt`）零变化 |

---

## 五、skill 关键词命中清单

| # | 关键词 | kind | 依据（规范来源） | 判定 | 结果 |
| --- | --- | --- | --- | --- | --- |
| 1 | 85% | main | 用户 M24 方案定稿（image_agent.md 80% 旧口径升级） | 提示词含"占画面 85%" | ✅ [HIT] |
| 2 | softbox | main | commercial SKILL.md Lighting: softbox / strip light / rim light / backlight | 提示词含"softbox 主光" | ✅ [HIT] |
| 3 | 纯白色无缝背景 | main | prompt-patterns.md PDP 模板 seamless background | 提示词含"纯白色无缝背景（RGB 255,255,255）" | ✅ [HIT] |
| 4 | 主体锚定 | main | M22 subject_lock 原规格重建 | main 提示词以"主体锚定"开头 | ✅ [HIT] |
| 5 | 留白 | detail | commercial Composition: negative space（fal-prompting：风格标签具体化） | 提示词含"干净留白" | ✅ [HIT] |
| 6 | 三分之一 | detail | image_agent.md 详情 1/3 构图 | 提示词含"偏左侧三分之一" | ✅ [HIT] |
| 7 | 物理尺度 | scene | image_agent.md 场景图真实物理尺度（不巨物不玩具） | 提示词含"合理物理尺度" | ✅ [HIT] |
| 8 | 真实使用场景 | scene | image_agent.md 场景图规范 | 提示词含"真实使用场景" | ✅ [HIT] |
| 9 | Change | detail（带参考图） | image_agent.md 参考图 Change/Preserve 模板 | 参考约束段含"Change 只改背景…" | ✅ [HIT] |
| 10 | Preserve | detail（带参考图） | 同上 | 参考约束段含"Preserve 保留商品外形…" | ✅ [HIT] |
| 11 | 无参考不注入 | detail（无参考图） | R2：无参考图不注入任何参考约束片段 | 提示词不含"参考图约束" | ✅ [HIT] |

脚本判定 11/11 全命中，PASS，exit 0。

---

## 六、M22 产物丢失与 subject_lock 重建说明

- **事实**：PR#26 标题为 M22，但 diff 全部为 M21 + UI 重构内容；M22 全部实现（`subject_lock.py`、三层参考、57 用例）未合入，工作区改动已丢失。
- **本里程碑动作**：按 M22 T3 原规格重建 `backend/app/agents/subject_lock.py` 的 `build_subject_anchor(product, description, kind) -> str`——确定性词表（材质：不锈钢/玻璃/陶瓷/塑料/硅胶/棉/涤纶/皮质/铝合金/竹木；颜色：黑/白/红/蓝/绿/粉/灰/金/银/透明；容量：正则 `\d+(\.\d+)?\s*(ml|mL|ML|L|oz|克|g|kg)` 且 kg 交替项置于 g 之前；结构：带盖/翻盖/弹盖/吸管/提绳/折叠/便携/保温/保冷），每类取第一个命中、零命中返回空串、kg 优先正则、纯函数无 IO 无打印、整体 try/except 兜底永不抛错。
- 本例"不锈钢保温杯 500ml 带盖"命中材质（不锈钢）、容量（500ml）、结构（带盖）三类，颜色零命中不出现，锚定段生效并以提示词最前段注入。
- 基线测试数因此为 767（M22 的 57 用例未在），日志如实记录。

## 七、85% 口径演进说明

- M9（`backend/app/agents/prompts/image_agent.md`）：主图主体占画面 **80%+**。
- M24：按用户方案草案定稿升级为 **85%**（"商品居中，占画面 85%，完整入画不裁切"）。`image_agent.md` 文档保持原文不改（文档是规范来源之一），运行时以 `IMAGE_TEMPLATES` 为唯一数据源，日志如实记录口径演进。

## 八、生图欠费现状与局限（如实说明）

- 生图账号欠费：`IMAGE_API_KEY` 实际调用返回 **403 overdue balance**。本里程碑验收范围因此限定为**提示词文本**：verify 脚本无网络请求、不调用任何模型；测试亦为纯文本断言（size 接线经 mock `_call_images_api` 验证）。
- **未核实清单**（充值后可补）：① 真实出图效果；② 85% 占比的视觉度量是否达标；③ strip highlight 与接触阴影的实际呈现；④ detail 留白区是否真的可供叠加卖点文案。
- 充值后可用同一测试商品跑 main/detail/scene 三 kind 真实出图，与本文第二节提示词逐份对比。

## 九、交付物清单与停等确认

| 交付物 | 归属任务 | 说明 |
| --- | --- | --- |
| `backend/app/agents/prompts/image_templates.py` | T1 | `IMAGE_TEMPLATES` 五 kind × 六键中文文案（C-TEMPLATES@1） |
| `backend/app/agents/subject_lock.py` | T1 | `build_subject_anchor` 确定性主体锚定（C-SUBJECT-LOCK@2，M22 原规格重建） |
| `backend/app/agents/image_gen.py` | T2 | `_build_prompt` 六段重写 + size 接线 + reference_image 传参（C-PROMPT-BUILD@1） |
| `scripts/verify_image_prompt.py` | T2 | 三 kind 提示词打印 + 关键词命中清单 + 失败 exit 1（C-VERIFY-SCRIPT@1） |
| `backend/tests/unit/test_m24_image_prompt.py` | T3 | 14 个测试函数参数化展开为 21 个用例条目 |
| `docs/codearts-log/M24-image-prompt-2026-12-03.md` | T4 | 本文件 |

**验收口径核对**：① pytest 全绿 788 passed（基线 767 + 新增 21）✅；② verify 脚本输出三份提示词与命中清单（11/11）✅；③ 本日志含改造前后对比 + 命中清单 + M22 产物丢失与口径说明 ✅。

**状态：验收真实执行完毕，全部通过；按停等纪律不 commit，等待人工确认后进入提交流程。**