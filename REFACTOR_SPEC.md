# 出海罗盘 SailCompass v6.0 · 前后端全面重构任务书

**执行者：华为云码道 CodeArts 代码智能体 · 目标：2026 华为开发者大赛（智能体创新赛）全国总决赛参赛版**

| 项 | 内容 |
| --- | --- |
| 文档版本 | v1.1（2026-11-30）· v1.1 变更：基线改为 GitHub 仓库 + v5.0 zip 增量整合（见 §0.5），缺陷口径按两个基线分别修正，M0 增加整合步骤 |
| 基线代码 | **GitHub `https://github.com/Planeer-starry/sailcompass`，`main` @ `db2b444`（tag `v4.9`，2026-11-26）** + `SailCompass-web-v5.0.zip`（文件日期 2026-11-27，页面徽标 v5.0）中有价值的增量；两者互不包含，整合规则见 §0.5 |
| 设计依据 | 《SailCompass-UI规范(2).pdf》7 页（下文简称「UI 规范」） |
| 评分依据 | 大赛官网「赛题详情」页签：功能完备度 30 / 码道深度使用 25 / 专业贴合与创新 25 / 技术架构与工程质量 15 / 交付规范性 5 |
| 读者 | ① 码道智能体（按第 3 章逐里程碑执行）② 队长与队员（按第 5 章准备作品包） |
| 放置位置 | 仓库根目录 `REFACTOR_SPEC.md`，让码道先做 Codebase 索引再读取 |

> 本文档中所有「现状」描述均来自对 v5.0 源码的逐文件阅读与实际运行验证，并标注 `文件:行号`；「目标」描述为重构后的验收口径。凡标 **[决策]** 的地方是本文替团队做的技术选型，队长可在执行前改，改后请同步修改对应里程碑的验收命令。

---

## 目录

