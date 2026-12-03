# M24 生图提示词接入 Skill 方法论 — design.md

基线：feat/m24-image-prompt（自 feat/v6-baseline be29992，含 PR#26 即 M21+UI 重构）。**重要事实**：PR#26 标题为 M22 但 diff 全部为 M21+UI 内容，M22 全部实现（subject_lock.py、三层参考、57 用例）未合入、工作区改动已丢失。故本里程碑：(a) 按原规格重建 subject_lock；(b) 基线测试数为 767（非 824），日志如实记录；(c) 生图账号欠费未解决，验收只验证提示词文本。

规范来源（提示词模板的唯一依据）：
- `.codeartsdoer/skills/commercial/SKILL.md`：Prompt build order 八段（Product invariant → Commercial role → Setting → Lighting → Camera → Composition → Brand tone → Guardrails）；Lighting: softbox / strip light / rim light / backlight；Composition: centered / negative space。
- `.codeartsdoer/skills/commercial/references/prompt-patterns.md`：PDP 模板（seamless background、even softbox lighting、realistic shadow、no props）、safe-zone（left/right/lower third + large clean negative space + no text generated）、材质光效（Metal: strip highlights；Plastic: softbox）。
- `.codeartsdoer/skills/fal-prompting/SKILL.md`：视觉事实胜过虚饰形容词、风格标签要有视觉目标（negative space 具体化）。
- `backend/app/agents/prompts/image_agent.md`（M9）：五条硬性——主图纯白 seamless + 居中完整入画（80%+，M24 按用户方案升级为 85%）+ 无道具/文字/水印/边框；详情 1/3 构图 + 对侧干净留白 + 图内不生成文字；场景图真实物理尺度（不巨物不玩具）；参考图 Change/Preserve/Constraints 模板；绝不生成（虚构规格数字、认证标识、包装文字、不存在的配件、品牌 logo、检测章）。
- 85% 占比、纯白 RGB(255,255,255)、768x1344 长图等数值按用户 M24 方案草案定稿。

# 1. Requirements

## 1.1 Requirement Areas

### R1: 按 kind 分组的运行时提示词模板
系统须把 skill 方法论提炼为 `IMAGE_TEMPLATES` 常量（五 kind：main/detail/detail_square/scene/other），每 kind 含 composition/background/lighting/forbidden/size/role 六键中文文案，作为提示词的唯一规范数据源。

### R2: _build_prompt 按规范重写
`_build_prompt` 须按六段顺序拼接：①主体锚定（有锚定时）→ ②商品句（kind role + 商品名）与描述 → ③模板 composition/background/lighting → ④场景词（SCENE_WORDS 保留）→ ⑤通用质量句 + forbidden → ⑥参考图约束（仅当有参考图）。不改变对外接口（`generate_scene_image` 签名不变）。
- When 无参考图，the system shall 不注入任何参考约束片段。
- While 演示模式，the system shall 保持 demo 分支与 demo_image 行为完全不变（不经过 _build_prompt）。

### R3: subject_lock 重建（确定性主体锚定）
`build_subject_anchor(product, description, kind) -> str` 须按 M22 原规格重建：确定性词表提取材质/颜色/容量/结构、每类取第一个命中、零命中返回空串、纯函数无 IO 无打印、永不抛错；注入位置为提示词最前。

### R4: 验证脚本与日志
`scripts/verify_image_prompt.py` 须对同一商品生成 main/detail/scene 三种提示词并打印全文，输出 skill 关键词命中清单（85% / softbox / 纯白色无缝背景 / 留白 / 1/3 / 物理尺度 / 真实使用场景 / 锚定 / 参考约束），缺失关键命中时以非零退出码失败。日志 `docs/codearts-log/M24-image-prompt-2026-12-03.md` 须含改造前后提示词对比与关键词命中清单。

### 验收口径（真实执行）
1. pytest 全绿（基线 767 + 新增 ≥10）。
2. `python scripts/verify_image_prompt.py` 输出三份提示词与命中清单。
3. 日志记录改造前后对比 + 命中清单 + M22 产物丢失与口径说明。

# 2. Technical Design

## 2.1 Architecture and Implementation Boundaries

- 两个新文件 + 一个重写 + 一个脚本 + 测试：
  - `backend/app/agents/prompts/image_templates.py`：IMAGE_TEMPLATES 数据常量（无逻辑）。
  - `backend/app/agents/subject_lock.py`：build_subject_anchor（M22 原规格重建）。
  - `backend/app/agents/image_gen.py`：_build_prompt 重写（六段拼接、加可选参数 reference_image=""）+ generate_scene_image（size 从模板取、把 reference_image 传给 _build_prompt；其余行为不动——M22 的 source 概念不在本基线，不涉及）。
  - `scripts/verify_image_prompt.py`：仓库根 scripts/（与 export_openapi.py 并列），脚本内自行把 backend 目录加入 sys.path。
  - `backend/tests/unit/test_m24_image_prompt.py`：模板关键词 + 注入顺序 + 参考约束 + demo 不涉及。
