# M24 生图提示词接入 Skill 方法论 — task.md

基线：feat/m24-image-prompt（自 feat/v6-baseline be29992）。design.md 四合同已冻结（全部 READY）。基线测试数 767（M22 产物未随 PR#26 合入，已丢失——日志如实记录）。

## T1: 模板数据与主体锚定重建（两个新文件）

- **Objective**: 提供 IMAGE_TEMPLATES 五 kind 提示词模板常量与 build_subject_anchor 确定性主体锚定。
- **Requirements**: R1, R3
- **Write set**: backend/app/agents/prompts/image_templates.py, backend/app/agents/subject_lock.py
- **Provides**: C-TEMPLATES@1, C-SUBJECT-LOCK@2 (design.md §2.2)
- **Consumes**: —
- **Blocked by**: none
- **Deliverable**: image_templates.py 的 `IMAGE_TEMPLATES` dict（五 kind × 六键，文案逐字照 C-TEMPLATES@1）；subject_lock.py 的 `build_subject_anchor(product, description, kind) -> str`（材质/颜色/容量/结构确定性词表、每类第一命中、零命中空串、kg 优先正则、纯函数永不抛错，逐字照 C-SUBJECT-LOCK@2）。两个文件均为纯数据/纯函数，无 IO。

## T2: _build_prompt 重写 + size 接线 + 验证脚本

- **Objective**: _build_prompt 按六段规范拼接（含锚定注入与参考约束），generate_scene_image 的 size 改从模板取，产出关键词验证脚本。
- **Requirements**: R2, R3（注入）, R4（脚本）
- **Write set**: backend/app/agents/image_gen.py, scripts/verify_image_prompt.py
- **Provides**: C-PROMPT-BUILD@1, C-VERIFY-SCRIPT@1 (design.md §2.2)
- **Consumes**: C-TEMPLATES@1, C-SUBJECT-LOCK@2 (design.md §2.2)
- **Blocked by**: none（合同已冻结，被消费常量/函数按合同实现即可，无需等待 T1）
- **Deliverable**: image_gen.py 的 `_build_prompt(product, scene, description="", image_kind="scene", reference_image="")`（六段顺序、末位可选参数、未知 kind 回退 scene、零锚定不注入、无参考不注入参考约束，逐字照 C-PROMPT-BUILD@1）；`generate_scene_image` 的 size 改为 `IMAGE_TEMPLATES.get(image_kind, IMAGE_TEMPLATES["scene"])["size"]` 并把 reference_image 传入 _build_prompt（函数签名与其余行为不动）；scripts/verify_image_prompt.py（三 kind 提示词打印 + 关键词命中清单 + 失败 exit 1，逐字照 C-VERIFY-SCRIPT@1，无网络请求）。

## T3: M24 测试用例集（≥10）

- **Objective**: 用例证明五 kind 模板关键词生效、锚定注入、参考约束注入/不注入、六段顺序、size 接线、demo 不变。
- **Requirements**: R1, R2, R3（验收口径 1）
- **Write set**: backend/tests/unit/test_m24_image_prompt.py
- **Provides**: —
- **Consumes**: C-TEMPLATES@1, C-SUBJECT-LOCK@2, C-PROMPT-BUILD@1 (design.md §2.2)
- **Blocked by**: T1, T2（证据：用例 import 真实 IMAGE_TEMPLATES/build_subject_anchor/_build_prompt 并断言其行为，实现不存在则收集失败，属真实执行依赖）
- **Deliverable**: 新文件 backend/tests/unit/test_m24_image_prompt.py，≥10 用例覆盖：五 kind 各自模板关键词（main 85%/softbox/纯白色无缝背景、detail 留白/三分之一、detail_square 留白/方形、scene 物理尺度/真实使用场景、other）；anchor 注入最前（保温杯类输入）与零命中不注入；参考约束注入（含 Change/Preserve）与无参考不注入；六段顺序索引断言；IMAGE_TEMPLATES 键集/值键集契约断言；未知 kind 回退 scene；size 接线（mock _call_images_api 断言 detail=768x1344、main=1024x1024，或按合同直接断言模板 size 值与 generate 行为）；images_v1 demo 分支响应形状不变（{images, demo}）。参考 tests/unit/test_subject_lock.py 不存在（M22 已丢），可直接新建。

## T4: 验收与交付 — pytest 全绿、verify 脚本真实执行、码道日志

- **Objective**: 真实执行验收（pytest 全绿 + verify 脚本 + 关键词命中）并产出 M24 码道日志。
- **Requirements**: R4（验收口径 1-3）
- **Write set**: docs/codearts-log/M24-image-prompt-2026-12-03.md
- **Provides**: —
- **Consumes**: C-TEMPLATES@1, C-SUBJECT-LOCK@2, C-PROMPT-BUILD@1, C-VERIFY-SCRIPT@1 (design.md §2.2)
- **Blocked by**: T3（证据：验收口径 1 要求全量 pytest 含 T3 用例全绿；T3 完成蕴含 T1/T2 完成）
- **Deliverable**: docs/codearts-log/M24-image-prompt-2026-12-03.md 记录：全量 pytest 统计（基线 767 + 新增数）、`python scripts/verify_image_prompt.py` 的三份提示词全文与命中清单、改造前后提示词对比（改造前取自 be29992 原始 _build_prompt 真实输出，改造后为脚本输出）、skill 关键词命中清单（85%/softbox/纯白色无缝背景/留白/三分之一/物理尺度/真实使用场景/主体锚定/Change/Preserve）、M22 产物丢失与 subject_lock 重建说明、85% 口径演进说明（M9 为 80%）、生图欠费现状（只验证提示词文本，充值后可补真实出图对比）。验收真实执行、不编造输出；不 commit，停等确认。