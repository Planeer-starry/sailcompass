# 生图 Skills 接入分析：应用运行时是否用上了 Skills？

> 里程碑：M9（feat/m9-skills）
> 结论先行：**应用运行时不读取 `.codeartsdoer/skills/`**。Skills 是 AI **开发期**辅助；应用内实际出图仍由后端硬编码提示词驱动。
> 本文只做说明，**本次不改任何代码**。

---

## A. 现状结论（一句话）

**不读。** 应用运行时**不读取** `.codeartsdoer/skills/` 下的任何文件——Skills 是 AI 开发期辅助，不是应用运行时依赖。

### 依据（代码事实）

- `backend/app/agents/image_gen.py:65` 的 `_build_prompt()` 是**硬编码**提示词：用 `image_kind`（main / detail / detail_square / scene / other）映射固定前缀文本，再拼 `SCENE_WORDS`、`description` 与固定护栏句（"不要出现任何文字…"）。
- `backend/app/agents/image_gen.py:25` 的 `SCENE_WORDS` 是硬编码的场景词映射（outdoor / home / gift）。
- `backend/app/agents/image_gen.py:162` 的 `generate_scene_image()` 直接调用 `_build_prompt()` 组装 `body["prompt"]`，没有任何文件读取、Skills 扫描或提示词外挂逻辑。
- 全仓 `backend/app` 内**没有**读取 `.codeartsdoer/` 的代码路径；`With prompts` 相关的 `PROMPT_DIR`（`backend/app/agents/client.py:15`）只服务 LLM 文本 Agent，且是**按文件名显式加载** `agents/prompts/<name>.md`，不会遍历、也不会读取 `.codeartsdoer/skills/`。
- `Dockerfile` 只 `COPY backend ./backend` 与前端 `dist`，**不复制 `.codeartsdoer/`**，因此生产镜像里根本不存在 skills 目录。

**一句话：装了 Skills，应用内实际出图链路没有、也不会自动用上。** 你需要在 IDE 里让「智能生图」Agent 按 Skills 写出**更好的提示词**，再决定是否把它固化进代码（见 B）。

---

## B. 若要在应用运行时也用上 Skills，有两种方案

### 方案 1（轻量，推荐）：开发期打磨 + 人工固化

**做法**：开发期用 Skills（`commercial` / `fal-prompting`）把主图 / 详情图 / 场景图的提示词打磨好，人工把定稿的提示词文本**固化**进 `_build_prompt()`。

**代码改动**（只改提示词字符串，3~5 行）：

1. `backend/app/agents/image_gen.py:67-73` 的 `kind_text` 字典：把 main / detail / scene 的固定前缀替换为按 Skills 打磨后的规范句式。
2. `backend/app/agents/image_gen.py:80-81` 的护栏句：补上"纯色背景、商品占比 80%、比例真实、保留商品设计"等硬约束。
3. `backend/app/agents/image_gen.py:25-29` 的 `SCENE_WORDS`：按场景补布光 / 构图描述（可选）。

**优点**：无运行时依赖、无额外 IO、无部署负担，生产镜像不需要 `.codeartsdoer/`。
**缺点**：Skills 更新后要**人工同步**提示词，存在漂移风险。

### 方案 2（动态，较重）：运行时读取 SKILL.md 注入

**做法**：运行时读取 `.codeartsdoer/skills/<name>/SKILL.md`，提取规范片段注入 prompt。

**代码改动**（约 3~5 段）：

1. `backend/app/agents/image_gen.py` 新增 `load_skill_guidance()`：读取 `commercial/SKILL.md` 等文件，抽取"Prompt build order / Quality bar / 护栏"片段。
2. 启动时**缓存**解析结果（模块级变量或 `functools.lru_cache`），避免每次出图重复 IO。
3. `_build_prompt()`（`image_gen.py:65`）把缓存片段拼进 prompt。
4. **关键风险**：需要先确定"从哪个路径读"。`.codeartsdoer/skills/` 位于**项目根**，而生产镜像只 `COPY backend`（见 `Dockerfile:27`），**不在生产镜像里**。

**风险**：

- 要么在 `Dockerfile` 增加 `COPY .codeartsdoer/skills ./backend/skills`（部署包变大、与开发目录耦合）；
- 要么把规范**内置**成代码内常量 / 打包资源（等于回到方案 1 的运维成本，只是形式不同）；
- 路径解析在开发（项目根）与生产（容器 `/app`）不一致，容易在不同环境读到空文件而静默降级；
- 读取失败 / 文件缺失需要显式降级策略，否则可能把空串拼进 prompt 导致质量倒退。

---

## C. 本次不接入代码（明确结论）

- **本次不改代码**：不改 `image_gen.py` 的逻辑，不改 `_build_prompt()` 的任何字符串，不新增运行时文件读取。
- 交付物只有：项目级 Skills 安装、`docs/design/image-agent-setup.md`（绑定说明）、`backend/app/agents/prompts/image_agent.md`（提示词规范）、本文档（接入分析）。
- **若后续需要应用运行时也用上 Skills，按方案 1 实施**（推荐，改动最小、无运行时依赖）；方案 2 仅在确有"Skills 频繁更新且必须运行时生效"诉求时再评估。
- 本次**不新增任何付费调用**，不改变现有生图接口 `POST /api/v1/images/generate` 与 `IMAGE_*` 配置。[^1]

[^1]: 本任务硬性约束：不改后端逻辑、不新增付费 API 调用、不把参考图 / 商品图传到任何新外部服务。后端 332 个测试在所有改动完成后仍须全绿（本次仅新增 Markdown 与 Skills 文件，不触及测试覆盖的代码路径）。