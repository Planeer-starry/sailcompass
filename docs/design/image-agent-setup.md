# 智能生图 Agent · 项目级 Skills 安装与绑定说明

> 里程碑：M9（feat/m9-skills）
> 目标：把「智能生图」Agent 从"随手生成"升级为"按电商摄影规范出图"，主图 / 详情图 / 场景图各有章法。
> 本文分两部分：**A. 已在项目内完成的安装与说明**；**B. 需人工在 IDE GUI 完成的绑定**。

---

## 一、已安装的技能清单（项目级）

全部通过 `npx skills add https://github.com/fal-ai-community/skills --skill <name> -a codearts-agent -y --copy` 安装，安装范围 = **Project（项目级）**，落盘到项目根目录 `.codeartsdoer/skills/`。

| 技能名 | 路径 | 用途 |
| --- | --- | --- |
| `commercial` | `.codeartsdoer/skills/commercial/SKILL.md` | 商品主图 / 详情图 / 场景图：商品摄影、布光、构图、留白；核心参考 `references/prompt-patterns.md`、`references/examples.md`、`references/workflows.md` |
| `fal-prompting` | `.codeartsdoer/skills/fal-prompting/SKILL.md` | 写 / 优化生图提示词：主体、背景、光线、镜头、参考图约束；核心参考 `references/gpt-image-2.md`（五段式模板、`Change/Preserve/Constraints` 编辑模板） |
| `fal-models-catalog` | `.codeartsdoer/skills/fal-models-catalog/SKILL.md` | 文生图 / 参考图编辑 / 背景替换的模型能力参考；核心参考 `references/text-to-image.md`、`references/image-to-image.md` |
| `model-routing`（补充） | `.codeartsdoer/skills/model-routing/SKILL.md` | `commercial/SKILL.md` 第 16 行原文："Load `model-routing` alongside this skill for default endpoint choices."，故一并安装。按生产角色给出模型默认路由 |

> 说明：`model-routing` 是 `commercial` 显式依赖的配套技能，安装商业摄影技能时一并装入，保证 Agent 在需要选模型时有可检索的路由依据。

各技能的资源文件已随技能一并落盘：

```
.codeartsdoer/skills/
├── commercial/
│   ├── SKILL.md
│   └── references/{examples.md, prompt-patterns.md, workflows.md}
├── fal-models-catalog/
│   ├── SKILL.md
│   └── references/{audio-to-text.md, image-to-3d.md, image-to-image.md, image-to-text.md,
│                    image-to-video.md, text-to-3d.md, text-to-audio.md, text-to-image.md,
│                    text-to-video.md, video-to-video.md}
├── fal-prompting/
│   ├── SKILL.md
│   └── references/{gpt-image-2.md, happy-horse.md, kling.md}
└── model-routing/
    └── SKILL.md
```

`.gitignore` 未排除 `.codeartsdoer/`（`git check-ignore` 返回 exit 1，即未被忽略），技能文件可随仓库进 git 共享给团队。

---

## 二、绑定到「智能生图」Agent（**需人工在 GUI 完成**）

> ⚠️ 以下步骤涉及 IDE 的「智能体设置」，命令行无法完成，**必须由人工在 GUI 中操作**。本文档只描述步骤，不代表已绑定。

### A. 已由项目侧完成的部分

1. 技能文件已安装到项目级目录 `.codeartsdoer/skills/`（见上表）。
2. 生图 Agent 的提示词规范已写入 `backend/app/agents/prompts/image_agent.md`（主图 / 详情图 / 场景图 / 参考图 / 禁止项 五条硬性要求）。
3. 接入现状与可选方案已写入 `docs/design/image-skills-integration.md`。

### B. 需人工在 GUI 执行的三步（截图级描述）

**步骤 1 — 打开智能体设置**

- 在左侧导航栏底部点击「智能体」图标，或点击右上角「设置 / 齿轮」进入「智能体设置」页面。
- 在页面顶部标签中找到「Skills / 技能」分区（不同版本可能位于「智能体 → 技能」子页）。

**步骤 2 — 找到「智能生图」Agent 并添加项目级 Skills**

- 在 Agent 列表中定位名称为 **「智能生图」**（或你自定义的生图 Agent）的条目，点击进入其详情 / 编辑页。
- 找到「Skills」区块，点击「添加 Skill / 选择项目级技能」按钮。
- 在弹出的项目技能列表中，勾选以下三项（如列表同时出现 `model-routing`，建议一并勾选）：
  - ☑ `commercial`
  - ☑ `fal-prompting`
  - ☑ `fal-models-catalog`
  - ☑ `model-routing`（commercial 的配套依赖，建议勾选）

**步骤 3 — 保存**

- 点击右下角「保存 / Save」。
- 返回 Agent 列表，确认「智能生图」条目下方显示已挂载上述技能（通常显示为技能标签或数量）。

### C. 绑定后的验证方法

在「智能生图」Agent 的对话框中提问：

> 主图应该怎么布光？

预期 Agent 的回答会引用 `commercial` 的布光规范，例如出现 `softbox`、`strip light`、`rim light`、`backlight` 等术语，或直接套用 `references/prompt-patterns.md` 里 "Product hero image" 的模板结构（主体 → 材质 → 台面 → 背景 → 布光 → 镜头 → 构图 → 护栏）。

若回答只是泛泛的"光线要好、背景要干净"而没有上述具体术语，说明技能未成功挂载，请回到步骤 2 检查勾选与保存状态。

补充验证：让 Agent 复述「详情图怎么给文案留白」，若回答出现 `negative space`、`text-free area`、"subject placed in left/right/lower third" 等 `commercial` 原文表述，即视为 `commercial` 已生效。

---

## 三、边界声明

- 本次仅安装技能、编写文档与生图提示词规范，**未修改任何后端代码逻辑**。
- 应用运行时的生图链路（`backend/app/agents/image_gen.py`）**不会**读取 `.codeartsdoer/skills/`，技能是 AI 开发期辅助；如需运行时接入，见 `docs/design/image-skills-integration.md`。
- 未新增任何付费 API 调用。