- out of scope：M22 三层参考/拍照原图恢复（不在本里程碑）；OBS/接口变更；image_agent.md 文档更新（文档已是规范来源，运行时接入本里程碑落地）。

## 2.2 Interface Contracts

### C-TEMPLATES@1: IMAGE_TEMPLATES 数据契约（READY）
- Provider: backend/app/agents/prompts/image_templates.py；Consumers: image_gen.py（T2）、verify 脚本（T2）、测试（T3）
- Public surface（精确）:
  - `IMAGE_TEMPLATES: dict[str, dict[str, str]]`，键恰为 `("main", "detail", "detail_square", "scene", "other")`，每值键恰为 `("role", "composition", "background", "lighting", "forbidden", "size")`。
  - 逐字文案（照抄，不得改写）：
    - main: role="商品主图，主体居中，干净背景，适合平台首图"；composition="商品居中，占画面 85%，完整入画不裁切"；background="纯白色无缝背景（RGB 255,255,255）"；lighting="softbox 主光加 strip light 侧光，主体上一条清晰 strip highlight，底部干净接触阴影"；forbidden="无道具、无文字、无水印、无边框、无 logo、无虚构认证标识"；size="1024x1024"
    - detail: role="商品详情介绍长图，纵向构图，可留出卖点分区空白，适合电商详情页"；composition="商品偏左侧三分之一，对侧保留大面积干净留白，留白区无纹理、无高对比元素"；background="留白区供后期叠加卖点文案"；lighting="柔和侧光加浅景深，突出主体真实质感"；forbidden="画面里不生成任何文字、标签、箭头、水印"；size="768x1344"
    - detail_square: role="商品详情介绍图，方形构图，可留出卖点分区空白，适合电商详情页"；composition="商品偏左下放置，其余面积保留干净留白，留白区无纹理、无高对比元素"；background="方形画幅，留白区供后期叠加卖点文案"；lighting="柔和侧光加浅景深，突出主体真实质感"；forbidden="画面里不生成任何文字、标签、箭头、水印"；size="1024x1024"
    - scene: role="电商产品场景图"；composition="商品在真实场景中，与其他参照物保持合理物理尺度，商品仍是视觉主体且清晰"；background="真实使用场景，环境可信、不喧宾夺主"；lighting="自然光，窗边柔和侧光"；forbidden="不把商品放大成巨物、不缩小成玩具、不变形、不生成文字与 logo"；size="1024x1024"
    - other: role="电商商品图，按描述生成"；composition="商品为画面唯一主体，构图简洁"；background="背景按描述决定，保持干净不喧宾夺主"；lighting="柔和均匀光线，突出主体"；forbidden="无文字、无水印、无边框、无 logo"；size="1024x1024"
  - 未知 kind 回退：消费方用 `IMAGE_TEMPLATES.get(image_kind, IMAGE_TEMPLATES["scene"])`。
- Failure semantics: 纯数据模块，无逻辑无 IO。READY。

### C-SUBJECT-LOCK@2: build_subject_anchor 重建（READY）
- Provider: backend/app/agents/subject_lock.py；Consumers: image_gen.py（T2）、测试（T3）
- Public surface（精确）: `build_subject_anchor(product: str, description: str, kind: str) -> str`
- 行为（与 M22 T3 原规格一致）:
  - 从 `product + " " + description` 确定性提取：材质（不锈钢/玻璃/陶瓷/塑料/硅胶/棉/涤纶/皮质/铝合金/竹木）、颜色（黑/白/红/蓝/绿/粉/灰/金/银/透明）、容量（正则 `\d+(\.\d+)?\s*(ml|mL|ML|L|oz|克|g|kg)`，kg 交替项置于 g 之前，数字与单位间空白去除）、结构（带盖/翻盖/弹盖/吸管/提绳/折叠/便携/保温/保冷）；每类取第一个命中。
  - 命中 ≥1：返回 `主体锚定：{按材质、颜色、容量、结构固定顺序拼接命中项，无命中项不出现}；多张图须保持同一主体外观、颜色与材质`（kind 为 detail/detail_square 时尾句追加"，同主体可变换构图"）。
  - 零命中或输入 strip 后空串：返回 ""。
  - 纯函数、无 IO、无打印；整体 try/except 兜底永不抛错。
- Failure semantics: 永不抛错。READY。