- [0. 怎么用这份文档](#0-怎么用这份文档)
- [1. 现状解析（As-Is）](#1-现状解析as-is)
- [2. 重构目标（To-Be）](#2-重构目标to-be)
- [3. 里程碑执行计划 M0–M7](#3-里程碑执行计划-m0m7)
- [4. 红线与约束](#4-红线与约束)
- [5. 作品包与答辩材料映射](#5-作品包与答辩材料映射)
- [6. 风险登记](#6-风险登记)
- [附录 A 枚举字典（单一事实来源）](#附录-a-枚举字典单一事实来源)
- [附录 B UI 规范 7 页要点逐条落地表](#附录-b-ui-规范-7-页要点逐条落地表)
- [附录 C 本地存储键与请求头清单](#附录-c-本地存储键与请求头清单)
- [附录 D 验收总清单](#附录-d-验收总清单)
- [附录 E 参考资料](#附录-e-参考资料)

---

## 0. 怎么用这份文档

### 0.1 一句话

把 v5.0（FastAPI 单进程 + 17 个全局脚本拼出来的单页）重构成 **分层后端 + Vue 3 工程化前端 + 持久化 + 可观测 + 华为云部署** 的 v6.0，同时严格按 UI 规范重做界面，最终产出能直接打进国赛作品包（`ppt/ project/ video/ codearts_proof/ readme/`）的工程与材料。

### 0.2 投喂码道的三种方式

码道 CodeArts 提供 IDE、IDE 插件（VS Code / JetBrains）、CLI 等形态（见附录 E-1）。无论哪种形态，流程一致：

1. **建仓**：`git clone https://github.com/Planeer-starry/sailcompass`（或在华为云 CodeArts Repo「导入仓库」填该地址）；**不要重新解压 zip 建仓**——仓库 `main` 就是基线，zip 增量在 M0 第 0 步整合（见 §0.5）。
2. **放入规范**：把本文档放到仓库根目录 `REFACTOR_SPEC.md`，把 UI 规范 PDF 放到 `docs/design/SailCompass-UI规范.pdf`（M0 第 0 步一并提交）。
3. **建索引**：让码道对整个仓库做 Codebase 索引，然后发出第 3 章 M0 的提示词（提示词中给出 zip 解压目录的绝对路径）。
4. **逐里程碑执行**：每个里程碑单独开一个会话，使用对应提示词；会话结束前让码道写 `docs/codearts-log/M{n}-*.md`（见 0.3）。
5. **每个里程碑一次提交**：`git commit -m "feat(m1): backend layering + sqlite persistence"`，提交信息里带里程碑编号，答辩时可按提交展示推进节奏。

> 码道的「规范驱动开发」入口以当前版本 UI 为准：本质是把 `REFACTOR_SPEC.md` 的某一章作为规范输入，让码道先出计划、再改代码、再跑验收命令。本文档每一节都可以独立作为规范输入。

### 0.3 执行纪律（直接服务「码道深度使用 25 分」）

| 纪律 | 原因 |
| --- | --- |
| 一里程碑一会话一提交 | 对话记录与提交一一对应，截图时能说清「哪段对话产出了哪次提交」 |
| 每个会话开头贴对应提示词，结尾让码道写日志 | `docs/codearts-log/M{n}-日期.md` 固定五段：任务提示词原文 / 码道的计划 / 改动文件清单 / 验收命令与真实输出 / 遗留问题 |
| 验收命令必须真实执行并把输出粘进日志 | 评审看「使用证明材料的完整性与真实性」；日志里的输出必须能在 CI 里复现 |
| 不跳里程碑 | M1 的持久化是 M3 审阅流的前提；跳步会导致后面返工 |
| 每个里程碑结束队长做一次人工走查（10 分钟） | 用 UI 规范对应页核对，问题记到下一里程碑提示词的「补充要求」 |

### 0.4 评分维度 → 本任务书章节映射

| 评分维度（分值） | 评审细则 | 对应章节 |
| --- | --- | --- |
| 功能完备度（30） | 核心功能完成度与可用性；逻辑顺畅；交互专业度 | §2.5 UI 规范落地、§3 M3/M4/M5、附录 B/D |
| 码道深度使用（25） | 全流程覆盖；Prompt 质量；证明材料完整真实 | §0.3、§3 每个里程碑的提示词、§5 作品包 |
| 专业贴合与创新（25） | 贴合专业实际需求；差异化创新；行业洞察 | §1.1 业务定位、§2.4 华为云融合（LLM 调用追踪/证据链）、§5 答辩叙事 |
| 技术架构与工程质量（15） | 选型合理、架构稳定；代码规范可维护；结合华为云服务 | §2.2–2.10、§3 M1/M6/M7 |
| 交付规范性（5） | 材料完整、格式合规；文档可复现 | §5、附录 D |

### 0.5 基线来源与整合（v1.1 新增）

**两个来源的关系**（已逐文件比对，换行符归一化后 28 个文件实质不同）

| | GitHub 仓库 `main`（tag v4.9） | v5.0 zip |
| --- | --- | --- |
| 时间 | HEAD 2026-11-26 00:28，24 次提交（作者 XuHongXin，11-07 → 11-26），工作区干净，`main` 跟踪 `origin/main` | 文件日期 2026-11-27 14:00–18:31，zip 生成 18:37；**比仓库新一天，未推送** |
| 功能 | 四段流水线、追问、改写、版本历史、识图 ×3、翻译、生图、问答、指引、介绍、设置——路由与视图与 zip 完全一致 | 同左 |
| 版本历史模型 | **v2**：`current_versions` 记录当前版本号；首次直出即写入历史为第 1 版；最新版也在列表；20 条含最新；README「版本规则」已文档化 | **v1（旧）**：历史只存旧版，当前版在 `result` 里；上限 20 个旧版 |
| 枚举 | 市场 31 / 语言 16（intent、demo_builder、catalog.js 三处一致）；`demo_translate` 术语表 8 语 | 市场 40 / 语言 32（intent、catalog.js、prompts/intent.md）；但 `demo_builder` 仍 31/16、`demo_translate` 30 |
| 演示意图解析 | `_demo_intent` 为关键词预设版（intent.py 193 行） | **规则解析增强版**（intent.py 568 行：全角归一、规格正则、品类/产品词表、平台/语言别名、卖点/参数拆分） |
| 工程卫生 | `main.py` 已清理 `/v1 /v2`、`FRONTEND_V1/V2`；`.gitignore` 含 `node_modules/` | **回退**：重新出现 `/v1` `/v2`、`FRONTEND_V1/V2`、`DEMO_RESULT_PATH`；多出 `check.bat`；README 提到不存在的 `demo_cache/` |
| 作品包材料 | 已含 `codearts_proof/`（6 个目录 56 张截图）、`ppt/出海罗盘_答辩PPT_v2_4.9.pptx`、`readme/…作品说明文档_4.9.pdf` | 无 |
| 其他增量 | — | `ask-demo-banner`（问答页演示提示条）、表单卖点 placeholder/help 文案、`demo_answers.json` 的 `fallback_answer`、`prompts/intent.md` 的卖点/参数拆分规则与 40/32 枚举、`demo_builder.py` 三处文案微调 |

**结论**：以仓库 `main` 为基线，吸收 zip 的增量，**丢弃** zip 的回退项。整合后打 tag `v5.1-baseline`，再进入 M0 的其余步骤。

**整合清单（M0 第 0 步执行）**

| 取自 zip（保留） | 不取（丢弃） |
| --- | --- |
| `backend/app/intent.py` 整文件（规则解析增强版） | `main.py` 的 `/v1` `/v2`、`_first_existing`、`text_configured()/demo_mode()` 双判定、`DEMO_RESULT_PATH` |
| `backend/app/prompts/intent.md` 整文件（40/32 枚举 + 拆分规则；M1 再改占位符） | `config.py` 的 `FRONTEND_V1/V2` |
| `backend/app/prompts/demo_answers.json`（`fallback_answer`） | `check.bat`（zip 独有，英文版重复诊断脚本） |
| `frontend/catalog.js`（40 市场 / 32 语言） | README 的 `demo_cache/` 条目与 5.0 版本号（版本号统一在 M0 改为 6.0-dev） |
| `frontend/demo.js` + `index.html` 的 `ask-demo-banner` 相关片段 | `index.html` / `app.js` / `render.js` 中旧版导出与历史 UI 片段（仓库 v2 UI 保留） |
| `index.html` 卖点字段 placeholder / help 文案 | `export_docx.py` / `export_pdf.py` 的差异（两边等价，保留仓库版） |
| `demo_builder.py` 三处文案微调（人工挑） | `task_manager.py`（保留仓库 v2） |

**分支与提交策略**

```
main (db2b444, v4.9)
 └─ feat/v6-baseline   ← M0 第 0 步：按上表整合，commit "merge: integrate v5.0 zip increments into v4.9 baseline"，tag v5.1-baseline
     └─ feat/m0 … feat/m7   ← 每个里程碑一个分支 + PR 回 main；提交信息带里程碑号
         └─ tag v6.0-rc1 … v6.0（M7 结束）
```

**码道如何拿到仓库**：三种任选——① 本地 `git clone` 后用码道 IDE / VS Code 插件打开仓库目录；② 华为云 CodeArts Repo「导入仓库」填 GitHub 地址（导入后 CodeArts 流水线可直接用）；③ 码道 CLI 在克隆目录内执行。无论哪种，第 0 步都由码道在 `feat/v6-baseline` 上完成，zip 解压在仓库外任意路径（提示词里给绝对路径），**不要把 zip 解压进仓库**。

**[决策] 版本历史模型采用仓库 v2**（首次直出入历史、当前版本号、最新版在列表、20 条含最新）。理由：它是已提交省赛的版本、README 已写明「版本规则」、与 UI 规范 p3「最多 20 条，支持预览、回退和导出」兼容。v6.0 的 `/revisions` 接口返回 `current_version`，前端把当前版作为列表第一项；上限判断为 `len(history) + 1 <= 20`。

---

## 1. 现状解析（As-Is）

### 1.1 产品是什么

**出海罗盘 SailCompass** 面向东莞中小工厂与跨境卖家：填一次产品资料，四段流水线依次产出 **市场洞察 → 中文上架文案 → 合规体检 → 交叉质检**，支持对任一段追问、协商改写、版本历史、重算质检，红项逐条表态后导出 Word / PDF / Markdown。另有四个独立工具：一句话填表（意图解析）、产品识图回填、05 多语翻译、06 智能生图，以及「聆听您的声音」自由问答、跨境指引、罗盘介绍、模型设置。

```
首页 #/ ──┬─ 手动填表 ─┐
          ├─ 一句话填表（/api/parse-intent → 预填 → 自动生成）
          └─ 拍照填表（/api/analyze-image → 覆盖回填）
                      ▼
          工作台 #/report  ──POST /api/generate──▶ task_id ──GET /api/task/{id} 轮询 1.5s──▶ 四段结果
                      ▼
   分段页 #/report/{insight|listing|compliance|quality}
     ├─ 追问（/api/chat）        ├─ 改写本页（/api/revise → 自动重算质检）
     ├─ 历史版本（/api/revisions/*，最多 20 版）   ├─ 重算质检（/api/recheck-quality）
     └─ 合规：逐条选处理状态（纯前端内存）→ 勾选复核 → 标记已审核 → 导出（/api/export-docx|pdf）
独立页：#/ask（/api/ask）  #/translate（/api/translate）  #/image（/api/generate-image）  #/help  #/about  #/settings
```

运行模式三级：**请求头 `X-Force-Mode: demo` 强制演示 > `.env`/请求头模型配置正常模式 > 无配置自动演示**。演示模式全程不调模型，用规则与模板组装结果（这是现场演示的保底能力，**重构必须保留**）。

### 1.2 仓库与技术栈快照

| 层 | 现状 | 规模 |
| --- | --- | --- |
| 仓库 | GitHub `Planeer-starry/sailcompass`：`main` @ `db2b444`（tag `v4.9`），24 次提交（2026-11-07 → 11-26，作者 XuHongXin），工作区干净；已含 `codearts_proof/`（56 张截图）、`ppt/`、`readme/`；v5.0 zip 为 11-27 未推送的增量（见 §0.5） | 127 个跟踪文件 |
| 后端 | Python 3.10+ / FastAPI <1.0 / uvicorn / openai SDK / python-docx / PyMuPDF / Pillow / python-multipart；**无 ORM、无数据库、无测试、无 lint 配置** | `backend/app` 13 个 .py 共约 2,900 行（两基线相差 < 2%）+ 9 个提示词 .md + 2 个 .json |
| 前端 | **零构建**：1 个 `index.html` + 17 个全局脚本（`var`/全局函数/内联 `onclick`）+ Tailwind **运行时 JIT**（`vendor/tailwindcss.js` 407 KB 在浏览器里编译 class）+ `marked.min.js`；hash 路由；6 个手写 CSS 文件 | index.html 757 行；JS 3,491 行；CSS 2,155 行；合计 777 KB |
| 存储 | 任务表、追问历史、版本历史全部在 **进程内存**（`task_manager.TASKS`，上限 100 个任务，超限淘汰最老）；生成图落 `frontend/generated/`；用户模型配置存浏览器 `localStorage` | — |
| 部署 | `Dockerfile`（python:3.12-slim）、`docker-compose.yml`；本地启动脚本：`start-windows.bat`、`start-share-windows.bat`、`start-mac.command`、`run.sh` + 重复的 `启动.bat`（与 `start-windows.bat` 字节相同，**两个基线都有**）+ 诊断脚本 `诊断.bat`；zip 另有 `check.bat`（= 英文版 `诊断.bat`），整合时不取 | — |
| 校验 | 两个基线均未声明测试/lint 命令；本次基线：仓库与 zip 各跑 `python -m compileall -q backend` 均通过（exit 0）；`tests/`、`pyproject.toml`、`package.json` 均不存在 | — |

### 1.3 后端模块清单

| 文件 | 行数 | 职责 | 关键函数 / 备注 |
| --- | --- | --- | --- |
| `backend/app/main.py` | 590 | 应用入口、CORS/GZip/静态挂载、`/`、`/v1`、`/v2`、health、generate、任务轮询、chat、ask、translate、revise、revisions 读取/删除、recheck-quality、test-config、analyze-image、generate-image；内嵌 20 条演示问答知识库 | `_run_pipeline` :294、`revise` :468（约 60 行业务逻辑写在路由里）、`_DEMO_ASK_TOPICS` :120。注释 :72 自称「守 main.py 行数红线」，实际已 590 行 |
| `task_manager.py` | 102 | 内存任务表 + 追问历史 + 版本历史 | `TASKS` :7、`MAX_TASKS=100` :10、`MAX_REVISIONS=20` :17 |
| `agents.py` | 318 | 四 Agent、协商改写、追问、自由问答、翻译、识图；OpenAI 客户端惰性单例 | `call_llm_messages`、`_parse_compliance_rows` 四级容错；`_strip_code_fence` :127、`_extract_braces` :303（与 intent.py 重复） |
| `intent.py` | 503 | `/api/parse-intent`：正常模式调模型 + 枚举规整；演示模式规则解析（正则规格抽取、品类/产品词表） | `CATEGORIES` :21、`_CATEGORY_WORDS` :357、`_demo_intent` :418；`_strip_code_fence` :260、`_extract_braces` :271、`_parse_json_object` :280 |
| `demo_builder.py` | 260 | 按表单信息组装四段演示结果 | `MARKETS` :9（31 个）、`CATEGORIES` :43、`PLATFORMS` :67、`_pick()` 兜底键 `"其他"` |
| `demo_image.py` | 149 | Pillow 本地合成演示图（渐变 + 卡片 + 中文） | `FONT_CANDIDATES` :27（Windows/Noto/文泉驿/苹方） |
| `demo_translate.py` | 158 | 术语表 + 模板生成演示译文 | `LANGUAGES` 30 个（缺 Italiano、Português）；术语表内置 8 语 |
| `export_docx.py` | 209 | Word 导出（python-docx）+ GET/POST 路由 | `build_report_docx` :141；页脚硬编码「信风队 Tradewind」 |
| `export_pdf.py` | 144 | PDF 导出（PyMuPDF 内置 china-s 字体）+ GET/POST 路由 | `build_report_pdf` :74；与 docx 各写一遍章节组装 |
| `image_gen.py` | 165 | 文生图 / 参考图编辑（openai SDK images.* → 失败降级 `client.post`），下载落盘 | `urllib.request.urlopen` :107（无 SSRF 防护）；超时 120 s |
| `llm_config.py` | 72 | 请求级配置解析（header > .env）、`text/vision/image_ready`、连通测试 | `X-LLM-Key` :23 等请求头明文携带密钥 |
| `config.py` | 13 | 路径常量 + `load_dotenv` | `FRONTEND_V1/V2` :14-15 指向不存在的 `frontend-v1/v2` |
| `tools.py` | 62 | 违禁词库校验、认证查询、商标词 | `TRADEMARKS` :71 硬编码在代码里，与 `compliance_words.json` 分离 |
| `compliance_words.json` | — | 平台违禁/风险词、市场×品类认证、品类风险 | 版本 `1.0`；无 schema 校验 |
| `prompts/*.md` ×9 | — | intent / insight / listing / compliance / quality / revision / ask / image / translate | 质量高，含「禁止编造数字/认证」等硬约束；枚举以**纯文本**写死在 intent.md 中 |

> 下表行数与行号为 **zip v5.0** 口径；仓库 v4.9 对应文件略有不同（`main.py` 689、`task_manager.py` 153、`intent.py` 193 行），整合后由 M0 重新核对行号。

### 1.4 前端模块清单

| 文件 | 行数 | 职责 | 备注 |
| --- | --- | --- | --- |
| `index.html` | 757 | 全部 6 个视图的 DOM 写死在一个文件；内联 `onclick` 调全局函数；`__BUILD_ID__` 占位 | :7 加载 Tailwind 运行时；:128 版本徽标 v5.0；:772 文案「16 种语言」与实际 32 种不符 |
| `app.js` | 876 | 状态机：生成、轮询（1.5 s，上限 5 min）、阶段联动、合规审核闸口、导出弹窗、追问、改写、版本管理 | :10 `POLL_INTERVAL`；:266 结果存在 `window.lastResult`；:339-340 处理状态「纯内存，不发请求」；:28 操作 `.tab-btn`（HTML 中不存在） |
| `router.js` | 166 | hash 路由：`parseHash` 白名单 → `.view` 显隐 → `body.route-*` 类 → 标题/返回/侧栏高亮 | 路由表：`#/`、`#/report`、`#/report/{sec}`、`#/ask`、`#/help`、`#/about`、`#/translate`、`#/image`、`#/settings` |
| `render.js` | 141 | Markdown 渲染（只转义 `&` `<` 后交 marked）、合规表格、聊天气泡、`rowsToMarkdown`、Blob 下载 | :4 `renderMarkdown` |
| `settings.js` | 233 | 设置页：服务商预设（智谱/DeepSeek/硅基流动/自定义）、保存到 localStorage、连通测试；按需注入 `settings.css` | :227 写 `localStorage`；:255 动态 `<link>` |
| `demo.js` | 217 | 演示模式开关；**劫持 `window.fetch`** 给同源 `/api/` 注入 `X-Force-Mode` 与 `X-LLM-*` 头 | :25 `installApiHeaderFetch`；必须在 `scene_image.js` 之前执行 |
| `intent.js` | 205 | 侧栏注入「一句话填表」折叠区；`sessionStorage` 预填 → 进工作台自动生成 | :192 `consumeIntentPrefill` |
| `image.js` / `field_image.js` / `listing_image.js` | 158 / 110 / 162 | 三处识图入口（表单整体、字段旁、Listing 区） | `image.js:104 fillForm` **覆盖式**回填，与 UI 规范「冲突先确认再覆盖」不符 |
| `scene_image.js` | 384 | 生图工作台；历史图最多 60 张（仅内存） | :14 `SCENE_HISTORY_LIMIT` |
| `translate.js` / `ask.js` / `help.js` / `glossary.js` / `catalog.js` / `nav.js` / `tab.js` | 174 / 161 / 118 / 28 / 156 / 35 / 81 | 翻译页 / 自由问答 / 指引页与术语 / 名词表 / 产品字典 / 导航增强 / Tab 增强 | `tab.js:62` 依赖 `#tabs` 容器（HTML 中不存在）→ 整个文件是死代码；`catalog.js:7` 第四份枚举副本；`help.js:123`「16 种语言」 |
| CSS ×6 | 2,155 | `style.css` 273 / `layout.css` 1164 / `motion.css` 331 / `anim.css` 158 / `help.css` 155 / `settings.css` 51 / `responsive.css` 23 | 三处独立 `:root` 令牌块（`layout.css:3`、`motion.css:6`、`anim.css:5`）；`style.css:211` 仍有 `body:not(.route-work)` 死规则（路由类早已改为 `route-report`） |

### 1.5 运行模式与配置链

```
请求 → demo.js 包装的 fetch ──┐  X-Force-Mode: demo（localStorage sailcompass_force_demo=1）
                              ├─ X-LLM-Base-Url / X-LLM-Key / X-LLM-Model / X-Vision-Model / X-Image-Model
                              ▼        （localStorage sailcompass_llm_config）
llm_config.resolve_llm_config(request)：header 有值优先，缺失字段逐项回落 .env（API_*、VISION_*、IMAGE_*）
from_header=True 时才把 cfg 透传给 agents（否则 agents 用全局单例 client）
→ 无文本三件套 → 自动演示
```

`/api/health` 返回 `demo_mode`、`mode_source`、三类 `*_configured` 与模型名；前端据此注入「演示模式/正常模式」切换按钮。

### 1.6 数据模型（现状）

- **任务**（`task_manager.TASKS[task_id]`）：`status(running|done|failed)`、`stage`、`progress(0-4)`、`result{insight,listing,compliance[],compliance_raw,quality,revisions{},demo,demo_notice,tool_trace}`、`revisions{section:[{version,content,instruction,time}]}`、`section_times{}`、`error`、`created`。
- **合规行**：`item, risk_level(红|黄|绿), basis, action, need_verify(是|否)`（后端 `_fix_row` 规整）+ `action_status(待处理|已整改|不适用|已确认)`（**仅前端内存**，导出时才随 POST body 回传）。
- **意图结果**：`intent(generate|consult), product, category, platform, market, languages[], selling_points, params, note, inferred[]`。
- **识图结果**：`image_type(product|selling_points|params|translation), product, category, selling_points[], params{}, source_text, uncertain[]`。
- **追问历史**：`CHAT_HISTORY["task_id:tab"]`，每组合最多 10 轮；首页问答历史仅在前端内存（离开页面即清，`ask.js:153` MutationObserver）。

### 1.7 API 契约（现状）

| 方法 | 路径 | 请求 | 响应 | 演示模式行为 |
| --- | --- | --- | --- | --- |
| GET | `/`、`/v1`、`/v2` | — | `index.html`（替换 `__BUILD_ID__`，`Cache-Control: no-cache`） | 同 |
| GET | `/api/health` | 可带 `X-Force-Mode` | `{ok, vision_configured, image_configured, text_configured, demo_mode, mode_source, text_model, vision_model, image_model}` | — |
| POST | `/api/parse-intent` | `{text≤200}` | 意图结果（见 1.6） | 规则解析 `_demo_intent` + `demo:true` |
| POST | `/api/generate` | `{product*, selling_points, params, category, platform, market, languages[]}` | `{task_id}` / 400 `{error}` | `_run_demo_pipeline`，每段 `sleep 0.6s` |
| GET | `/api/task/{task_id}` | — | `{status, stage, progress, result, error}` / 404 | 同 |
| POST | `/api/chat` | `{task_id, tab, question}` | `{answer}` / 400·404·500 `{error}` | 固定 `chat_answer` + `demo:true` |
| POST | `/api/ask` | `{question≤200, history[]}` | `{answer}` | 关键词命中 20 主题知识库 |
| POST | `/api/translate` | `{text≤12000, doc_type, languages[], terms}` | `{translation}` | 术语表模板 |
| POST | `/api/revise` | `{task_id, section(insight|listing|quality), instruction}` | `{ok, section, content, quality, revision}` | 原文追加「演示改写」说明 |
| GET | `/api/revisions/{task_id}/{section}` | — | `{ok, section, current, current_time, history[], limit, revisions}` | 同 |
| POST | `/api/revisions/{task_id}/{section}/delete` | `{versions[]}` | `{ok, removed, history}` | 同 |
| POST | `/api/recheck-quality` | `{task_id}` | `{ok, quality}` | 占位质检 |
| POST | `/api/test-config` | `{base_url, api_key, model}` | `{ok, latency_ms}` / `{ok:false, error}` | — |
| POST | `/api/analyze-image` | multipart `file`（JPG/PNG ≤20 MB） | 识图结果（见 1.6） | 固定 `image_result` + `demo:true` |
| POST | `/api/generate-image` | `{product*, scene(outdoor|home|gift), description, image_kind(main|detail|detail_square|scene|other), reference_image(dataURL), count≤6}` | `{images[]}` | Pillow 合成 `/static/generated/demo_*.png` |
| GET/POST | `/api/export-docx/{task_id}` | GET `?sections=`；POST `{sections[], contents{}}` | .docx 流（RFC 5987 文件名） | 同 |
| GET/POST | `/api/export-pdf/{task_id}` | 同上 | .pdf 流 | 同 |

错误格式不统一：多数接口返回 `{"error": "中文"}`，revisions/revise/recheck 返回 `{"ok": false, "error": ...}`，部分 500 不带 `error`。

### 1.8 现状问题清单（按优先级）

**P0 — 影响可用性 / 演示安全（已实际复现）**

| # | 问题 | 证据 | 影响 |
| --- | --- | --- | --- |
| B-P0-1 | **演示模式下选「帮我推荐」市场必失败；zip v5.0 另有 9 个市场失败**：`demo_builder._pick()` 兜底键是 `"其他"`，但 `MARKETS` 字典没有该键 → `KeyError: '其他'` → 任务 `failed`「演示数据不可用」 | 两个基线实测：`build_demo_result({'market': '帮我推荐'})` 均抛错；zip 中 俄罗斯/乌克兰/土耳其/巴基斯坦/孟加拉国/埃及/摩洛哥/秘鲁/阿根廷 也抛错（`demo_builder.py:9` MARKETS 31 个 vs `intent.py:21` MARKETS 40 个）；仓库 v4.9 的 intent/catalog/demo_builder 均为 31，故仅「帮我推荐」出错 | 现场演示选到即翻车；整合后若只扩 intent 不扩 demo_builder 会把 9 个市场问题带进 v6 |
| B-P0-2 | **枚举多处漂移**：zip 市场意图 40 vs 演示 31，语言 32 vs 30（demo_translate 缺 Italiano/Português）vs 16（demo_builder；UI 文案「16 种语言」）；仓库 v4.9 虽三处一致但只有 31 市场 / 16 语言，比 zip 少 9 市场 / 16 语言；demo_translate 术语表仓库仅 8 语 | `intent.py:21`、`demo_builder.py:9/43/67`、`catalog.js:7`、`prompts/intent.md` 纯文本枚举；仓库 `demo_translate.py` `TERM_LANGUAGES` | 前端能选、后端不认；演示翻译对部分语言输出「待补充」；整合时若漏扩即把缺陷带入 v6 |
| B-P0-3 | **密钥经请求头明文随每次请求发送，且无任何鉴权/限流**：`allow_origins=["*"]`；任何人可打 `/api/generate` 消耗服务器 `.env` 里的密钥 | `main.py:48`、`llm_config.py:23`、`settings.js:227` | 公网部署即被刷额度；HTTPS 缺失时密钥裸奔 |
| B-P0-4 | **任务/结果/版本/处理状态不持久**：进程重启全丢；多实例不共享；`MAX_TASKS=100` 淘汰最老；合规处理状态只在前端内存 | `task_manager.py:7/10`、`app.js:339` | 答辩现场刷新页面即丢结果；无法做「历史报告」 |

**P1 — 架构与工程质量**

| # | 问题 | 证据 |
| --- | --- | --- |
| B-P1-1 | 路由层承载业务：`revise` 约 60 行含版本上限判断、质检重算、历史归档；`_run_pipeline`/`_run_demo_pipeline` 写在入口文件 | `main.py:468`、`:294` |
| B-P1-2 | JSON 容错工具重复实现两份 | `agents.py:127/303` vs `intent.py:260/271/280` |
| B-P1-3 | 双前端遗留：`/v1` `/v2` 路由、`STATIC_V1/V2` 回落、`DEMO_RESULT_PATH` 死变量——**仅 zip v5.0 有，仓库 v4.9 已清理**；整合时不要带回 | zip `main.py:85/196`、`config.py:14-15` |
| B-P1-4 | 配置判定两套（`text_configured()` 读 env vs `llm_config.text_ready(cfg)`）；客户端「全局单例 + 临时 client」并存 | `main.py:92-99`、`agents.py:17-36` |
| B-P1-5 | 导出两套章节组装逻辑；页脚硬编码队名（前端顶栏同样硬编码） | `export_docx.py:141`、`export_pdf.py:74`、`export_docx.py:137/152`、`index.html:127` |
| B-P1-6 | 演示知识库/词表/预设散落 5 处（`main.py:120` 20 主题、`demo_answers.json`、`demo_builder.py`、`intent.py:357` 品类词表、`tools.py:71` 商标表） | — |
| B-P1-7 | 生成图下载无 SSRF 防护（URL 来自模型响应）；落盘无清理 | `image_gen.py:107` |
| B-P1-8 | 无结构化日志、无 request id、无 LLM 调用记录（仅 image_gen 一个 logger）；UI「证据来源与调用痕迹」只是固定文案 | `image_gen.py:14-21`、`app.js renderToolTrace` |
| B-P1-9 | 后台任务无并发上限/重试/分段恢复；LLM 超时 180 s × 4 段 | `main.py:294`、`agents.py:26` |
| B-P1-10 | 无测试、无 lint、无类型检查、无 CI | 仓库无 `tests/`、`pyproject.toml` |
| B-P1-11 | Docker 镜像未装中文字体，Linux 下演示图中文退化 | `Dockerfile`、`demo_image.py:27` |

**P1 — 前端**

| # | 问题 | 证据 |
| --- | --- | --- |
| F-P1-1 | 无构建、无模块化：17 个脚本靠加载顺序与全局函数协作，内联 `onclick`；存在隐式时序依赖：`demo.js:55` 注释要求 fetch 包装「必须早于 scene_image.js 的 health 请求」，但 `demo.js`（index.html:39）排在 `scene_image.js`（:34）之后，能工作只是因为两者都在 `DOMContentLoaded` 回调里才发请求；`glossary.js`（:24）必须早于 `help.js`（:35） | `index.html:24-40`、`demo.js:55-56`、`scene_image.js:384` |
| F-P1-2 | Tailwind **运行时 JIT**（407 KB JS 在浏览器编译）+ 6 个手写 CSS 并存，两套样式体系 | `index.html:7`、`vendor/tailwindcss.js` |
| F-P1-3 | 单文件 757 行承载 6 个视图；settings/help 又用 JS 字符串拼 DOM，三种范式混用 | `index.html`、`settings.js:40-100`、`help.js:60-110` |
| F-P1-4 | 状态散落：`window.lastResult`、`revisionState`、`chatHistories`、`askHistory`、`sceneHistory`、4 个 localStorage 键 + 1 个 sessionStorage 键 | `app.js:266` 等 |
| F-P1-5 | 轮询无取消（切页继续轮询）、无 SSE | `app.js:10` |
| F-P1-6 | 死代码：`tab.js` 整文件（两个基线都加载了它，但 HTML 中没有 `#tabs`）、`app.js:28 .tab-btn`、`style.css:7 .tab-btn`、`style.css:211 route-work` | zip 行号；仓库对应文件同样存在 |
| F-P1-7 | 识图覆盖式回填，不符 UI 规范「冲突先确认再覆盖」 | `image.js:104` |
| F-P1-8 | 无 DOMPurify；`marked.parse` 前只转义 `&` `<`；错误气泡 `innerHTML` 拼接后端字符串 | `render.js:4`、`ask.js:107` |
| F-P1-9 | 无 a11y（toast 无 `aria-live`、弹窗无焦点陷阱/ESC）、无单元测试、无 E2E | — |
| F-P1-10 | 合规导出门槛只卡「红项」，UI 规范要求「红黄待处理归零」且需「定位首项」 | `app.js:339-380`、UI 规范 p4 |

**P2 — 交付与文案**

| # | 问题 | 证据 |
| --- | --- | --- |
| D-P2-1 | 启动脚本 5 套（`启动.bat` 与 `start-windows.bat` 字节相同，两个基线都有）、诊断脚本 zip 有 2 套中英重复（仓库仅 `诊断.bat`） | `启动.bat` = `start-windows.bat`（均 2,126 字节，SHA-256 相同）、`诊断.bat` / `check.bat`（zip） |
| D-P2-2 | 文案与实际不符：「16 种语言」（实际 32）；启动脚本要求标签页标题含「v5.0」而 `<title>` 不含 | `index.html:772`、`help.js:123`、`start-windows.bat:44` |
| D-P2-3 | README 提到 `demo_cache/` 目录，压缩包中不存在（代码里 `DEMO_RESULT_PATH` 也未被使用） | README「目录结构」、`main.py:85` |

### 1.9 基线校验结果

- 仓库 v4.9 与 zip v5.0 各跑 `python -m compileall -q backend` → 均 exit 0（13 个模块语法通过）。
- 两个基线的 `tests/`、`backend/tests/` 均不存在；无 `pyproject.toml` / `pytest.ini` / `package.json` / `tsconfig.json` / ESLint 配置。
- 两个基线都**没有可复用的自动化基线**；M0 第 0 步整合、第 1 步起用演示模式给现有 API 拍「黄金快照」，再开始重构。

---

## 2. 重构目标（To-Be）

### 2.1 目标定义与成功标准

v6.0 = **同一套业务与提示词硬约束不变**的前提下，达到以下可验证状态：

| # | 成功标准 | 验证方式 |
| --- | --- | --- |
| G1 | 四段流水线 + 追问/改写/版本/重算 + 识图/翻译/生图/问答 + 三格式导出 **全部可用**，且演示模式零配置可跑完整流程 | Playwright 在 1280 px 与 375 px 各跑一遍演示模式全流程（附录 D-2） |
| G2 | 任务、结果、版本、追问、合规处理状态 **持久化**，重启不丢；支持按 `task_id` 回看历史报告 | `docker compose restart app` 后 `GET /api/v1/tasks/{id}` 仍返回完整结果 |
| G3 | 枚举（品类/平台/市场/语言）**单一事实来源**，前后端与提示词同源 | `GET /api/v1/catalog` 与 `prompts/` 渲染结果由同一 `catalog.py` 生成；漂移测试通过 |
| G4 | 生成进度 **SSE 实时推送**（保留轮询兼容） | `curl -N /api/v1/tasks/{id}/events` 收到 `stage/progress/done` 事件 |
| G5 | 界面 **逐条满足 UI 规范 7 页**（附录 B 有逐条勾选表） | 队长按附录 B 走查 + Playwright 截图基线 |
| G6 | 红黄待处理归零才可导出，后端同样拦截 | 未处理完请求导出 → HTTP 422 `COMPLIANCE_PENDING` |
| G7 | 每次 LLM 调用有记录（模型、提示词版本、耗时、token、状态），前端「证据与调用痕迹」展示真实数据 | `llm_calls` 表有记录；`/api/v1/tasks/{id}/trace` 返回 |
| G8 | 公网部署安全：HTTPS、CORS 白名单、写接口鉴权、IP 限流、上传校验、SSRF 防护 | 安全用例（附录 D-3）通过 |
| G9 | 质量门禁：`ruff` + `pytest`（≥ 60 用例）+ `vue-tsc` + `vitest` + `npm run build` 全绿；CodeArts 流水线一键执行 | 流水线截图 |
| G10 | 华为云：模型经华为云 MaaS / 盘古适配器可切换；应用可部署到 ECS/CCE，数据到 RDS/GaussDB，图片到 OBS | `.env` 切换 provider 后 `/api/health` 显示华为云；部署文档可复现 |
| G11 | 作品包五目录齐备，`readme/` 可按步骤复现 | 按第 5 章清单打钩 |

### 2.2 目标架构

```
sailcompass/
├── README.md                      ← readme/ 的源头：环境依赖、一键安装、部署步骤、开源组件、码道应用总结
├── REFACTOR_SPEC.md               ← 本文档
├── docs/
│   ├── architecture.md            ← 架构说明（答辩用）
│   ├── design/SailCompass-UI规范.pdf
│   ├── ui-tokens.md               ← 设计令牌表（附录 B 的可编辑版）
│   ├── api/openapi.yaml           ← 由 /api/v1/openapi.json 导出
│   └── codearts-log/              ← M0..M7 码道会话日志（codearts_proof/ 的源头）
├── deploy/
│   ├── Dockerfile                 ← 多阶段：node 构建前端 → python 运行；装 fonts-noto-cjk；非 root
│   ├── docker-compose.yml         ← app + db(postgres 可选)
│   └── huaweicloud.md             ← ECS/CCE + RDS/GaussDB + OBS + AOM/LTS 部署手册
├── backend/
│   ├── pyproject.toml             ← ruff / pytest / mypy 配置
│   ├── requirements.txt  .env.example
│   ├── app/
│   │   ├── main.py                ← 只做：创建 app、挂 /api/v1 路由、静态资源、生命周期、中间件
│   │   ├── settings.py            ← pydantic-settings：APP_*、LLM_*、DATABASE_URL、STORAGE_*、SECURITY_*
│   │   ├── api/v1/                ← 路由 + Pydantic schema + 依赖；不含业务逻辑
│   │   │   ├── health.py  catalog.py  tasks.py  chat.py  intent.py
│   │   │   ├── translate.py  images.py  exports.py  compliance.py  settings.py
│   │   │   └── compat.py          ← 旧路径 /api/* 的薄转发（迁移期保留，v6.1 删除）
│   │   ├── domain/                ← 纯业务，可单测，不 import fastapi
│   │   │   ├── models.py          ← SQLModel 表：task / task_section / section_revision / chat_message / compliance_row / image_asset / llm_call
│   │   │   ├── catalog.py         ← ★ 唯一枚举来源：Category / Platform / Market / Language（含分组、中文名、默认语言）
│   │   │   ├── pipeline.py        ← 四段编排、失败分段、重试
│   │   │   ├── compliance.py      ← 规则词库、行规整、状态流转、导出门槛判断
│   │   │   ├── revision.py  chat.py  intent.py  translate.py  imaging.py
│   │   │   └── export_ir.py       ← ReportDocument 中间表示（三类渲染器共用）
│   │   ├── agents/                ← LLM 网关
│   │   │   ├── base.py            ← Provider 协议：chat / vision / image_generate；LLMResult(text, usage, latency_ms)
│   │   │   ├── openai_compat.py   ← OpenAI 兼容协议（DeepSeek/智谱/硅基流动/华为云 MaaS 兼容端点）
│   │   │   ├── huaweicloud.py     ← 盘古 / ModelArts 专用适配器（按官方 SDK，协议不同才需要）
│   │   │   ├── registry.py        ← 按 settings 选 provider；按能力（text/vision/image）分别配置
│   │   │   └── prompts/           ← *.md 带 front-matter version；枚举用 {{categories}} 等占位符由 catalog 渲染
│   │   ├── storage/               ← db.py（engine/session）、repository.py（协议）、sqlite.py、postgres.py、objects.py（本地/OBS）
│   │   ├── exporters/             ← docx.py / pdf.py / markdown.py（只消费 ReportDocument）
│   │   ├── demo/                  ← demo_builder.py / demo_image.py / demo_translate.py / demo_data.json（读 catalog，不再自带枚举）
│   │   ├── observability/         ← logging.py（structlog JSON）、request_id.py、llm_trace.py
│   │   └── static/                ← 前端 dist（CI 拷入或 Docker 多阶段 COPY）
│   └── tests/                     ← conftest.py、unit/、api/、golden/（演示模式快照）、security/
└── frontend/
    ├── package.json  vite.config.ts  tsconfig.json  tailwind.config.ts  vitest.config.ts  playwright.config.ts
    └── src/
        ├── main.ts  App.vue  router/index.ts（hash 模式）
        ├── api/client.ts（fetch 封装：错误归一、AbortController、X-Request-ID）/ types.ts / endpoints/*.ts
        ├── stores/（Pinia）task.ts  catalog.ts  settings.ts  ui.ts
        ├── styles/tokens.css（UI 规范令牌）  base.css
        ├── components/
        │   ├── layout/   TopBar.vue  SideNav.vue  MobileMenu.vue  ModeBadge.vue
        │   ├── form/     ProductForm.vue  IntentFill.vue  PhotoFill.vue  Field.vue  LangPicker.vue
        │   ├── report/   StageProgress.vue  SectionTabs.vue  MarkdownView.vue  ComplianceTable.vue  ComplianceCard.vue
        │   │             RevisionHistory.vue  ChatPanel.vue  ExportDialog.vue  EvidencePanel.vue  ProductSummary.vue
        │   └── common/   Button.vue  Tag.vue  Modal.vue  Toast.vue  EmptyState.vue  ProgressState.vue
        ├── views/  Home.vue  Workbench.vue  Report.vue  Ask.vue  Translate.vue  ImageStudio.vue  Help.vue  About.vue  Settings.vue
        ├── composables/  useTaskStream.ts（SSE + 轮询降级）  useComplianceGate.ts  useRevisions.ts
        └── utils/  markdown.ts（marked + DOMPurify）  format.ts  storage.ts
```

**依赖方向**：`api → domain → agents/storage`；`agents` 不依赖 FastAPI；`exporters` 只依赖 `domain.export_ir`；`demo` 实现 `domain` 所需的同一接口。禁止反向 import。

### 2.3 技术选型与理由 **[决策]**

| 层 | 选型 | 备选 | 理由 |
| --- | --- | --- | --- |
| 后端框架 | **FastAPI（保留）+ Python 3.12** | 重写为 Go/Java | python-docx / PyMuPDF / Pillow 生态、团队熟悉、距国赛数周；重构价值在分层与持久化而非换语言 |
| 数据层 | **SQLModel + SQLite（WAL）默认，`DATABASE_URL` 可切 PostgreSQL/GaussDB** | 纯 JSON 文件 / Redis | 零配置本地跑；华为云 RDS/GaussDB 一键切换；评审看「架构稳定」 |
| 实时 | **SSE**（`text/event-stream`）+ 轮询兼容端点 | WebSocket | 单向推送足够；穿透代理简单；旧前端仍可轮询 |
| 任务执行 | **`asyncio` 任务 + 信号量限并发 + 可重试**；接口留 `WORKER_BACKEND=inline|arq` | Celery | 决赛前不引入消息队列；接口预留 |
| 前端框架 | **Vue 3 + Vite + TypeScript + Pinia + Vue Router（hash 模式）** | React / 保持原生 | SFC 对智能体生成友好；hash 模式符合 UI 规范「沿用单页 hash 路由」；TS 类型从 `openapi.json` 生成 |
| 样式 | **Tailwind 构建期 + `tokens.css` CSS 变量**（禁止运行时 JIT） | 继续手写 CSS | 体积从 407 KB 运行时 → 构建期裁剪；令牌与 UI 规范一一对应 |
| Markdown | marked + **DOMPurify** | — | 补齐 XSS 防线 |
| 测试 | pytest + httpx + respx（mock LLM）/ vitest + Vue Test Utils / Playwright | — | 三层覆盖；Playwright 截图作为 UI 规范验收证据 |
| 代码质量 | ruff + mypy（渐进）/ vue-tsc + eslint | — | CodeArts Check 可直接跑 |
| 部署 | 多阶段 Dockerfile；docker-compose；华为云 ECS 或 CCE | — | 评审「结合华为云其他服务」 |

### 2.4 华为云融合清单

| 等级 | 服务 | 用法 | 服务的评分项 |
| --- | --- | --- | --- |
| 必选 | **码道 CodeArts** | 全程开发工具；会话日志进 `codearts_proof/` | 码道深度使用 25 |
| 必选 | **CodeArts Repo / Check / Build / Pipeline** | 代码托管、代码检查、构建、流水线（lint→test→build→镜像） | 技术架构 15 |
| 必选 | **华为开发者空间** | 开发环境 + 算力；按大赛「赛事赋能」要求搭建与部署 | 技术架构 15 / 交付 5 |
| 必选 | **华为云模型服务（ModelArts Studio / MaaS）或盘古大模型** | 作为 text / vision / image 三类模型的 provider 之一；通过 `agents/huaweicloud.py` 或 OpenAI 兼容端点接入；**具体模型 ID、鉴权方式、是否兼容 OpenAI 协议以官方文档为准，接入时核对** | 技术架构 15「结合华为云其他服务提升能力」 |
| 推荐 | **ECS / CCE + ELB + HTTPS 证书** | 公网演示地址；HTTPS 是密钥安全前提 | 功能完备 30（现场稳定） |
| 推荐 | **RDS for PostgreSQL 或 GaussDB** | 生产 `DATABASE_URL` | 技术架构 15 |
| 推荐 | **OBS** | 生成图对象存储（`storage/objects.py` 本地/OBS 双实现） | 技术架构 15 |
| 可选 | **AOM / LTS** | 日志与指标；`observability/logging.py` 输出 JSON 便于采集 | 技术架构 15 |
| 可选 | **APIG** | 若需要 API 网关做鉴权/限流/审计 | 技术架构 15 |

### 2.5 UI 规范落地

#### 2.5.1 路由（hash 模式，沿用现有接口风格）

| 路由 | 视图 | 说明 |
| --- | --- | --- |
| `#/` | Home | 一句任务说明 + 三种填表入口（手动 / 一句话 / 拍照）+ 四步预告；下方自由问答、翻译、生图、使用帮助；罗盘介绍从帮助区进入 |
| `#/report` | Workbench | 填写产品资料（三种填法共用一份表单）；有进行中任务时显示进度 |
| `#/report/:taskId` | Report | 生成进度 → 审阅；产品摘要可展开；进度条 + 四段标签；底部导出区 |
| `#/report/:taskId/:section` | Report | `section ∈ insight \| listing \| compliance \| quality`；只显示当前段 + 「追问本段」 |
| `#/ask` `#/translate` `#/image` `#/help` `#/about` `#/settings` | 对应视图 | 辅助视图（UI 规范 p6） |

#### 2.5.2 设计令牌（`frontend/src/styles/tokens.css`，来自 UI 规范 p7）

```css
:root {
  /* 颜色 */
  --c-ink: #102238;          /* 正文／侧栏 */
  --c-ink-2: #516278;        /* 辅助文字 */
  --c-bg: #F5F7FA;           /* 应用底色 */
  --c-card: #FFFFFF;
  --c-primary: #2459D3;      /* 主操作／焦点 */
  --c-primary-hover: #1C47AC;
  --c-line: #DCE3EC;         /* 容器边线 */
  --c-input-line: #7B8A9E;   /* 输入边线 */
  --c-disabled: #E7ECF3;
  --c-selected: #EBF1FF;
  --c-red: #AB252D;  --c-red-bg: #FFF0F1;
  --c-yellow: #925300; --c-yellow-bg: #FFF4DD;
  --c-green: #216547; --c-green-bg: #E9F6EF;
  /* 字号/行高：桌面 */
  --fs-title: 28px; --lh-title: 38px;
  --fs-section: 20px; --lh-section: 28px;
  --fs-body: 14px;   --lh-body: 22px;
  /* 字号/行高：手机（≤767px 覆盖） */
  --fs-title-m: 24px; --lh-title-m: 32px;
  --fs-section-m: 18px; --lh-section-m: 26px;
  --fs-body-m: 15px;  --lh-body-m: 24px;
  /* 间距 / 圆角 / 触控 */
  --sp-1: 4px; --sp-2: 8px; --sp-3: 12px; --sp-4: 16px; --sp-6: 24px; --sp-8: 32px;
  --r-control: 8px; --r-card: 10px;
  --h-control: 44px;         /* 按钮及输入目标高 */
  --focus-ring: 0 0 0 2px var(--c-bg), 0 0 0 4px var(--c-primary); /* 2px 外描边 + 2px 间隔 */
  --font-stack: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif;
  /* 布局断点 */
  --sidebar-w: 212px;        /* ≥1200px */
}
```

**布局规则**：≥1200 px 固定 212 px 侧栏；768–1199 px 收起侧栏、收窄内容边距；<768 px 侧栏收进菜单，报告页四段换成一行段落选择器；合规区容器宽 ≥860 px 用六列表格，否则卡片；375 px 页面内边距 16 px、卡片内距 12–16 px、触控目标 ≥44×44、正文 ≥15 px。动画只碰 `transform/opacity`，尊重 `prefers-reduced-motion`。主要文字对比度 ≥4.5:1；风险徽标同时用颜色 + 文字。

#### 2.5.3 关键交互规则（UI 规范 p1–p6 提炼，逐条见附录 B）

1. **顶栏**固定，始终以文字标明「演示模式」或「真实模型」；桌面左侧主导航；手机侧栏收进菜单。
2. **三种填表方式并列**且共用一份表单，切换不丢内容；产品名唯一必填，为空时「请填写产品名」并移入焦点；清空资料前确认。
3. **一句话填表**：标记推断字段（🤖 已按语义推断）与缺失资料；识别为咨询时提供「去自由问答」。
4. **拍照填表**：显示识别进度；与已填值冲突时**先确认再覆盖**（逐字段 diff 预览，默认不覆盖）。
5. **生成按固定顺序**：提交后「正在准备」→ 当前段 → 逐段更新；失败标出段落与原因；已完成段可查看；重试沿用原资料。就绪后产品资料折叠为摘要，空间让给结果。
6. **报告页**：可展开产品摘要 → 进度条 + 四段标签 → 当前结果 → 末尾「追问本段」→ 页底导出按钮 + 可导出条件说明。长报告提供标题目录与锚点。切换段落时保留各段追问草稿。
7. **改写**：成功后替换当前内容；后续段落若已生成标「待复核」，可打开并重新质检；单段版本历史 ≤20 条，支持预览、回退、导出；删除版本前确认。
8. **文案用语**：首次显示「上架文案（商品详情页内容）」；术语说明放在旁边的可展开行，与指引页共用同一份文案（`glossary`）。
9. **合规**：六列同行（桌面）/六字段卡片（手机）；每项可展开原依据，缺少来源显示「尚无可核实依据」；红黄项从「待处理」改为「已整改／不适用／已确认」后计为已处理；风险等级与处理状态独立显示；「还有 N 项红黄风险待处理 · 定位首项」——点击滚动到第一条未处理项并聚焦其状态控件。
10. **导出门槛**：红黄待处理数归零后开放 Word / PDF / Markdown 与段落选择；各入口按拟导出版本的合规清单检查；合规重跑后新增或内容变化的风险回到「待处理」，状态仅在能可靠对应到原条目（`row_key` 相同）时保留。
11. **移动端**：纵向滚动；底部导出区留安全区；输入框聚焦时折叠固定导出区，键盘展开后仍能看到输入框与发送按钮。
12. **辅助视图**：自由问答四类示例（认证 / 平台 / 物流 / 选品），发送保留原问题、失败可重试；翻译桌面左右并排、32 种语言、右侧切换译文语言、保留中文对照与复制；生图左侧参数右侧图集；帮助「三步上手」+ 可展开术语表；罗盘介绍一句话定位 + 四段箭头 + 风险卡；设置分文本/识图/生图三块，密钥遮蔽，检测中/成功/失败，失败保留修改内容。
13. **共同状态**：每个工具保留空态 / 进行中 / 成功 / 失败；出错说明原因并提供重试入口。

### 2.6 API v1 契约（新）

统一约定：
- 前缀 `/api/v1`；旧 `/api/*` 由 `api/v1/compat.py` 转发到同一 service，**响应形状不变**，供迁移期与回归测试使用。
- 错误模型：非 2xx 一律 `{"error": {"code": "UPPER_SNAKE", "message": "中文可展示文案", "details": {...}}}`，HTTP 状态：400 参数 / 401 未授权 / 404 不存在 / 409 状态冲突 / 422 业务校验（如 `COMPLIANCE_PENDING`）/ 429 限流 / 500 内部错误。
- 所有响应带 `X-Request-ID`；写接口需 `X-App-Key`（`SECURITY_APP_KEY` 配置后启用）。
- 演示模式：请求头 `X-Force-Mode: demo` 或服务端自动判定；响应保留 `demo: true` 字段。

| 方法 | 路径 | 请求 | 响应 | 说明 |
| --- | --- | --- | --- | --- |
| GET | `/api/v1/health` | — | `{ok, version, build, git_sha, mode: {demo, source}, models: {text, vision, image: {configured, model, provider}}}` | 替代旧 health，字段超集 |
| GET | `/api/v1/catalog` | — | `{version, categories[], platforms[{group, items}], markets[{group, items}], languages[{value, zh}], defaults}` | 唯一枚举来源 |
| POST | `/api/v1/intent/parse` | `{text}` | 意图结果（同 1.6） | 一句话填表 |
| POST | `/api/v1/images/analyze` | multipart `file` | 识图结果 | 拍照填表；响应附 `conflicts[]` 由前端比对生成 |
| POST | `/api/v1/tasks` | 产品 7 字段 | `200 {task}` | 创建并启动流水线 |
| GET | `/api/v1/tasks?limit=10` | — | `{tasks[]}` | 最近的报告（首页「继续上次结果」） |
| GET | `/api/v1/tasks/{id}` | — | `{task}`（含 sections、compliance_rows、trace 摘要） | 替代轮询端点 |
| GET | `/api/v1/tasks/{id}/events` | — | SSE：`stage` / `section` / `progress` / `done` / `error`，心跳 15 s | 断线自动回退轮询 |
| POST | `/api/v1/tasks/{id}/retry` | `{from_stage?}` | `{task}` | 失败分段重试，沿用原资料 |
| PATCH | `/api/v1/tasks/{id}/sections/{section}` | `{content, instruction}` | `{section, content, quality?, revision}` | 协商改写（服务端触发质检重算 + 后续段标 `needs_review`） |
| GET | `/api/v1/tasks/{id}/sections/{section}/revisions` | — | `{current, current_time, history[], limit}` | 版本历史 |
| POST | `/api/v1/tasks/{id}/sections/{section}/revisions/{version}/restore` | — | `{section, content}` | 回退（旧版入历史） |
| DELETE | `/api/v1/tasks/{id}/sections/{section}/revisions` | `{versions[]}` | `{removed, history}` | 删除前前端确认 |
| POST | `/api/v1/tasks/{id}/quality/recheck` | — | `{quality}` | 重算质检 |
| PATCH | `/api/v1/tasks/{id}/compliance/{row_key}` | `{status}` | `{row, pending_count}` | **处理状态持久化**（替代纯内存） |
| POST | `/api/v1/tasks/{id}/compliance/recheck` | — | `{rows, preserved[]}` | 合规重跑；按 `row_key` 保留可对应状态 |
| POST | `/api/v1/tasks/{id}/chat` | `{section?, question}` | `{answer}` | 追问本段 / 报告级追问 |
| GET | `/api/v1/tasks/{id}/trace` | — | `{calls[{section, provider, model, prompt_version, latency_ms, tokens, status, at}], tools}` | 证据与调用痕迹（真实数据） |
| GET | `/api/v1/tasks/{id}/export?format=docx\|pdf\|md&sections=` | — | 文件流 | 红黄未归零 → 422 `COMPLIANCE_PENDING` |
| POST | `/api/v1/tasks/{id}/export` | `{format, sections[], contents{}}` | 文件流 | 按所选版本导出 |
| POST | `/api/v1/ask` | `{question, history[]}` | `{answer}` | 自由问答 |
| POST | `/api/v1/translate` | 同旧 | `{translation}` | — |
| POST | `/api/v1/images/generate` | 同旧 | `{images[]}` | 落 OBS/本地 |
| GET | `/api/v1/images/{asset_id}` | — | 图片流 | 替代直接暴露 `/static/generated` |
| POST | `/api/v1/settings/test` | `{base_url, api_key, model}` | `{ok, latency_ms}` / `{ok:false, error}` | 连通测试 |
| GET | `/api/v1/settings` | — | `{managed: bool, providers: {...脱敏}}` | 托管模式下前端只读 |

### 2.7 数据模型（新，SQLModel）

| 表 | 字段（要点） | 说明 |
| --- | --- | --- |
| `task` | `id(str,uuid)`、`status(running|done|failed)`、`stage`、`progress`、`product`、`selling_points`、`params`、`category`、`platform`、`market`、`languages(JSON)`、`demo(bool)`、`mode_source`、`error`、`created_at`、`updated_at`、`needs_review(JSON: [section])` | 一行一任务 |
| `task_section` | `task_id`、`section(insight|listing|compliance|quality)`、`content(Text)`、`raw(Text, 模型原文)`、`updated_at`、`current_version(int)` | 当前版；首次直出记 1（沿用仓库 v2 模型，见 §0.5） |
| `section_revision` | `id`、`task_id`、`section`、`version`、`content`、`instruction`、`content_time`、`created_at` | 历史版（含首次直出的第 1 版）；`/revisions` 把当前版并回列表首项；上限 `len(history) + 1 ≤ 20` |
| `compliance_row` | `id`、`task_id`、`idx`、`row_key(sha1(item|basis))`、`item`、`risk_level`、`basis`、`action`、`need_verify`、`status(待处理|已整改|不适用|已确认)`、`source_ok(bool)` | `source_ok=false` → 前端显示「尚无可核实依据」 |
| `chat_message` | `id`、`task_id?`、`section?`、`role`、`content`、`created_at` | 追问与首页问答都落库（首页问答 `task_id=null`） |
| `image_asset` | `id`、`task_id?`、`kind`、`scene`、`storage(local|obs)`、`key`、`demo(bool)`、`created_at` | 生成图 |
| `llm_call` | `id`、`task_id?`、`section`、`capability(text|vision|image)`、`provider`、`model`、`prompt_version`、`latency_ms`、`tokens_in`、`tokens_out`、`status`、`error`、`created_at` | 证据链 / 成本观测 |

### 2.8 LLM 网关与提示词治理

- **Provider 协议**：`chat(messages, *, model, temperature, json_mode) -> LLMResult`、`vision(image, mime, prompt)`、`image_generate(prompt, size, reference?)`。`registry.py` 按 `settings` 为三类能力分别选 provider（允许文本用华为云、生图用智谱）。
- **配置优先级**：服务端 `.env`（生产）> 请求头（仅当 `SECURITY_ALLOW_BROWSER_LLM_CONFIG=true`，默认开发/演示开启、生产关闭）。密钥永不落库、不打日志（日志中间件对 `X-LLM-Key` 等头做掩码）。
- **提示词**：`agents/prompts/*.md` 加 front-matter（`name`、`version`、`temperature`、`output: markdown|json`）；枚举用 `{{categories}}` `{{platforms}}` `{{markets}}` `{{languages}}` 占位，由 `catalog.py` 渲染，保证「提示词 == 下拉框」。**硬约束段落（禁止编造数字/型号/认证、合规暗示词、绝对化用语、纯 JSON 输出）原文保留，不得改写语义**。
- **调用记录**：每次调用写 `llm_call`，前端「证据与调用痕迹」展示模型、提示词版本、耗时、token、状态，以及词库版本/命中、识图/生图是否使用、导出是否生成。
- **超时与重试**：单次 180 s、重试 1 次（沿用）；流水线每段失败可独立重试；`WORKER_MAX_CONCURRENCY` 默认 2。

### 2.9 安全、限流、可观测

| 项 | 要求 |
| --- | --- |
| CORS | `SECURITY_CORS_ORIGINS` 白名单；默认仅同源 |
| 鉴权 | `SECURITY_APP_KEY` 非空时，所有写接口校验 `X-App-Key`；前端设置页输入一次存 sessionStorage |
| 限流 | 按 IP + 路径：LLM 类接口 10 次/分钟，其余 120 次/分钟（`SECURITY_RATE_LIMIT`） |
| 上传 | 魔数校验 JPEG/PNG；≤20 MB；参考图 ≤8 MB |
| 下载生成图 | 仅 `https`、主机在 `LLM_IMAGE_HOST_ALLOWLIST`、≤20 MB、30 s 超时 |
| 日志 | structlog JSON；`X-Request-ID` 贯穿；密钥头掩码 |
| 指标 | `/api/v1/metrics`（Prometheus 文本）可选；AOM 采集 |

### 2.10 测试与 CI

| 层 | 工具 | 覆盖 | 目标 |
| --- | --- | --- | --- |
| 后端单元 | pytest | `domain/` 全部：pipeline 编排、compliance 状态机与导出门槛、revision 上限、intent 规整、catalog 渲染、export_ir | ≥ 40 用例 |
| 后端接口 | pytest + httpx `ASGITransport` + respx | `/api/v1/*` 正常与错误码；**golden：演示模式四段输出快照**（修复 B-P0-1/B-P0-2 后拍） | ≥ 25 用例 |
| 安全 | pytest | 未带 App-Key、超限流、伪造 MIME、SSRF 主机 | ≥ 5 用例 |
| 前端单元 | vitest | stores、composables、utils（markdown 清洗、格式化） | ≥ 20 用例 |
| E2E | Playwright | 1280 px 与 375 px：演示模式「填写 → 生成 → 审阅 → 红黄处理 → 导出启用」；一句话填表；拍照填表冲突确认；版本回退 | 4 条主场景 |
| CI | CodeArts Pipeline | `ruff check` → `pytest -q` → `npm ci && npm run lint && npm run test && npm run build` → `docker build` → 推送 SWR → 部署 Deploy（手动确认） | 全绿截图进 `readme/` |

---

## 3. 里程碑执行计划 M0–M7

> 每个里程碑给出：目标 / 范围 / 产出 / 验收命令 / **码道提示词（可直接复制）**。提示词里的「规范」指向本文档章节，码道应先读规范再出计划。工作量为 1 人 + 码道的估算，总计约 17–18 个工作日（M0 含基线整合 1 天）。

### M0 · 基线整合、固化与仓库整理（1 天）

- **目标**：先把 GitHub `main`（v4.9）与 v5.0 zip 整合成唯一基线 `v5.1-baseline`，再用测试把行为钉住，清掉死代码与重复脚本。
- **范围**：⓪ **基线整合**（严格按 §0.5 清单）：从 `main` 建 `feat/v6-baseline`，带入 zip 的 `intent.py`、`prompts/intent.md`、`prompts/demo_answers.json`、`catalog.js`、`ask-demo-banner` 片段、卖点字段文案、`demo_builder.py` 三处文案；不带入 `/v1 /v2`、`FRONTEND_V1/V2`、`DEMO_RESULT_PATH`、`check.bat`、`启动.bat`、README `demo_cache`；版本徽标与 README 改为 `v6.0-dev`；整合后 `git tag v5.1-baseline`；① 新建 `backend/pyproject.toml`（ruff/pytest 配置）、`backend/tests/`；② 写 golden 测试：演示模式下对 intent.MARKETS 全部 40 个市场 + 「帮我推荐」逐一调用 `/api/generate` + 轮询，并对 `{market:"美国", product:"316 不锈钢保温杯"}` 快照四段结果；③ 修复 **B-P0-1**（`_pick` 兜底安全化）与 **B-P0-2** 止血（`demo_builder.MARKETS/LANGUAGES`、`demo_translate.LANGUAGES/TERM_LANGUAGES` 补齐到 40/32），根治留给 M1；④ 删除 `tab.js`、`.tab-btn`、`route-work` 死规则；⑤ 启动脚本去重：删除与 `start-windows.bat` 字节相同的 `启动.bat`，保留其余 4 套 + `诊断.bat`；⑥ `Dockerfile` 加 `fonts-noto-cjk`；⑦ 把本文件提交为仓库根目录 `REFACTOR_SPEC.md`，UI 规范 PDF 放 `docs/design/`。
- **产出**：`feat/v6-baseline` 分支 + tag `v5.1-baseline`、`backend/tests/golden/test_demo_pipeline.py`、`backend/tests/api/test_health.py`、`docs/codearts-log/M0-*.md`。
- **验收**：`cd backend && python -m pytest -q`（golden 通过，40 个市场 + 「帮我推荐」逐一 `status=done`）；`python -m compileall -q app tests`；`git diff v4.9..v5.1-baseline --stat` 中**不出现** `/v1`、`FRONTEND_V1`、`check.bat`、`DEMO_RESULT_PATH`。
- **码道提示词**：

```
你是本仓库的资深后端工程师。先完整阅读根目录 REFACTOR_SPEC.md 的 §0.5、§1.8、§1.9、§2.10 和本里程碑 M0 说明，再阅读 backend/app/demo_builder.py、intent.py、main.py、config.py、task_manager.py。
背景：当前仓库是 GitHub main（tag v4.9）。v5.0 zip 解压在 <ZIP_DIR，绝对路径>（不要把它复制进仓库）。两者互不包含，整合规则见 §0.5；版本历史模型保留仓库 v2（task_manager.current_versions），不要用 zip 的旧版替换。
任务：
0. 基线整合：从 main 建 feat/v6-baseline；按 §0.5「整合清单」只带入 zip 的 intent.py、prompts/intent.md、prompts/demo_answers.json、frontend/catalog.js、index.html+demo.js 中 ask-demo-banner 相关片段、卖点字段 placeholder/help 文案、demo_builder.py 三处文案；禁止带入 /v1 /v2、_first_existing、text_configured()/demo_mode()、DEMO_RESULT_PATH、FRONTEND_V1/V2、check.bat、启动.bat、README demo_cache。版本徽标与 README 版本号改为 v6.0-dev。提交并打 tag v5.1-baseline。
1. 新建 backend/pyproject.toml（ruff、pytest 配置，Python 3.12，target-version py312），新建 backend/tests/conftest.py 提供 FastAPI TestClient 与临时目录 fixture。
2. 新建 backend/tests/golden/test_demo_pipeline.py：对 intent.MARKETS 全部 40 个市场 + "帮我推荐"，用 X-Force-Mode: demo 调用 /api/generate 并轮询到 done，断言 status=done 且四段非空；对 {market:"美国", product:"316 不锈钢保温杯"} 的四段输出做快照（首次生成快照文件并提交）。
3. 修复 demo_builder._pick 对不存在的兜底键抛 KeyError 的问题，并把 demo_builder.MARKETS/LANGUAGES、demo_translate.LANGUAGES/TERM_LANGUAGES 补齐到 intent 的 40 市场 / 32 语言（本里程碑先补齐数据，单一来源重构留给 M1）。
4. 删除死代码：frontend/tab.js、app.js 中对 .tab-btn 的操作、style.css 中 .tab-btn 与 body:not(.route-work) 规则、index.html 对 tab.js 的引用；确认 main.py/config.py 中没有 /v1 /v2 与 FRONTEND_V1/V2（整合时不该有）。
5. 启动脚本去重：删除与 start-windows.bat 字节相同的 启动.bat（两个基线都有该重复文件），保留 start-windows.bat、start-share-windows.bat、start-mac.command、run.sh + 诊断.bat，不要新增。
6. Dockerfile 安装 fonts-noto-cjk（apt-get，清理 apt 缓存），增加非 root 用户运行。
7. 把 REFACTOR_SPEC.md 提交到仓库根目录，docs/design/SailCompass-UI规范.pdf 放入 docs/design/。
约束：不得修改 prompts/*.md 的硬约束语义（intent.md 整文件带入属例外，内容以 zip 版为准）；不得改变 /api/* 的响应形状；不要顺手重构其他模块；不要用 zip 覆盖 task_manager.py / export_*.py / app.js / render.js。
验收（必须真实执行并把完整输出写进日志）：cd backend && python -m pytest -q ；python -m compileall -q app tests ；git diff v4.9..v5.1-baseline --stat | grep -E "/v1|FRONTEND_V1|check.bat|DEMO_RESULT_PATH" 必须为空。
产出：feat/v6-baseline 分支 + tag v5.1-baseline + docs/codearts-log/M0-<日期>.md（五段：提示词原文 / 你的计划 / 改动文件清单 / 验收命令与输出 / 遗留问题）。
```

### M1 · 后端分层、持久化、枚举单一来源、SSE（3 天）

- **目标**：建立 §2.2 的后端骨架；所有状态落库；`catalog.py` 成为唯一枚举来源；新增 `/api/v1`，旧 `/api/*` 薄转发。
- **范围**：① `settings.py`（pydantic-settings）替换 `config.py`；② `domain/models.py` + `storage/`（SQLModel，SQLite WAL，`DATABASE_URL` 可切 Postgres）；③ `domain/catalog.py` + `GET /api/v1/catalog`，`demo_builder`/`demo_translate`/`intent`/`tools` 全部改为读 catalog；`prompts/intent.md` 等改为占位符渲染，**硬约束段落逐字保留**；④ `agents/` 网关（base / openai_compat / registry；`huaweicloud.py` 先留桩 + 配置项）；⑤ `domain/pipeline.py`：asyncio + 信号量 + 分段重试；SSE `events` 端点 + 旧轮询端点；⑥ `api/v1/*` 路由 + `compat.py`；⑦ `observability/`（structlog JSON、request id、`llm_call` 落库）；⑧ 测试：domain 单测 + api 测试 + catalog 漂移测试（渲染后的提示词枚举 == catalog）。
- **产出**：新目录结构；`docs/architecture.md` 初稿（分层图 + 依赖方向）；`docs/api/openapi.yaml`。
- **验收**：`pytest -q` 全绿（≥ 40 用例）；`docker compose up` 后创建任务 → `curl -N .../events` 收到事件 → `restart` 后 `GET /api/v1/tasks/{id}` 仍完整；旧 `/api/generate` + `/api/task/{id}` 回归通过。
- **码道提示词**：

```
你是本仓库的首席后端架构师。先完整阅读 REFACTOR_SPEC.md 的 §1.3、§1.5–§1.7、§2.2、§2.6–§2.9、§2.10 与 M1 说明。
目标：按 §2.2 的目录树重建后端：分层（api / domain / agents / storage / exporters / demo / observability）、持久化、枚举单一来源、SSE；旧 /api/* 通过 compat 转发且响应形状不变。
执行顺序（每完成一步先跑测试再进入下一步）：
1. settings.py（pydantic-settings）替换 config.py；保留 load_dotenv 行为；新增 DATABASE_URL、STORAGE_BACKEND、SECURITY_* 、WORKER_* 配置项与 .env.example 注释。
2. storage/：SQLModel 表按 §2.7 建 7 张表；默认 sqlite:///./data/sailcompass.db（WAL）；repository.py 定义协议，sqlite.py / postgres.py 实现；objects.py 本地实现（OBS 留桩）。
3. domain/catalog.py：把 intent.py 的 CATEGORIES/PLATFORMS/MARKETS/LANGUAGES 与 catalog.js 的分组信息合并为唯一来源（含 zh 标签、默认语言、平台分组、市场分组）；提供 render_prompt_enums()。demo_builder、demo_translate、intent 规整、tools 全部改为引用 catalog；删除各自的副本。prompts/intent.md、image.md 中的枚举列表改为 {{categories}} 等占位符并由 agents/prompts 加载时渲染；front-matter 加 version。硬约束段落逐字保留。
4. agents/：base.py 定义 Provider 协议与 LLMResult；openai_compat.py 迁移现有 _get_client/call_llm_messages/_get_vision_client/image_gen 调用；registry.py 按能力选 provider；huaweicloud.py 先实现与 openai_compat 相同接口的桩并读取 HUAWEICLOUD_* 配置。
5. domain/pipeline.py：把 main.py 的 _run_pipeline/_run_demo_pipeline 迁入；asyncio.gather 不用，固定顺序；每段失败记录 stage/error；支持 retry(from_stage)；LLM 调用经信号量限并发；每次调用写 llm_call。
6. api/v1/：按 §2.6 建路由；tasks/{id}/events 用 sse-starlette 或手写 StreamingResponse（心跳 15 s）；compat.py 把旧 /api/* 转发到同一 service 函数。
7. observability/：structlog JSON、X-Request-ID 中间件、密钥头掩码。
8. 测试：tests/unit（pipeline、catalog、compliance、revision）、tests/api（v1 + compat）、tests/unit/test_catalog_drift.py（渲染后的提示词枚举集合 == catalog）。
约束：不改 prompts 硬约束语义；不改演示模式规则解析 _demo_intent 的输出字段；旧接口响应形状不变；main.py 只保留装配。
验收（真实执行并记录）：cd backend && ruff check app tests && python -m pytest -q ；启动服务后 curl -N http://127.0.0.1:8000/api/v1/tasks/<id>/events 观察事件；docker compose restart app 后再次 GET /api/v1/tasks/<id> 返回完整结果。
产出：代码 + docs/architecture.md（分层图、依赖方向、数据流）+ docs/api/openapi.yaml + docs/codearts-log/M1-<日期>.md。
```

### M2 · 前端工程化脚手架、设计令牌、布局与路由（2 天）

- **目标**：Vue 3 + Vite + TS 工程；`tokens.css`；TopBar / SideNav / MobileMenu / ModeBadge；hash 路由表；API client；旧 `frontend/` 原样移到 `frontend-legacy/` 作为参照（M5 末删除）。
- **范围**：① 脚手架与依赖（vue、pinia、vue-router、tailwind 构建期、marked、dompurify、vitest、playwright）；② `types.ts` 由 `openapi.json` 生成（`openapi-typescript`）；③ `api/client.ts`（错误归一到 `ApiError{code,message}`、AbortController、`X-Request-ID`、`X-App-Key`）；④ `stores/catalog.ts` 从 `/api/v1/catalog` 加载；⑤ 布局骨架与断点（212 px 侧栏、<768 菜单）；⑥ `ModeBadge` 读 `/api/v1/health` 文字标明「演示模式 / 真实模型」；⑦ FastAPI 服务 `app/static`（dist），`Dockerfile` 多阶段构建。
- **产出**：可登录的空壳应用（各视图占位）；`docs/ui-tokens.md`。
- **验收**：`npm run lint && npm run test && npm run build` 全绿；`npm run build` 产物 gzip 后 JS < 250 KB（不含 marked）；1280/768/375 三宽度截图无横向滚动；Playwright 冒烟：打开首页 → 顶栏显示模式文字。
- **码道提示词**：

```
你是本仓库的前端架构师。先完整阅读 REFACTOR_SPEC.md 的 §1.4、§2.2、§2.3、§2.5、§2.6 与 M2 说明，并打开 docs/design/SailCompass-UI规范.pdf 的第 1、5、7 页。
目标：建立 frontend/ 的 Vue 3 + Vite + TypeScript 工程（把现有 frontend/ 整体移动到 frontend-legacy/ 作参照，不要删除）。
任务：
1. 初始化 Vite + Vue 3 + TS + Pinia + Vue Router（hash 模式）+ Tailwind（构建期，Vite 插件）+ marked + dompurify；配置 vitest、eslint、vue-tsc、playwright。
2. src/styles/tokens.css 逐字落实 §2.5.2 的令牌；base.css 做 resets 与字体栈；所有组件只能用令牌变量，不得写死色值/字号。
3. 路由表按 §2.5.1；views/ 先放占位组件；App.vue = TopBar + SideNav(≥1200px 固定 212px) + MobileMenu(<768px) + <router-view>。
4. src/api/client.ts：统一错误归一 {code,message}、AbortController、X-Request-ID、可选 X-App-Key（从 sessionStorage 读）；src/api/types.ts 用 openapi-typescript 从 docs/api/openapi.json 生成；endpoints/*.ts 一一对应 §2.6。
5. stores/catalog.ts 从 /api/v1/catalog 加载并缓存；stores/settings.ts 管理 provider 配置（托管模式下只读）。
6. components/layout/ModeBadge.vue：读 /api/v1/health，顶栏始终以文字显示「演示模式」或「真实模型」（演示模式黄底、真实模式绿底，均用令牌色）。
7. backend：main.py 服务 app/static（dist 目录），Dockerfile 改为 node:20 构建前端 → python:3.12-slim 运行的多阶段；docker-compose 挂 data/ 卷。
验收（真实执行并记录）：cd frontend && npm run lint && npm run test && npm run build ；用 playwright 在 1280/768/375 三宽度打开首页与 #/report，断言 document.scrollWidth <= innerWidth，并把三张截图存到 docs/screenshots/M2/。
产出：代码 + docs/ui-tokens.md + docs/codearts-log/M2-<日期>.md。
```

### M3 · 工作台核心流：三种填表 → 生成 → 审阅 → 合规处理 → 导出（3 天）

- **目标**：UI 规范 p2–p4 的主流程完整可用（演示模式与真实模式都通）。
- **范围**：① `ProductForm.vue`（7 项、产品名唯一必填、空值移焦、清空确认）+ `IntentFill.vue`（推断字段标记、缺失提示、咨询 → 「去自由问答」）+ `PhotoFill.vue`（识别进度、字段 diff、冲突先确认再覆盖）；② `StageProgress.vue`（固定顺序、当前段、失败段落与原因、已完成可查看、重试沿用资料）接 SSE，断线回退轮询；③ `ProductSummary.vue` 折叠摘要；`SectionTabs.vue` + 一行段落选择器（手机）；`MarkdownView.vue`（DOMPurify + 标题目录锚点）；④ `ComplianceTable.vue` / `ComplianceCard.vue`（六列/六字段、展开依据、「尚无可核实依据」、状态 PATCH 持久化、「还有 N 项 · 定位首项」）；⑤ `useComplianceGate.ts`：红黄待处理归零 → `ExportDialog.vue` 开放 Word/PDF/Markdown + 段落选择；页底导出区；⑥ 首页三种入口直接可点。
- **产出**：主流程可用；Playwright 主场景脚本。
- **验收**：E2E（演示模式）：填写 → 生成 → 四段依次出现 → 合规页红黄计数 N → 逐条改状态 → N=0 → 导出按钮启用 → 下载 .md/.docx/.pdf 各一次成功；未处理完直接请求导出 → 422；375 px 卡片布局截图；拍照填表冲突时出现确认且默认不覆盖。
- **码道提示词**：

```
你是本仓库的全栈工程师。先完整阅读 REFACTOR_SPEC.md 的 §2.5.3 第 2/3/4/5/6/9/10/11 条、§2.6、§2.7、附录 B 的 p2/p3/p4/p5 行，并对照 frontend-legacy/ 中 app.js、render.js、image.js、intent.js、catalog.js 的现有交互细节（它们是产品行为的参照）。
目标：实现工作台核心流（视图 Workbench.vue / Report.vue 及其子组件），行为逐条满足 UI 规范 p2–p4。
任务：
1. ProductForm.vue：产品名（必填）、卖点、参数、类目（21 项，含「帮我推荐」）、平台、市场、目标语言（多选，最多 3）；空值时「请填写产品名」并移焦；「清空资料」前 Modal 确认。
2. IntentFill.vue：POST /api/v1/intent/parse；只写非空字段；推断字段显示「🤖 已按语义推断」；缺失字段提示；intent=consult 时显示「去自由问答」按钮。
3. PhotoFill.vue：上传 → 进度态 → 结果与当前表单做 diff，列出将覆盖的字段（旧值/新值），默认不勾选，用户确认后才写入；字段旁保留「AI 推测，请确认」黄标，用户改动后摘除。
4. StageProgress.vue + composables/useTaskStream.ts：优先 EventSource /api/v1/tasks/{id}/events，onerror 自动降级为 1.5s 轮询 GET /api/v1/tasks/{id}；切页 AbortController 取消；四段固定顺序渲染「等待/生成中/已完成/失败」；失败显示段落与原因，「重试」POST /retry 沿用资料；就绪后 ProductSummary 折叠。
5. SectionTabs.vue（桌面进度条 + 标签）/ 手机一行段落选择器；MarkdownView.vue：marked + DOMPurify，提取 h2/h3 生成小型目录与锚点；切换段落保留 ChatPanel 草稿（store 内存）。
6. ComplianceTable.vue（容器 ≥860px）/ ComplianceCard.vue（更窄，含 375px）：六字段；「查看依据」展开原文，basis 为空显示「尚无可核实依据」；状态 select 变更即 PATCH /api/v1/tasks/{id}/compliance/{row_key}；顶部「还有 N 项红黄风险待处理 · 定位首项」，点击 scrollIntoView 第一条未处理并 focus 其状态控件。
7. useComplianceGate.ts + ExportDialog.vue + 页底导出区：N=0 时开放 Word/PDF/Markdown 与段落/版本选择（版本列表来自 /revisions）；N>0 时按钮禁用并在同屏保留原因文字；导出 POST /api/v1/tasks/{id}/export；422 时 toast 显示后端 message。
8. Home.vue：一句任务说明 + 三种填表入口卡（手动 / 一句话 / 拍照）+ 四步预告；下方自由问答 / 翻译 / 生图 / 使用帮助入口；「继续上次结果」读 GET /api/v1/tasks?limit=1。
验收（真实执行并记录）：cd frontend && npm run lint && npm run test && npm run build && npx playwright test ；主场景脚本 docs/e2e/demo-flow.spec.ts 在 1280 与 375 两宽度通过，截图存 docs/screenshots/M3/；手工 curl 未处理完的导出请求返回 422 COMPLIANCE_PENDING。
产出：代码 + E2E 脚本 + docs/codearts-log/M3-<日期>.md。
```

### M4 · 追问、改写、版本历史、重算与待复核（2 天）

- **目标**：UI 规范 p3「阅读与追问 / 改写、重跑和版本」完整落地。
- **范围**：`ChatPanel.vue`（追问本段；Enter 发送；手机键盘弹出仍可见输入与发送）；`RevisionHistory.vue`（≤20、预览、回退、导出、删除前确认）；改写成功替换内容 + 后续段「待复核」徽标 + 「重新质检」；「上架文案（商品详情页内容）」首次显示与术语可展开行（glossary 与指引页共用）；合规重跑按 `row_key` 保留状态。
- **验收**：E2E：改写 listing → quality 出现「待复核」→ 重新质检 → 徽标消失；生成 21 次改写 → 第 21 次提示达上限；删除版本弹确认；回退后导出内容为回退版本。
- **码道提示词**：

```
你是本仓库的全栈工程师。先完整阅读 REFACTOR_SPEC.md 的 §2.5.3 第 7/8/10 条、§2.6（PATCH sections、revisions、quality/recheck、chat、compliance/recheck）、§2.7，并参照 frontend-legacy/app.js 的 reviseSection / recheckQuality / revision 系列函数。
目标：实现 ChatPanel、RevisionHistory、改写/重算/待复核、合规重跑状态保留。
任务：
1. ChatPanel.vue：每段独立草稿与历史（store），POST /chat；消息气泡用 MarkdownView 渲染；手机端输入框聚焦时折叠底部固定导出区（视觉视口 API），键盘弹出后输入框与发送按钮可见；失败可重试。
2. RevisionHistory.vue：读 /revisions；列表按时间；「预览」只读替换当前视图并标注；「回退」POST /restore（旧版自动入历史）；「导出本版」走 ExportDialog 预选版本；「删除」先 Modal 确认再 DELETE；达到 20 条时禁用改写按钮并提示先删除。
3. 改写：PATCH /api/v1/tasks/{id}/sections/{section}；成功后替换当前内容；若后续段已生成，给它们打「待复核」徽标（task.needs_review），提供「重新质检」按钮 → POST /quality/recheck，成功后清除 quality 的徽标；insight/listing 改写时后端已自动重算质检并在响应里返回 quality，前端同步刷新。
4. 文案：listing 标签首次显示「上架文案（商品详情页内容）」；术语（Listing/五点描述/站点/平台/红黄绿/需人工核实/处理状态…）用可展开行，数据源与 Help 页共用 src/data/glossary.ts（从 frontend-legacy/glossary.js 迁移，文案不改）。
5. 合规重跑：POST /compliance/recheck；后端按 row_key 保留可对应状态，新增/变化的行回「待处理」；前端提示「新增 N 项需处理」。
6. 后端：若 M1 未实现 needs_review 与 restore 端点，本里程碑补齐并写测试。
验收（真实执行并记录）：npm run lint && npm run test && npx playwright test tests/e2e/revision.spec.ts（覆盖：改写→待复核→重算→徽标消失；21 次上限；删除确认；回退后导出内容）；cd backend && pytest -q。
产出：代码 + docs/codearts-log/M4-<日期>.md。
```

### M5 · 辅助视图：问答 / 翻译 / 生图 / 帮助 / 介绍 / 设置（2 天）

- **目标**：UI 规范 p6 六个辅助页面全部按规范落地，空态/进行中/成功/失败四态齐备。
- **范围**：`Ask.vue`（四类示例、保留原问题、重试、咨询→生成分流沿用 intent）、`Translate.vue`（桌面并排、32 种语言、右侧切换译文语言、中文对照、复制）、`ImageStudio.vue`（左侧参数右侧图集，历史图改读 `/api/v1/images` 落库）、`Help.vue`（三步上手 + 可展开术语表）、`About.vue`（一句话定位 + 四段箭头 + 风险卡）、`Settings.vue`（三块配置、密钥遮蔽、检测中/成功/失败、托管模式只读）。完成后删除 `frontend-legacy/` 与 `api/v1/compat.py` 之外的所有旧前端引用（compat 保留到 v6.1）。
- **验收**：E2E：问答示例点击→发送→回答渲染；翻译选 3 种语言→结果三节带中文对照；生图演示模式出图并进入图集；设置页测试连通显示延迟；375 px 单列。
- **码道提示词**：

```
你是本仓库的前端工程师。先完整阅读 REFACTOR_SPEC.md 的 §2.5.3 第 12/13 条、§2.6、附录 B 的 p6 行，并参照 frontend-legacy/ 的 ask.js、translate.js、scene_image.js、help.js、settings.js、demo.js。
目标：实现 Ask / Translate / ImageStudio / Help / About / Settings 六个视图。
任务：
1. Ask.vue：标题 → 对话记录 → 输入框；示例按钮四类（认证 / 平台 / 物流 / 选品）；发送先显示用户气泡与思考态；先调 /intent/parse 判 generate/consult，generate 则预填并跳 #/report 自动生成（沿用 sessionStorage 预填机制，放在 store 实现）；失败显示重试；离开页面清空历史的行为保留。
2. Translate.vue：桌面左右并排（左：材料类型/原文/术语/语言多选 ≤3；右：译文语言切换 + 译文 + 中文对照 + 复制）；手机单列先操作后结果。
3. ImageStudio.vue：左侧产品名/输出类型/张数 1–6/场景 户外·家居·礼品/描述/参考图；右侧生成中占位 + 当前图 + 图集（勾选批量保存/删除，上限 60）；历史改从 GET /api/v1/images?limit=60 读取（后端 image_asset 落库，M1 已建表则本里程碑补路由）；AI 生成角标保留。
4. Help.vue：三步上手（填写资料 → 审阅并处理风险 → 导出）+ 可展开术语表（与 M4 的 glossary.ts 同源）。
5. About.vue：一句话定位 → 四段箭头（洞察→文案→合规→质检）→ 风险卡说明人工确认 → 底部返回工作台。
6. Settings.vue：文本/识图/生图三块，各含地址、密钥（password 可显隐）、模型、测试连通（检测中/成功/失败，失败保留输入）；SECURITY_ALLOW_BROWSER_LLM_CONFIG=false（托管模式）时整页只读并说明「模型由服务端统一配置」；演示/正常切换按钮行为沿用 demo.js 但改为 store + 显式 reload 提示。
7. 全部视图实现 EmptyState / Loading / Success / Error 四态组件（components/common）。
8. 完成后删除 frontend-legacy/ 目录与所有引用；保留 api/v1/compat.py。
验收（真实执行并记录）：npm run lint && npm run test && npm run build && npx playwright test tests/e2e/tools.spec.ts（问答 / 翻译 / 生图演示 / 设置）；375px 截图存 docs/screenshots/M5/。
产出：代码 + docs/codearts-log/M5-<日期>.md。
```

### M6 · 华为云接入、部署、安全与可观测（2 天）

- **目标**：G8/G10 达成；一条命令部署；答辩现场可稳定运行。
- **范围**：① `agents/huaweicloud.py` 按**官方文档**实现（若为 OpenAI 兼容端点则复用 openai_compat 并只做配置预设）；设置页与 `.env.example` 增加华为云预设；② `deploy/huaweicloud.md`：ECS（docker compose）或 CCE（镜像）、ELB + HTTPS、RDS for PostgreSQL、OBS（`STORAGE_BACKEND=obs`）、AOM/LTS 接入；③ 安全：CORS 白名单、App-Key、限流、上传魔数校验、SSRF 白名单；④ `/api/v1/metrics`；⑤ Dockerfile 最终版（多阶段、非 root、healthcheck、fonts-noto-cjk）；⑥ 压测：`locust` 或简单脚本 10 并发任务，记录 P95。
- **验收**：`SECURITY_APP_KEY=xxx` 下无 `X-App-Key` 的 POST → 401；超限流 → 429；伪造 MIME → 400；`STORAGE_BACKEND=obs` 配置后生图落 OBS；华为云 provider 配置后 `/api/v1/health` 显示 provider=huaweicloud 且四段可跑；`docker compose up -d --build` 一条命令起服务；10 并发任务全部 done，记录耗时。
- **码道提示词**：

```
你是本仓库的 DevOps 兼后端工程师。先完整阅读 REFACTOR_SPEC.md 的 §2.4、§2.8、§2.9、§2.10 与 M6 说明。
目标：完成华为云 provider 接入、安全加固、部署脚本与可观测，写 deploy/huaweicloud.md。
任务：
1. agents/huaweicloud.py：阅读官方文档后在代码注释里写明依据（接口地址、鉴权方式、模型名来源）；若华为云 ModelArts Studio/盘古提供 OpenAI 兼容协议，则以 openai_compat 复用实现，仅新增 provider 预设与配置项 HUAWEICLOUD_BASE_URL/KEY/MODEL(_VISION/_IMAGE)；.env.example 与 Settings 预设同步加入「华为云」。
2. 安全：SECURITY_CORS_ORIGINS 白名单；SECURITY_APP_KEY 中间件（写接口校验 X-App-Key）；按 IP 限流中间件（LLM 接口 10/min，其余 120/min）；上传魔数校验；生成图下载仅 https + LLM_IMAGE_HOST_ALLOWLIST + 20MB 上限。为每项写 tests/security/ 用例。
3. storage/objects.py 实现 OBS（缺少凭据时自动回落本地并打日志）；image_asset.storage 记录 backend。
4. observability：/api/v1/metrics（Prometheus 文本：请求数、LLM 调用数与耗时直方图、任务状态计数）；日志 JSON 输出示例写进文档。
5. deploy/Dockerfile：node:20 构建前端 → python:3.12-slim 运行；apt 安装 fonts-noto-cjk；非 root；HEALTHCHECK curl /api/v1/health。docker-compose.yml 增加 postgres 可选 profile。
6. deploy/huaweicloud.md：ECS（docker compose）与 CCE 两条路径、ELB+HTTPS、RDS/GaussDB 连接串、OBS 桶与凭据、AOM/LTS 采集、CodeArts Pipeline→SWR→Deploy 的步骤；每步可复制命令。
7. 压测：写 scripts/loadtest.py（10 并发任务，演示模式 + 真实模式各一次），把结果表写进 docs/architecture.md「性能」小节。
验收（真实执行并记录）：cd backend && ruff check app tests && pytest -q ；docker compose up -d --build 后 curl https/http 域名 /api/v1/health 返回 ok 且 mode 正确；安全用例全部通过；压测输出贴进日志。
产出：代码 + deploy/* + docs/codearts-log/M6-<日期>.md。
```

### M7 · 质量门禁、a11y、文档与作品包（2 天）

- **目标**：G5/G9/G11 达成；产出可直接提交的作品包。
- **范围**：① 全量测试补齐到目标数；② a11y：toast `aria-live="polite"`、Modal 焦点陷阱 + ESC、焦点环按令牌、对比度抽检；③ `README.md` 重写（环境依赖、一键安装 `scripts/setup.*`、部署步骤、开源组件清单与许可证、码道应用总结）；④ `docs/architecture.md` 定稿；⑤ UI 规范逐条走查（附录 B）并截图归档；⑥ 作品包组装脚本 `scripts/pack_submission.ps1|sh` 输出五目录；⑦ 演示视频脚本（≤3 分钟）与答辩 PPT 大纲。
- **验收**：CI 全绿截图；附录 D 全部勾选；`scripts/pack_submission.*` 产出 `出海罗盘+信风队+v6.0+联系方式.zip`，解压后五目录齐全，按 `readme/` 在干净机器 10 分钟内跑起演示模式。
- **码道提示词**：

```
你是本仓库的发布工程师。先完整阅读 REFACTOR_SPEC.md 的 §5、附录 B、附录 D 与 M7 说明。
目标：把工程收口到可提交状态。
任务：
1. 补齐测试到 §2.10 目标（后端 ≥70、前端 ≥20、E2E 4 条、安全 ≥5），删除跳过标记，不得为过测试而改断言。
2. a11y：Toast 加 role=status aria-live=polite；Modal 焦点陷阱 + ESC 关闭 + 关闭后焦点归还；所有可聚焦元素使用 --focus-ring；用 axe-core 跑一遍 Playwright，严重问题清零。
3. README.md 重写为 readme/ 内容：① 环境依赖（Python 3.12、Node 20、可选 Docker）② 一键安装（scripts/setup.ps1 与 setup.sh：建 venv、装依赖、npm ci、构建）③ 部署运行（本地 / Docker / 华为云三节）④ 开源组件清单（名称、版本、许可证、用途）⑤ 码道在项目开发中的应用总结（按 M0–M7 引用 docs/codearts-log）。
4. docs/architecture.md 定稿：背景与目标、业务流程、分层架构图（Mermaid）、数据模型 ER（Mermaid）、LLM 网关与提示词治理、安全、部署拓扑、性能数据、已知限制。
5. 附录 B 逐条走查：每行给出「实现位置（组件名）+ 截图路径」，未达标项列成 TODO 清单交队长。
6. scripts/pack_submission.ps1 与 .sh：按 §5 组装 ppt/ project/ video/ codearts_proof/ readme/，命名「作品名称+队伍名称+版本号+联系方式.zip」；codearts_proof/ 汇总 docs/codearts-log/*.md 并预留 screenshots/ 目录。
7. 写 docs/demo-script.md：3 分钟演示脚本（分镜、旁白、预期画面）与答辩 PPT 大纲（场景分析 / 方案设计 / 核心功能 / 码道应用成果 / 创新亮点 / 落地规划）。
验收（真实执行并记录）：CI 全链路命令本地跑通并截图；npx playwright test 全绿；在全新目录按 README 从零跑起演示模式并完成一次四段生成与导出，记录耗时。
产出：代码 + README + docs/* + scripts/* + docs/codearts-log/M7-<日期>.md。
```

---

## 4. 红线与约束

| # | 红线 | 原因 |
| --- | --- | --- |
| R1 | **不删演示模式**，且演示模式必须覆盖 40 个市场、21 个品类、13 个平台、32 种语言 | 现场网络/密钥不可控时的保底；也是 B-P0-1 的修复口径 |
| R2 | **不改 9 个提示词的硬约束语义**（禁止编造数字/型号/认证、合规暗示词、绝对化用语、纯 JSON 输出、条数与字数上限）；只允许改枚举为占位符、加 front-matter | 合规体检是产品可信度的根基，答辩必被追问 |
| R3 | **AI 生成内容必须标识**（页面徽标、导出页脚「本报告由 AI 生成，仅供参考」、生图角标） | 产品承诺「AI 只给建议，不自动发布」 |
| R4 | 不把需要 GPU、付费或外网强依赖的组件做成必选；华为云 provider 是「可切换」而非「唯一」 | 评审现场环境不可控 |
| R5 | 不用运行时 JIT 方案（Tailwind 运行时、CDN 脚本）；所有第三方库进构建 | 性能与工程质量 |
| R6 | 不在日志、错误响应、导出文件中泄露密钥；浏览器配置传密钥必须受 `SECURITY_ALLOW_BROWSER_LLM_CONFIG` 控制 | 安全 |
| R7 | 不为让测试变绿而删改断言；既有失败标「既有失败」并说明 | 工程纪律 |
| R8 | 保留中文界面与「跨境小白也能懂」的文案风格；术语解释与指引页同源 | 产品定位（UI 规范 p1「文案用操作动词」） |
| R9 | 码道每个里程碑必须产出 `docs/codearts-log/M{n}-*.md`，日志中的验收输出必须真实 | 对应评分「使用证明材料的完整性与真实性」 |

---

## 5. 作品包与答辩材料映射

大赛要求 zip 内固定五目录（命名：作品名称 + 队伍名称 + 版本号 + 联系方式）。**仓库里已经有三个目录的 v4.9 版本**（`ppt/出海罗盘_答辩PPT_v2_4.9.pptx` 793 KB、`readme/出海罗盘SailCompass_作品说明文档_4.9.pdf` 383 KB、`codearts_proof/` 6 个子目录 56 张截图：01需求设计 / 02编码与重构 / 03排错 / 04功能排查 / 05用户反馈 / v2.0四agent），v6.0 是在其上增量，不是从零。本任务书的产出如何进入每个目录：

| 目录 | 内容要求（官网） | 来源 | 负责人 |
| --- | --- | --- | --- |
| `ppt/` | 作品整体介绍 PPT 或 PDF：场景背景、功能架构、核心亮点、码道应用说明 | 在仓库 `ppt/…v2_4.9.pptx` 基础上出 v6 版：M7 `docs/demo-script.md` 的答辩 PPT 大纲 + `docs/architecture.md` 架构图 + M0–M7 日志统计（对话数、生成/重构/排错各多少次） | 队长 |
| `project/` | 作品 Demo，可演示完整功能 | 打包脚本从仓库根拷贝代码（去掉 `.venv`、`node_modules`、`data/*.db`、`frontend/generated/*`）+ `README.md` + 一键安装脚本 + 在线演示地址；**代码不要搬进 `project/` 子目录**，否则启动脚本路径失效 | 后端 |
| `video/` | 功能演示视频 ≤3 分钟 | 按 `docs/demo-script.md` 录制：首页三种填法 → 生成进度 → 四段审阅 → 合规处理到归零 → 导出 → 追问/改写/版本 → 翻译/生图 | 前端 |
| `codearts_proof/` | AI 交互对话与 Prompt 截图；代码生成/重构/排错过程记录 | 保留现有 6 个子目录（省赛证据），新增 `06-v6重构/` 子目录放 M0–M7 的会话截图与 `docs/codearts-log/*.md` 导出 | 全员 |
| `readme/` | 环境依赖与一键安装脚本；部署运行步骤；开源组件说明；码道应用总结 | M7 重写的 `README.md` + `scripts/setup.*` + `deploy/`，并导出 v6.0 PDF 替换 `…4.9.pdf` | 队长 |

**答辩叙事建议（对应「专业贴合与创新 25 分」）**：① 问题：东莞中小工厂出海， Listing/合规/翻译靠人肉，红项没人盯；② 方案：四角色互相制约 + 红黄项必须逐条表态才能导出（可行动的合规）+ 全链路调用痕迹（可核验的 AI）；③ 工程：规范驱动 + 码道全流程，8 个里程碑 8 次提交可追溯；④ 华为云：模型可切 MaaS/盘古、数据 RDS、图片 OBS、流水线 CodeArts；⑤ 落地：演示模式零配置、375 px 可用、Docker 一键部署。

---

## 6. 风险登记

| # | 风险 | 影响 | 应对 |
| --- | --- | --- | --- |
| K1 | 距国赛时间短（官网：区域赛 11-30～12-04，全国总决赛 12 月） | 功能做不完 | 里程碑按 M0→M3 优先（主流程 + 合规门槛是评分大头）；M4/M5 可并行；M6 华为云接入最小化（provider 预设 + 部署文档） |
| K2 | 华为云模型接口协议/模型名与预期不同 | M6 延误 | 网关已抽象 Provider；先以 OpenAI 兼容端点接入，不适配再写 `huaweicloud.py`；接入时以官方文档为准 |
| K3 | 持久化引入后演示模式速度变慢 | 现场体验 | SQLite WAL + 批量写；演示段 `sleep 0.6s` 保留，落库在段内完成 |
| K4 | 码道生成的前端与 UI 规范有偏差 | 功能完备分 | 每里程碑队长按附录 B 走查 10 分钟；偏差写进下一里程碑提示词「补充要求」 |
| K5 | 公网演示被刷密钥 | 费用/事故 | M6 的 App-Key + 限流 + HTTPS 为上线前置条件；演示日临时收紧 CORS |
| K6 | 队名/联系方式等元数据散落 | 交付规范 | 集中到 `app/settings.py`（`TEAM_NAME`、`APP_VERSION`）与 `scripts/pack_submission.*`，导出页脚读配置 |
| K7 | 两条基线分叉（仓库 v4.9 vs zip v5.0）：整合遗漏增量，或把 zip 的回退项（/v1 /v2、旧版历史 UI）带回 | 功能 / 工程 | M0 第 0 步严格按 §0.5 清单；验收用 `git diff v4.9..v5.1-baseline --stat` 排查禁带项；golden 测试覆盖 40 市场 + 「帮我推荐」 |

---

## 附录 A 枚举字典（单一事实来源）

重构后由 `backend/app/domain/catalog.py` 唯一定义，前端经 `GET /api/v1/catalog` 获取，提示词经占位符渲染。**以下为 v5.0 中「最多副本」的口径，M1 以此为准，禁止再在别处手写。**

- **品类（21）**：3C电子、家居生活、家具家居、户外运动、户外用品、美妆个护、母婴玩具、医疗器械、宠物用品、服饰鞋包、服装鞋帽、皮具箱包、食品饮料、汽车用品、汽车配件、五金工具、办公文具、珠宝饰品、运动健身、园艺工具、其他。
- **平台（13）**：Amazon、TikTok Shop、Shopee、Temu、AliExpress、eBay、Walmart、Lazada、Mercado Libre、Rakuten、Coupang、独立站、其他。分组：主流平台 / 区域平台 / 自建渠道 / 其他。
- **市场（40）**：美国、加拿大、墨西哥、英国、德国、法国、意大利、西班牙、荷兰、波兰、瑞典、俄罗斯、乌克兰、日本、韩国、新加坡、马来西亚、泰国、越南、菲律宾、印度尼西亚、澳大利亚、新西兰、印度、巴基斯坦、孟加拉国、沙特阿拉伯、阿联酋、以色列、土耳其、巴西、智利、哥伦比亚、秘鲁、阿根廷、南非、尼日利亚、埃及、摩洛哥、全球市场。分组：北美 / 欧洲 / 亚太 / 中东 / 拉美 / 非洲 / 其他。
- **语言（32）**：English、Español、Deutsch、Français、Italiano、Português、日本語、한국어、العربية、ไทย、Tiếng Việt、Bahasa Indonesia、Bahasa Melayu、Türkçe、Nederlands、Polski、Русский、Українська、Čeština、Română、Magyar、Ελληνικά、עברית、हिन्दी、বাংলা、اردو、فارسی、Kiswahili、Svenska、Dansk、Norsk、Suomi（中文名见 `catalog.js` 的 `zh` 字段）。
- **市场默认语言**（意图推断用）：见 `intent.py` 的 `_MARKET_DEFAULT_LANG`，迁入 catalog 的 `Market.default_language`。
- **生图场景**：outdoor / home / gift；**输出类型**：main / detail / detail_square / scene / other。
- **合规状态**：待处理 / 已整改 / 不适用 / 已确认；**风险等级**：红 / 黄 / 绿；**需人工核实**：是 / 否。

## 附录 B UI 规范 7 页要点逐条落地表

> 队长走查用：每行填「实现位置 / 截图路径 / 状态」。

| 页 | 规范要点 | 落地位置（v6.0） | 状态 |
| --- | --- | --- | --- |
| p1 | 信息架构：首页 / 出海工作台 / 报告详情 `#/report/{task_id}` / 独立工具 / 支持入口 | `router/index.ts` §2.5.1 | ☐ |
| p1 | 旧界面优先改三处：入口更短（三种填表直接可点）；按任务阶段组织（填写→生成→审阅）；红黄风险可行动（待处理数、逐条状态、定位首项） | Home.vue / Workbench.vue→Report.vue / ComplianceTable.vue | ☐ |
| p2 | 顶栏固定显示运行模式；桌面左侧主导航 | TopBar.vue + ModeBadge.vue + SideNav.vue | ☐ |
| p2 | 三种填表方式共用一份表单，保留已填内容 | ProductForm.vue（单一表单组件，三种入口只改变「怎么填」） | ☐ |
| p2 | 一句话填表：标记推断字段与缺失资料；识别为咨询提供「去自由问答」 | IntentFill.vue | ☐ |
| p2 | 拍照填表：显示识别进度并回填；与已填值冲突时先确认再覆盖 | PhotoFill.vue（diff 确认） | ☐ |
| p2 | 7 项字段，产品名唯一必填；为空「请填写产品名」并移焦；类目 21 项；语言可多选；清空前确认 | ProductForm.vue | ☐ |
| p3 | 生成固定顺序；「正在准备」→ 当前段 → 逐段更新；失败标出段落与原因；已完成可查看；重试沿用原资料 | StageProgress.vue + `/retry` | ☐ |
| p3 | 就绪后产品资料折叠为摘要；顶部可展开摘要 → 进度条 + 四段标签 → 当前结果 | ProductSummary.vue + SectionTabs.vue | ☐ |
| p3 | 结果末尾「追问本段」；导出按钮与可导出条件在页底 | ChatPanel.vue + ExportDialog.vue | ☐ |
| p3 | 长报告标题目录与锚点；切换段落保留各段草稿 | MarkdownView.vue + store | ☐ |
| p3 | 改写成功替换内容；后续段「待复核」可打开并重新质检；版本历史 ≤20，预览/回退/导出；删除前确认 | RevisionHistory.vue + `needs_review` | ☐ |
| p3 | 首次显示「上架文案（商品详情页内容）」；术语说明放旁边可展开行 | SectionTabs.vue 文案 + glossary.ts | ☐ |
| p4 | 合规六列同行；每项可展开原依据；缺少来源「尚无可核实依据」 | ComplianceTable.vue（`source_ok`） | ☐ |
| p4 | 红黄从「待处理」改为其他状态后计为已处理；风险等级与处理状态独立显示 | `compliance_row.status` | ☐ |
| p4 | 「定位首项」滚动到第一条未处理并聚焦状态控件 | ComplianceTable.vue | ☐ |
| p4 | 红黄待处理归零后开放 Word/PDF/Markdown 与段落选择；各入口按拟导出版本检查 | useComplianceGate.ts + 后端 422 | ☐ |
| p4 | 合规重跑：新增/变化风险回「待处理」；状态仅在可靠对应（row_key）时保留 | `/compliance/recheck` | ☐ |
| p5 | 375 px：六列变一张卡；风险先展示再展开依据；只需纵向滚动 | ComplianceCard.vue | ☐ |
| p5 | <768 px 侧栏收进菜单；报告页四段换一行段落选择器；生成期间纵向四步进度 | MobileMenu.vue + SectionTabs.vue | ☐ |
| p5 | 底部导出区留安全区；输入框聚焦时折叠固定导出区；键盘展开后仍能发送 | Report.vue + ChatPanel.vue（visualViewport） | ☐ |
| p5 | 375 px：正文 ≥15 px、页面内边距 16、卡片内距 12–16、触控 ≥44×44 | tokens.css 断点覆盖 | ☐ |
| p5 | ≥1200 px 侧栏 212 px；768–1199 收起侧栏；合规区 ≥860 px 六列表否则卡片 | layout + `@container` 查询 | ☐ |
| p6 | 自由问答：标题→记录→输入；认证/平台/物流/选品四类示例；失败可重试 | Ask.vue | ☐ |
| p6 | 多语翻译：桌面并排；32 种语言；右侧切换译文语言；中文对照与复制 | Translate.vue | ☐ |
| p6 | 智能生图：左侧产品名/场景/用途/参考图；右侧生成中占位及图集；场景三种；用途三类 | ImageStudio.vue | ☐ |
| p6 | 使用帮助：三步上手 + 可展开术语表（与工作台同文案） | Help.vue + glossary.ts | ☐ |
| p6 | 罗盘介绍：一句话定位 + 四段箭头 + 风险卡 + 底部返回工作台 | About.vue | ☐ |
| p6 | 设置：文本/识图/生图三块；密钥遮蔽；检测中/成功/失败；失败保留修改内容 | Settings.vue | ☐ |
| p6 | 顶栏始终文字标明「演示模式」或「真实模型」；每个工具保留空态/进行中/成功/失败；出错说明原因并可重试 | ModeBadge.vue + common 四态组件 | ☐ |
| p7 | 颜色令牌 12 项（见 §2.5.2） | tokens.css | ☐ |
| p7 | 字体系统苹方/微软雅黑；桌面 28/38、20/28、14/22；手机 24/32、18/26、15/24 | tokens.css | ☐ |
| p7 | 间距 4/8/12/16/24/32；圆角 8–10；按钮与输入高 44；主按钮 hover #1C47AC；焦点外描边 2px + 2px 间隔 | tokens.css + Button.vue/Field.vue | ☐ |
| p7 | 禁用时同屏保留原因；风险徽标颜色 + 文字；主要文字对比度 4.5:1 | ExportDialog.vue 禁用原因 / Tag.vue / axe 检查 | ☐ |
| p7 | 验收：录入 7 项、产品名必填、回填可检查、进度逐段可见；桌面六列表/手机六字段卡；红黄处理完才可导出；375 px 可纵向操作；键盘弹出仍能发送；焦点与运行模式清晰；沿用 hash 路由与现有接口；联调核对人工状态、回退版本与实际导出内容 | E2E + 附录 D | ☐ |

## 附录 C 本地存储键与请求头清单

**v5.0 现状**

| 类型 | 键 | 用途 | 位置 |
| --- | --- | --- | --- |
| localStorage | `sailcompass_llm_config` | 服务商/base_url/api_key/三类模型 | `settings.js:227`、`demo.js` 读取 |
| localStorage | `sailcompass_force_demo` | 强制演示 `1` | `demo.js:136` |
| localStorage | `sailcompass_demo_banner_dismissed` | 关闭演示提示条 | `demo.js` |
| localStorage | `guide_dismissed` | 关闭新手引导条 | `help.js` |
| sessionStorage | `sailcompass_prefill` | 一句话填表预填 | `intent.js:192` |
| 请求头 | `X-Force-Mode: demo` | 强制演示 | `demo.js:25` 注入 |
| 请求头 | `X-LLM-Base-Url` `X-LLM-Key` `X-LLM-Model` `X-Vision-Model` `X-Image-Model` | 请求级模型配置 | `llm_config.py:22-26` |
| 响应头 | `Content-Disposition: attachment; filename*=UTF-8''…` | 导出文件名 | `export_docx.py` / `export_pdf.py` |

**v6.0 变化**：模型配置迁移到「托管模式优先」（服务端 `.env`）；浏览器配置仅在 `SECURITY_ALLOW_BROWSER_LLM_CONFIG=true` 时可用；新增 `X-App-Key`（写接口）、`X-Request-ID`（全链路）；localStorage 键统一前缀 `sailcompass.v6.*` 并集中在 `utils/storage.ts`。

## 附录 D 验收总清单

**D-1 工程门禁（CI 必绿）**

- ☐ `cd backend && ruff check app tests && python -m pytest -q`（≥ 70 用例，0 失败 0 跳过）
- ☐ `cd frontend && npm run lint && npm run test && npm run build`（vue-tsc 无错；vitest ≥ 20）
- ☐ `npx playwright test`（1280/375 两宽度，4 条主场景）
- ☐ `docker compose up -d --build` 后 `/api/v1/health` ok；重启后任务仍可读
- ☐ 产物体积：前端 JS（gzip）< 250 KB（不含 marked）

**D-2 演示模式 E2E（国赛现场脚本）**

- ☐ 首页 → 「拍照填表」上传 `demo_images/home.png` → 出现 diff 确认 → 确认后表单回填且字段带「AI 推测」黄标
- ☐ 一句话「我要卖不锈钢保温杯到俄罗斯 Amazon」→ 类目/平台/市场/语言自动填、推断字段有标记 → 自动生成（含曾崩溃的「俄罗斯」）
- ☐ 四段依次完成，SSE 推送；中途刷新页面 → `#/report/{id}` 恢复
- ☐ 合规页「还有 N 项」→ 定位首项 → 逐条改状态 → N=0 → 导出启用；改回一条「待处理」→ 导出禁用并显示原因
- ☐ 导出 .docx / .pdf / .md 各一次成功，docx 页脚含 AI 声明
- ☐ 改写 listing → quality 出现「待复核」→ 重新质检 → 消失；版本历史可预览/回退/删除（删除有确认）
- ☐ 翻译页选 English/Deutsch/日本語 → 三节译文带中文对照；生图页演示模式出图进入图集
- ☐ 375 px：合规为六字段卡、底部导出区可点、键盘弹出后仍能发送追问

**D-3 安全用例**

- ☐ 无 `X-App-Key` 的 POST → 401；错误 `X-App-Key` → 401
- ☐ 1 分钟内第 11 次 `/api/v1/ask` → 429
- ☐ 上传改名为 .png 的文本文件 → 400
- ☐ 生图返回非白名单主机 URL → 不下载，返回 error 而非崩溃
- ☐ 响应与日志中不含明文密钥（grep `sk-` 为空）

**D-4 交付物**

- ☐ `README.md` 五节齐全；全新目录按 README 10 分钟内跑起演示模式
- ☐ `docs/architecture.md` 含分层图、ER 图、部署拓扑、性能数据
- ☐ `docs/codearts-log/M0..M7` 八份日志，每份含真实验收输出
- ☐ `scripts/pack_submission.*` 产出五目录 zip，命名合规
- ☐ 附录 B 全部 ☐ 变 ☑ 或列出 TODO

## 附录 E 参考资料

1. 华为云码道 CodeArts 代码智能体产品说明（产品形态：IDE / 插件 / CLI / 桌面端 / 网页端；能力：项目级代码生成、Codebase 索引、规范驱动开发等）：https://support.huaweicloud.com/productdesc-codeartsagent/codeartsagent_pd_0001.html ；产品页：https://codearts.huaweicloud.com/
2. 2026 华为开发者大赛·智能体创新赛（赛程：区域赛 2026-11-30～12-04 线上答辩；12-05 公布晋级；全国总决赛 2026 年 12 月；评分：功能完备度 30 / 码道深度使用 25 / 专业贴合与创新 25 / 技术架构与工程质量 15 / 交付规范性 5；作品包五目录）：https://developer.huaweicloud.com/competition/information/1300000353/introduction （各赛区页面以官网为准）
3. 项目仓库：https://github.com/Planeer-starry/sailcompass （`main` @ `db2b444`，tag `v4.9`，2026-11-26；已含 `codearts_proof/`、`ppt/`、`readme/`）；`SailCompass-web-v5.0.zip` 为 2026-11-27 未推送的增量，整合规则见 §0.5
4. 项目内文档：`README.md`（仓库与 zip 各一版）、`docs/design/SailCompass-UI规范.pdf`（7 页）
4. 开源组件许可证核对清单（M7 填写）：FastAPI（MIT）、SQLModel（MIT）、uvicorn（BSD-3）、openai-python（Apache-2.0）、python-docx（MIT）、PyMuPDF（AGPL-3.0 / 商业双许可，**需在 readme 中明示**）、Pillow（HPND）、Vue 3（MIT）、Vite（MIT）、Pinia（MIT）、Tailwind CSS（MIT）、marked（MIT）、DOMPurify（Apache-2.0 / MPL-2.0 双许可）、Playwright（Apache-2.0）

---

*文档结束。执行中有任何与本规范冲突的现场发现，先记录到对应里程碑日志的「遗留问题」，由队长决定是否修订本规范，不要由码道自行放宽验收。*
