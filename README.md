# 出海罗盘 SailCompass

面向跨境卖家的 AI 出海工作台。把同一份商品资料带入**产品分析 → 市场洞察 → Listing 优化 → 合规核验**，让运营在查看版本和处理风险后再导出 Word、PDF 或 Markdown。

- **第一次运行**：[源码交接与 Windows 启动](交接必读.md)
- **现场排练和证据**：[国赛现场演示与复验](docs/国赛现场演示与复验.md)
- **按智能体创新赛复验**：[线下五项证据对照](docs/finals/线下评分对照.md) · [答辩动作与追问](docs/finals/答辩动作与追问.md)
- **打开内部演示工具**：应用启动后打开 `/assets/judge-guide.html`；试点量表在 `/assets/pilot-evidence.html`，也可直接打开本地 HTML。
- **本机排练和材料组装**：用 `scripts/national_demo.py` 准备两份合成样例，组装前阅读[赛前打包与真实性](docs/finals/赛前打包与真实性.md)。
- **版本边界**：本包从 2026-12-14 的开发快照（基于 `0b05209`）继续完善。以下保留的早期里程碑、测试统计和旧四段接口属于历史材料，不代表本次验证或当前部署。

## 目录

- [1. 环境依赖](#1-环境依赖)
- [2. 一键安装](#2-一键安装)
- [3. 部署](#3-部署)
- [4. 开源组件清单](#4-开源组件清单)
- [5. 码道应用总结](#5-码道应用总结)
- [附录 A 能力清单](#附录-a-能力清单)
- [附录 B API 摘要](#附录-b-api-摘要)
- [附录 C 目录结构](#附录-c-目录结构)
- [附录 D 已知限制](#附录-d-已知限制)
- [附录 E 文档索引](#附录-e-文档索引)

---

## 1. 环境依赖

| 依赖 | 版本 | 说明 |
| --- | --- | --- |
| Python | **3.12**（最低 3.10） | 后端 FastAPI + SQLModel；`Dockerfile` / `deploy/Dockerfile` 固定 `python:3.12-slim`，`backend/pyproject.toml` 的 ruff 目标为 `py312` |
| Node.js | **20 LTS**（≥ 18） | 前端 Vue 3 + Vite 5；镜像阶段固定 `node:20` |
| npm | 随 Node 安装 | 锁定依赖用 `npm ci` |
| Docker + Docker Compose | 可选；Compose **v2.24+** | 仅容器部署需要；`deploy/docker-compose.yml` 使用 `env_file.required: false` 语法 |
| 中文字体 `fonts-noto-cjk` | Linux 部署时安装 | 演示模式生图用 Pillow 合成中文图片；Windows 回退 `C:/Windows/Fonts/msyh.ttc` |
| 浏览器 | Chrome / Edge 最新版 | 前端为 hash 路由 SPA；Playwright 基线使用 msedge |

可复制的环境检查命令：

```bash
python --version
node --version
npm --version
docker --version
docker compose version
```

> 未配置任何模型密钥时，应用自动进入**演示模式**：内置示例流水线，不调用模型，全流程可完整体验。真实模式只需在 `.env` 或页面设置里填模型信息。

---

## 2. 一键安装

仓库根提供 `scripts/setup.ps1` 与 `scripts/setup.sh`（M7 交付）。脚本做四件事：

1. 在仓库根创建 `.venv`；
2. 安装 `backend/requirements.txt`；
3. 在 `frontend/` 执行 `npm ci`（无 lock 文件或 `npm ci` 失败时回退 `npm install`）；
4. 执行 `npm run build`，产出 `frontend/dist/`（后端静态根）。

### Windows（PowerShell）

```powershell
git clone <仓库地址> SailCompass
cd SailCompass
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
```

### macOS / Linux

```bash
git clone <仓库地址> SailCompass
cd SailCompass
bash scripts/setup.sh
```

完成后启动：

```powershell
# Windows
.\.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

```bash
# macOS / Linux
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000`，顶栏应显示「演示模式」或「真实模型」。

### 手动等价安装（脚本不可用时）

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
cd frontend
npm ci
npm run build
cd ..
Copy-Item .env.example .env   # 可选：不配置即为演示模式
.\.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

macOS / Linux：

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
cd frontend
npm ci
npm run build
cd ..
cp .env.example .env          # 可选：不配置即为演示模式
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

### 安装验收

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health
```

返回体包含 `status` 与三类模型的 `mode` 信息；`mode.demo=true` 即演示模式。

---

## 3. 部署

### 3.1 本地运行

**生产式本地运行（先构建前端）**

```bash
cd frontend && npm run build && cd ..
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

**一键启动脚本（自动装依赖 + 挑端口）**

| 平台 | 命令 |
| --- | --- |
| macOS / Linux | `./run.sh` |
| Windows | 双击 `start-windows.bat`（或命令行运行） |
| macOS | 双击 `start-mac.command` |
| 局域网共享 | `start-share-windows.bat`（绑定 `0.0.0.0`） |

脚本首次运行自动创建 `.venv` 并安装依赖（默认源失败时切换清华镜像），端口优先 **8000**，被占用时在 8001–8009 顺延，并打印实际地址。**这些启动脚本不构建前端**：若 `frontend/dist/` 不存在（构建产物不入库），请先执行 `cd frontend && npm ci && npm run build`，或直接使用第 2 节的 `scripts/setup.*`。

**前端开发模式（Vite 热更新）**

```bash
cd frontend
npm run dev          # http://127.0.0.1:5173，/api 代理到 http://127.0.0.1:8000
```

后端需同时运行在 8000 端口（`vite.config.ts` 的 `server.proxy`）。

**健康检查**

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:8000/api/v1/metrics | head -n 20
```

### 3.2 Docker

仓库根与 `deploy/` 各有一份编排：根 `docker-compose.yml` 用于本机快速起服务；`deploy/docker-compose.yml` 用于部署（命名卷持久化、可选用 SWR 镜像、可选 PostgreSQL profile）。

**根目录快速启动**

```bash
cp .env.example .env          # Windows：Copy-Item .env.example .env
docker compose up -d --build
```

**部署编排**

```bash
# 本地构建
docker compose -f deploy/docker-compose.yml up -d --build

# 或使用已推送到 SWR 的镜像
SAILCOMPASS_IMAGE=<swr 地址>/<组织>/sailcompass:m6a \
  docker compose -f deploy/docker-compose.yml pull app
SAILCOMPASS_IMAGE=<swr 地址>/<组织>/sailcompass:m6a \
  docker compose -f deploy/docker-compose.yml up -d

curl -fsS http://127.0.0.1:8000/api/v1/health
```

- 数据卷：`sailcompass-data`（SQLite `/app/data`）与 `sailcompass-generated`（生图 `/app/frontend/generated`）。
- 容器以 uid 1000 非 root 运行（见 `deploy/Dockerfile`）。
- 可选 PostgreSQL 仅用于本地联调：`--profile postgres`；**当前 `backend/requirements.txt` 未含 `psycopg` 驱动**，切换前须补装（见已知限制）。
- **实测范围**：本次交付的开发机未安装 Docker，镜像构建与 Compose 全链路未在本机实测；命令与配置以 `deploy/` 文件为准，真实云部署由 M6b 人工验证。

### 3.3 华为云

完整步骤、YAML 模板与安全清单见 **[`deploy/huaweicloud.md`](deploy/huaweicloud.md)**。最小路径：

1. **构建并推送镜像到 SWR**

   ```bash
   export REGION=cn-north-4
   export SWR_ENDPOINT=swr.${REGION}.myhuaweicloud.com
   export IMAGE=${SWR_ENDPOINT}/sailcompass/sailcompass:v6.0

   docker build -f deploy/Dockerfile -t sailcompass:v6.0 .
   docker tag sailcompass:v6.0 ${IMAGE}
   docker login -u "${REGION}@${AK}" -p "${SK}" ${SWR_ENDPOINT}
   docker push ${IMAGE}
   ```

2. **部署到 ECS（Compose）或 CCE（Kubernetes）**

   ```bash
   # ECS
   cp .env.example .env && vi .env
   SAILCOMPASS_IMAGE=${IMAGE} docker compose -f deploy/docker-compose.yml up -d
   ```

   CCE 使用 `deploy/huaweicloud.md` §3 的 Deployment + Service 模板；多副本必须切 RDS/GaussDB 与共享存储（§5）。

3. **接入 ELB + HTTPS + 可观测**

   ELB HTTPS 监听 → 回源 ECS:8000 / CCE Service；证书在 SCM 管理；日志接 LTS、指标 `/api/v1/metrics` 接 AOM；对象存储用 OBS（`STORAGE_BACKEND=obs`）。

**上线必须设置的环境变量**

| 变量 | 建议值 | 作用 |
| --- | --- | --- |
| `SECURITY_APP_KEY` | 随机长串 | 写接口校验 `X-App-Key`，缺失/错误返回 401 |
| `SECURITY_CORS_ORIGINS` | 正式域名，逗号分隔 | 跨域白名单；留空 = 仅同源，禁止 `*` |
| `SECURITY_RATE_LIMIT` | `10/120` | 每 IP 每分钟：LLM 路径 10 次、其它 120 次，超限 429 |
| `LLM_IMAGE_HOST_ALLOWLIST` | 实际图片域名 | 生成图下载的 SSRF 白名单（仅 https） |
| `STORAGE_BACKEND` / `OBS_*` | `obs` + 子用户 AK/SK | 对象存储；缺凭据自动回落 `local` 并打 WARN |
| `DATABASE_URL` | `postgresql+psycopg://...` | 多副本部署必须脱离单机 SQLite |

**上线自检**

```bash
curl -fsS https://<域名>/api/v1/health
curl -fsS https://<域名>/api/v1/metrics | grep -E "^sailcompass_(requests|llm|tasks)"
```

> 真实云部署不在已交付范围内（M6a 只交付安全、可观测、OBS 适配、华为云预设与部署模板）；执行 §3 需要人工持有 AK/SK、数据库密码、证书与模型 Key，**任何凭据不得提交到仓库**。

---

## 4. 开源组件清单

> 版本列为仓库依赖文件中的**声明范围**（`backend/requirements.txt` 与 `frontend/package.json`），实际解析版本以 `frontend/package-lock.json` / 安装结果为准；许可证为各包官方元数据。标注「M7 新增」的依赖随 M7 a11y 任务加入。

### 4.1 后端（`backend/requirements.txt`）

| 组件 | 版本约束 | 许可证 | 用途 |
| --- | --- | --- | --- |
| fastapi | `>=0.115,<1.0` | MIT | HTTP 路由、中间件、依赖注入、OpenAPI |
| uvicorn[standard] | `>=0.30,<1.0` | BSD-3-Clause | ASGI 服务器 |
| openai | `>=1.40,<3.0` | Apache-2.0 | OpenAI 兼容 `/chat/completions` 客户端（文本 / 识图 / 生图） |
| python-dotenv | `>=1.0,<2.0` | BSD-3-Clause | 加载 `.env` 配置 |
| python-multipart | `>=0.0.9,<1.0` | Apache-2.0 | 图片上传（multipart/form-data） |
| python-docx | `>=1.1,<2.0` | MIT | Word 报告导出 |
| pillow | `>=10.0,<14.0` | HPND（Pillow License） | 图像处理；演示模式合成中文场景图 |
| pymupdf | `>=1.24,<2.0` | **AGPL-3.0 或 Artifex 商业许可**（双许可） | PDF 报告导出 |
| sqlmodel | `>=0.0.50,<1.0` | MIT | SQLModel / SQLAlchemy 数据层（七张表） |

> **PyMuPDF 许可提示**：PyMuPDF 采用 AGPL-3.0 / 商业双许可。若以闭源方式分发本应用，需购买 Artifex 商业许可，或替换为其他 PDF 方案并同步修改 `backend/app/exporters/pdf.py`。

### 4.2 前端运行时（`frontend/package.json` → `dependencies`）

| 组件 | 版本约束 | 许可证 | 用途 |
| --- | --- | --- | --- |
| vue | `^3.5.13` | MIT | 视图框架（单文件组件） |
| vue-router | `^4.5.0` | MIT | hash 路由与页面导航 |
| pinia | `^2.3.0` | MIT | 前端状态（任务、设置、目录、预填） |
| marked | `^15.0.4` | MIT | Markdown 渲染（报告段落、追问） |
| dompurify | `^3.2.2` | MPL-2.0 OR Apache-2.0（双许可） | Markdown HTML 清洗（XSS 防护） |

### 4.3 前端工程与测试（`devDependencies`）

| 组件 | 版本约束 | 许可证 | 用途 |
| --- | --- | --- | --- |
| vite | `^5.4.11` | MIT | 构建与开发服务器 |
| @vitejs/plugin-vue | `^5.2.1` | MIT | Vue 单文件组件编译 |
| typescript | `~5.6.3` | Apache-2.0 | 类型系统 |
| vue-tsc | `^2.1.10` | MIT | `vue-tsc --noEmit` 类型检查 |
| vitest | `^2.1.8` | MIT | 单元测试 |
| @vue/test-utils | `^2.4.6` | MIT | Vue 组件测试工具 |
| jsdom | `^25.0.1` | MIT | 单元测试 DOM 环境 |
| @playwright/test | `^1.49.1` | Apache-2.0 | E2E（1280/768/375、响应式与主流程） |
| @axe-core/playwright | `^4.14.1` | MPL-2.0（M7 新增） | 可访问性扫描（axe 规则注入） |
| axe-core | `^4.14.1` | MPL-2.0（M7 新增） | axe 规则集 |
| tailwindcss | `^3.4.17` | MIT | 原子类工具（与设计令牌配合） |
| postcss | `^8.4.49` | MIT | CSS 转换管线 |
| autoprefixer | `^10.4.20` | MIT | CSS 前缀补全 |
| eslint | `^9.16.0` | MIT | 代码检查 |
| @eslint/js | `^9.16.0` | MIT | ESLint 推荐规则 |
| eslint-plugin-vue | `^9.32.0` | MIT | Vue 规则 |
| @typescript-eslint/parser | `^8.18.0` | MIT | TS 解析器 |
| @typescript-eslint/eslint-plugin | `^8.18.0` | MIT | TS 规则 |
| openapi-typescript | `^7.5.0` | MIT | 由 `docs/api/openapi.json` 生成前端类型 |
| @types/node | `^22.10.2` | MIT | Node 类型定义 |

### 4.4 运行环境（容器镜像 / 字体）

| 组件 | 版本 | 许可证 | 用途 |
| --- | --- | --- | --- |
| python:3.12-slim | 3.12 | PSF-2.0 | 后端运行镜像 |
| node:20 | 20 LTS | MIT（Node.js） | 前端构建阶段镜像 |
| postgres:16-alpine | 16 | PostgreSQL License | 可选联调数据库（`--profile postgres`） |
| fonts-noto-cjk | apt 包 | OFL-1.1 | Linux 中文字体（Pillow 合成演示图） |

---

## 5. 码道应用总结

本项目全程使用**华为云码道 CodeArts 代码智能体**完成重构：从 `REFACTOR_SPEC.md`（v6.0 任务书）出发，按里程碑 M0–M7 逐段推进；每个里程碑独立会话、独立分支与提交，结束后把「任务提示词原文 / 码道的计划 / 改动文件清单 / 验收命令与真实输出 / 遗留问题」写入 `docs/codearts-log/`。M7 将里程碑级协作升级为**契约驱动并行**：`design.md` §2.2 冻结接口契约（`C-DOCS@1` / `C-A11Y@1` / `C-AXE@1` / `C-PACK@1` / `C-PATH@1`），多个编码 agent 按写集隔离并行，leader 统一验收。

| 里程碑 | 主要交付 | 验收证据（可点开原文） |
| --- | --- | --- |
| M0 基线整合 | GitHub `main`@`v4.9` 与 v5.0 增量合并；仓库整理；tag `v5.1-baseline` | [`M0-2026-11-30.md`](docs/codearts-log/M0-2026-11-30.md) |
| M1a 后端分层 | 装配层 / 路由层 / 领域层 / Agent 层 / 存储层拆分（只搬不改）；`catalog` 单一枚举来源 | [`M1a-2026-11-30.md`](docs/codearts-log/M1a-2026-11-30.md) |
| M1b 持久化 + SSE | SQLModel 七表（task / task_section / section_revision / compliance_row / chat_message / image_asset / llm_call）；SSE 推送；LLM 调用追踪 | [`M1b-2026-11-30.md`](docs/codearts-log/M1b-2026-11-30.md) |
| M1c API v1 骨架 | v1 契约骨架、统一错误模型、`docs/api/openapi.json` | [`M1c-2026-11-30.md`](docs/codearts-log/M1c-2026-11-30.md) |
| M2 前端工程化 | Vue 3 + Vite + TS + Pinia 工程；设计令牌 `docs/ui-tokens.md`；布局 / 路由 / 模式徽标；后端静态托管 | [`M2-2026-12-01.md`](docs/codearts-log/M2-2026-12-01.md) |
| M3a v1 端点 | 8 个 `/api/v1/*` 端点（任务、意图、图片、重试、合规、导出），旧 `/api/*` 不变 | [`M3a-2026-12-01.md`](docs/codearts-log/M3a-2026-12-01.md) |
| M3b 工作台核心流 | 填表（手动 / 一句话 / 拍照）→ 生成进度 → 报告四段 → 合规逐条处理 → 导出；375px 无横向滚动 | [`M3b-2026-12-01.md`](docs/codearts-log/M3b-2026-12-01.md) |
| M4a 改写与版本 | `PATCH sections`、revisions 列表 / 回退 / 删除、质量重算、追问、合规重跑；`needs_review` | [`M4a-2026-12-01.md`](docs/codearts-log/M4a-2026-12-01.md) |
| M4b 前端审阅流 | ChatPanel（逐段草稿、Enter 发送、重试）、RevisionHistory（≤20 版、预览 / 回退 / 删除确认）、待复核联动 | [`M4b-2026-12-01.md`](docs/codearts-log/M4b-2026-12-01.md) |
| M5a 工具端点 | `translate`、`images/generate`+`images`、`settings/test`+`settings` | [`M5a-2026-12-01.md`](docs/codearts-log/M5a-2026-12-01.md) |
| M5b 六视图 | Ask / Translate / ImageStudio / Help / About / Settings；空态 / 进行中 / 成功 / 失败四态；删除 legacy 前端 | [`M5b-2026-12-01.md`](docs/codearts-log/M5b-2026-12-01.md) |
| M6a 安全与部署 | CORS 白名单、App-Key、限流、上传魔数、SSRF 防护；Prometheus 指标；OBS 适配；华为云预设；部署模板与压测 | [`M6a-2026-12-01.md`](docs/codearts-log/M6a-2026-12-01.md) |
| M7 质量门禁（进行中） | a11y（Toast / Modal 焦点陷阱 / 焦点环 / 风险徽标文字 / axe 扫描）、README / 架构 / 附录B / 演示脚本、作品包脚本 | `docs/codearts-log/M7-<日期>.md`（验收后生成） |

**码道使用要点（对应「码道深度使用」评分）**

1. **规范驱动开发**：`REFACTOR_SPEC.md` 作为规范输入，码道先出计划、改代码、再执行验收命令；M7 进一步把设计固化为 `design.md` 的接口契约与任务写集。
2. **一里程碑一会话一提交**：对话记录、分支与提交一一对应，答辩时可按提交展示推进节奏。
3. **真实输出入档**：每份日志粘贴当次验收命令与真实输出（测试通过数、截图路径、性能数据），不做口头声明。
4. **并行与隔离**：M1a–M6a 由多个编码 agent 按模块并行；M7 以 `provides` / `consumes` / `write_set` 隔离，避免跨任务互相污染。
5. **质量门禁**：后端 `ruff` + `pytest`、前端 `lint` + `vitest` + `vue-tsc` + `vite build`、Playwright E2E（含 axe）逐里程碑执行。

> 当前测试基线：M6a 验收时点后端 207 例、前端 137 例通过（见 M6a 日志）；M7 变更后的结果以 M7 日志为准。

---

## 附录 A 能力清单

| 能力 | 说明 |
| --- | --- |
| 一句话解析 | 输入一句需求，自动解析品类、平台、市场、语言，区分「生成报告 / 咨询」 |
| 三种填表 | 手动逐项、一句话推断、拍照识图；共用一份表单，冲突先确认再覆盖 |
| 四段流水线 | 市场洞察 → 多语种上架文案 → 合规体检 → 交叉质检，固定顺序、SSE 逐段推送 |
| 合规门禁 | 红黄风险逐条处理，待处理归零才允许导出（后端 422 与前端同屏原因） |
| 罗盘追问 | 按当前段落多轮追问，独立草稿；首页自由问答（旧 `/api/ask`） |
| 改写与版本 | 每段改写 / 重算产生新版本，≤20 版，可预览、回退、删除（删除需确认）；下游段标「待复核」 |
| 多语翻译 | 32 种语言，译文 + 中文对照，复制当前译文 / 全文 |
| 智能生图 | 主图 / 详情图 / 场景图，场景三种，结果落库进图集 |
| 导出 | Word / PDF / Markdown，可选段落；文件名 UTF-8 编码 |
| 演示模式 | 零配置可跑完整流程；顶栏文字标明「演示模式 / 真实模型」 |

## 附录 B API 摘要

新前端只使用 `/api/v1/*`；旧 `/api/*` 为兼容保留（v5.0 客户端/脚本仍可用）。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/health` | 健康检查与三类模型模式（演示 / 真实） |
| GET | `/api/v1/metrics` | Prometheus 文本指标 |
| GET | `/api/v1/catalog` | 类目 / 平台 / 市场 / 语言的单一枚举来源 |
| POST | `/api/v1/tasks` | 创建生成任务，返回 `task_id` |
| GET | `/api/v1/tasks/{task_id}` | 查询任务状态与四段结果 |
| GET | `/api/v1/tasks/{task_id}/stream` | SSE 逐段推送 |
| POST | `/api/v1/tasks/{task_id}/retry` | 从失败段落重试（沿用原资料） |
| PATCH | `/api/v1/tasks/{task_id}/sections/{section}` | 改写 / 重算单段，写新版本并标下游待复核 |
| GET | `/api/v1/tasks/{task_id}/sections/{section}/revisions` | 版本列表 |
| POST | `/api/v1/tasks/{task_id}/sections/{section}/revisions/{version}/restore` | 回退到指定版本 |
| DELETE | `/api/v1/tasks/{task_id}/sections/{section}/revisions` | 删除历史版本（不影响当前版） |
| POST | `/api/v1/tasks/{task_id}/quality/recheck` | 重算交叉质检 |
| POST | `/api/v1/tasks/{task_id}/compliance/recheck` | 合规重跑；新增/变化行回「待处理」，`row_key` 可靠对应时保留状态 |
| PATCH | `/api/v1/tasks/{task_id}/compliance/{row_key}` | 更新合规条目处理状态 |
| POST | `/api/v1/tasks/{task_id}/chat` | 基于指定段落的追问 |
| POST | `/api/v1/tasks/{task_id}/export` | 导出 Word / PDF / Markdown（未清零 422） |
| POST | `/api/v1/translate` | 多语翻译（含中文对照） |
| POST | `/api/v1/images/analyze` | 上传产品图识图（JPEG / PNG 魔数校验） |
| POST | `/api/v1/images/generate` | 场景图生成并落库 |
| GET | `/api/v1/images` | 图集列表（按创建时间倒序） |
| POST | `/api/v1/intent/parse` | 一句话解析 |
| GET | `/api/v1/settings` | 服务端托管配置与 `managed` 标记 |
| POST | `/api/v1/settings/test` | 模型连通性测试 |

**请求头**：`X-Request-ID`（全链路追踪）、`X-App-Key`（配置 `SECURITY_APP_KEY` 后的写接口）、`X-Force-Mode: demo`、`X-LLM-Base-Url` / `X-LLM-Key` / `X-LLM-Model` / `X-Vision-Model` / `X-Image-Model`。

**错误形状**：`/api/v1/*` 统一 `{"error": {"code", "message", "details"}}`；旧 `/api/*` 保持 `{"error": "字符串"}`。

## 附录 C 目录结构

```
SailCompass/
├─ backend/
│  ├─ requirements.txt           后端依赖
│  ├─ pyproject.toml             ruff / pytest 配置
│  ├─ scripts/                   压测等辅助脚本（loadtest.py）
│  ├─ tests/                     单元 / golden / 安全测试
│  └─ app/
│     ├─ main.py                 应用装配：中间件、静态资源、路由挂载
│     ├─ settings.py             进程级配置（仓储、DB、安全开关）
│     ├─ security.py             CORS / App-Key / 限流 / 上传魔数
│     ├─ security_net.py         出网安全（https + 白名单 + 20MB + 30s）
│     ├─ api/v1/                 /api/v1/* 与旧 /api/* 路由、统一错误模型
│     ├─ domain/                 pipeline / compliance / revision / intent / catalog / tools
│     ├─ agents/                 LLM 网关、四段 Agent、识图、生图、追问、prompts/
│     ├─ storage/                repository（memory / sqlite）、models 七表、objects（local / obs）
│     ├─ exporters/              docx / pdf / markdown
│     ├─ observability/          metrics / 日志脱敏
│     └─ demo/                   演示模式数据、合成图、翻译
├─ frontend/
│  ├─ package.json
│  ├─ vite.config.ts
│  ├─ src/
│  │  ├─ views/                  Home / Workbench / Report / Ask / Translate / ImageStudio / Help / About / Settings
│  │  ├─ components/             layout / workbench / fill / report / compliance / common
│  │  ├─ api/                    端点封装与类型
│  │  ├─ stores/                 task / settings / catalog / prefill（Pinia）
│  │  ├─ composables/            useTaskStream / useComplianceGate / useFocusTrap
│  │  ├─ styles/                 tokens.css / base.css
│  │  ├─ router/index.ts         hash 路由
│  │  └─ data/glossary.ts        术语表（工作台与帮助共用）
│  ├─ tests/                     单元测试与 e2e（含 axe.spec.ts）
│  └─ generated/                 运行时生成图（本地模式）
├─ deploy/
│  ├─ Dockerfile                 多阶段构建（node:20 → python:3.12-slim）
│  ├─ docker-compose.yml         部署编排（命名卷、可选 postgres）
│  └─ huaweicloud.md             SWR / ECS / CCE / ELB / RDS / OBS / LTS-AOM 指南
├─ docs/
│  ├─ architecture.md            架构定稿（分层 / ER / 安全 / 部署 / 性能 / 限制）
│  ├─ appendix-b-checklist.md    附录B UI 规范 7 页走查
│  ├─ demo-script.md             3 分钟演示脚本 + PPT 大纲
│  ├─ ui-tokens.md               设计令牌
│  ├─ api/openapi.json           OpenAPI 契约
│  ├─ design/                     UI 规范 PDF
│  ├─ screenshots/                M2–M5 Playwright 截图基线
│  └─ codearts-log/               M0–M6a 里程碑日志（M7 验收后追加）
├─ scripts/                      setup / pack_submission（M7 交付）
├─ data/                         本地 SQLite（运行时生成）
├─ codearts_proof/               码道使用截图证明
├─ ppt/                          答辩 PPT
├─ REFACTOR_SPEC.md              v6.0 任务书
├─ run.sh / start-windows.bat / start-mac.command / start-share-windows.bat
├─ docker-compose.yml            根目录快速启动编排
└─ .env.example                  环境变量模板
```

## 附录 D 已知限制

详细说明（含成因与影响）见 [`docs/architecture.md` §9](docs/architecture.md)。摘要：

1. 自由问答未 v1 化：前端调用旧 `POST /api/ask`，后端没有 `/api/v1/ask`。
2. 图集删除仅移除当前页面显示；后端没有删除图集的端点，刷新后恢复。
3. OBS 未接真实凭据：`requirements.txt` 未含 obs SDK；缺凭据时回落到 `local` 并打 WARN。
4. Docker 镜像与 Compose 未在本机实测；真实华为云部署（M6b）需人工凭据。
5. PostgreSQL 需补 `psycopg[binary]` 驱动；`deploy/docker-compose.yml` 的 postgres profile 仅供联调。
6. 单实例假设：任务表上限 100、限流/指标/任务计数在进程内存；多副本须外置状态与集中限流。
7. 鉴权为共享 `SECURITY_APP_KEY`，无用户体系；未配置时为开发态放行。
8. LLM 调用为同步请求（超时 180s、重试 1 次），无异步队列；真实模式耗时取决于供应商。
9. 演示模式结果为内置示例，不代表真实市场/法规结论；合规报告必须人工复核。
10. 版本 / 追问 / 图集上限：每段 20 版、追问 10 轮、图集 60 张（可在仓储常量调整）。
11. 移动端为响应式 Web（375px 起），无原生 App。
12. a11y 加固由 M7 实施，验收以 Playwright + axe 的 critical/serious 清零结果为准。

## 附录 E 文档索引

| 文档 | 内容 |
| --- | --- |
| [`docs/architecture.md`](docs/architecture.md) | 背景目标、业务流程、分层架构、ER 七表、LLM 网关与提示词治理、安全、部署拓扑、性能、已知限制 |
| [`docs/appendix-b-checklist.md`](docs/appendix-b-checklist.md) | UI 规范 7 页逐条走查（实现位置 + 截图 + TODO） |
| [`docs/demo-script.md`](docs/demo-script.md) | 3 分钟演示分镜 + 答辩 PPT 六段大纲 |
| [`docs/ui-tokens.md`](docs/ui-tokens.md) | 颜色 / 字号 / 间距 / 圆角 / 焦点令牌 |
| [`docs/api/openapi.json`](docs/api/openapi.json) | OpenAPI 契约（前端类型生成来源） |
| [`deploy/huaweicloud.md`](deploy/huaweicloud.md) | 华为云部署与安全清单 |
| [`docs/codearts-log/`](docs/codearts-log/) | 里程碑日志（M0–M6a，M7 待追加） |
| [`REFACTOR_SPEC.md`](REFACTOR_SPEC.md) | v6.0 重构任务书（评分映射、附录 A–E） |

## 上架主张证据与改稿影响

在报告「上架文案」查阅主张及来源，在「编辑正文」预览影响。证据卡或影响预览不能代替重新核验，也不能解锁导出。查看[本轮交接与验收](docs/engineering/主张证据与改稿影响_交接.md)。