### C-PROMPT-BUILD@1: _build_prompt 重写与 generate_scene_image 接线（READY）
- Provider: backend/app/agents/image_gen.py；Consumers: 测试（T3）、verify 脚本（T2 经 _build_prompt）
- Public surface（精确）:
  - `_build_prompt(product: str, scene: str, description: str = "", image_kind: str = "scene", reference_image: str = "") -> str`——新增末位可选参数；调用方不传时行为确定。
  - 拼接顺序（逗号连接，句号结尾，与现状风格一致）:
    1. `anchor = build_subject_anchor(product, description, image_kind)`；非空时作为第一段。
    2. `f"一张{template['role']}：{product}"`；description 非空时紧跟其后作为独立段。
    3. 模板 `composition`、`background`、`lighting` 三段（此顺序）。
    4. `SCENE_WORDS.get(scene, "")` 非空时一段（SCENE_WORDS 原文保留）。
    5. 通用质量句"画面干净、主体清晰、真实质感，突出产品本身"一段，随后模板 `forbidden` 一段。
    6. `reference_image` 非空时末段：`参考图约束：Change 只改背景、场景、光线与构图裁切；Preserve 保留商品外形、颜色、材质、纹理、logo 位置与朝向；不改变商品设计、不新增配件、不新增文字、不变形`；为空时不输出任何参考约束片段。
  - 未知 image_kind 回退 `IMAGE_TEMPLATES["scene"]`；kind_text 旧内联 dict 删除（role 由模板承担）。
  - `generate_scene_image`：`size = IMAGE_TEMPLATES.get(image_kind, IMAGE_TEMPLATES["scene"])["size"]`（取值与现逻辑完全一致：detail=768x1344，其余=1024x1024）；`_build_prompt(..., reference_image=reference_image)` 传入；函数签名与 M22 之外的其余行为（客户端、_call_images_api、降级、落盘）逐字不动。
- Failure semantics: _build_prompt 对空串/None 外部输入不抛错（None 视为 ""）。READY。

### C-VERIFY-SCRIPT@1: scripts/verify_image_prompt.py（READY）
- Provider: scripts/verify_image_prompt.py（仓库根）；Consumers: 验收（T4）、用户
- Public surface（精确）:
  - 固定测试商品：`product="不锈钢保温杯 500ml 带盖"`，`description="双层真空隔热，户外便携"`，`scene="outdoor"`。
  - 生成并打印 main/detail/scene 三份提示词全文；对每 kind 断言关键词命中并打印命中清单：
    - main: "85%"、"softbox"、"纯白色无缝背景"
    - detail: "留白"、"三分之一"
    - scene: "物理尺度"、"真实使用场景"
    - main 提示词以"主体锚定"开头（该商品命中材质/容量/结构）
    - detail 带参考图调用（reference_image="data:image/png;base64,iVBORw0KGgo="）时含 "Change" 与 "Preserve"；不带参考图时不含 "参考图约束"。
  - 任一断言失败：打印 MISS 清单并以 `sys.exit(1)` 退出；全部命中打印 PASS 并 exit 0。
  - 脚本开头将仓库 backend 目录加入 sys.path；不调用任何模型、无网络请求。
- Failure semantics: 只读验证，零副作用。READY。

## 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| image_gen._build_prompt (T2) | image_templates (T1) | `IMAGE_TEMPLATES[kind]` 常量读取 | 同进程内存读 | 无 | 纯读幂等 |
| image_gen._build_prompt (T2) | subject_lock (T1) | `build_subject_anchor(product, description, kind)` | 同进程纯函数 | 无 | 确定性纯函数 |
| image_gen.generate_scene_image (T2) | image_templates (T1) | size 常量读取 | 同进程内存读 | 无 | 纯读幂等 |
| verify 脚本 (T2) | image_gen._build_prompt (T2) | 直接函数调用 | 无事务 | 无 | 纯读幂等 |

### 已定决策（无遗留 open decisions）
- 主图占比口径：**85%**（用户 M24 方案指定；image_agent.md 的 80% 为 M9 旧口径，日志说明演进）。
- size 单一真源：**唯一方案** = 模板 size 字段，generate_scene_image 从模板取（取值与现逻辑逐项一致，行为不变）。
- 参考约束注入：**唯一方案** = _build_prompt 内按 reference_image 参数有无决定（六段之第 6 段），不新增模块。
- subject_lock：**唯一方案** = 按 M22 T3 原规格重建于 backend/app/agents/subject_lock.py（词表、正则、尾句、兜底全部照搬）。
- 演示模式：**唯一方案** = demo 分支（images.py / images_v1.py 的 demo_image 路径）不经 _build_prompt，行为零变化。