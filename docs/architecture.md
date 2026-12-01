# SailCompass 架构（v6.0 定稿）

> 范围：`feat/m7` 时点。描述 **已交付** 的 M0–M6a 架构与 M7 质量门禁的边界；不含业务逻辑变更。
> 读者：评审、后续维护者、演示讲解。接口契约见 `REFACTOR_SPEC.md` §2 与 M7 `design.md` §2.2。

## 目录

- [1. 背景与目标](#1-背景与目标)
- [2. 业务流程](#2-业务流程)
- [3. 分层架构](#3-分层架构)
- [4. 数据模型](#4-数据模型)
- [5. LLM 网关与提示词治理](#5-llm-网关与提示词治理)
- [6. 安全设计](#6-安全设计)
- [7. 部署拓扑](#7-部署拓扑)
- [8. 性能](#8-性能)
- [9. 已知限制](#9-已知限制)

---

## 1. 背景与目标

**背景。** 跨境卖家在选品之后，需要同时回答三个问题：目标市场怎么讲、多语种文案怎么写、合规风险怎么排。现实中这三件事分散在调研表、翻译工具、合规清单与人工审稿中，资料口径不一致、结论不可追溯，且合规问题常在上架前才暴露。

**产品目标。** 把「产品资料 → 出海报告」做成一条可执行、可审阅、可导出的流水线：

| 目标 | 落地方式 |
| --- | --- |
| 一次填写、四段产出 | 产品资料 7 项，固定顺序生成市场洞察、上架文案、合规体检、交叉质检 |
| 结论可追溯 | 每段内容带版本历史；每条合规风险带依据、整改建议、需人工核实标记与处理状态 |
| 风险可闭环 | 红黄风险逐条处理，待处理归零后才能导出（前后端双重校验） |
| 多端可用 | 响应式 Web（375 / 768 / 1280），桌面侧栏 + 手机菜单 |
| 可部署、可审计 | SQLite / 可选 RDS；OBS 对象存储；Prometheus 指标；LLM 调用流水 |

**非目标。** 不做自动下单、不做平台 API 铺货、不替代人工合规审查；报告是决策辅助，不是法律意见。

## 2. 业务流程

```mermaid
flowchart LR
    A["填写产品资料<br/>手动 / 一句话 / 拍照"] --> B["POST /api/v1/tasks<br/>创建任务"]
    B --> C["四段流水线（固定顺序）"]
    subgraph P["后台任务 + SSE 推送"]
      C1["1 市场洞察"] --> C2["2 多语种上架文案"]
      C2 --> C3["3 合规体检（结构化行）"]
      C3 --> C4["4 交叉质检"]
    end
    C --> C1
    C4 --> D["报告审阅<br/>段落切换 / 目录锚点"]
    D --> E{"红黄风险待处理 = 0 ?"}
    E -- 否 --> F["逐条处理 / 定位首项<br/>PATCH compliance/{row_key}"]
    F --> E
    E -- 是 --> G["导出 Word / PDF / Markdown"]
    D --> H["追问本段 / 改写 / 重算"]
    H --> I["新版本 + 下游待复核"]
    I --> D
    J["独立工具<br/>自由问答 / 翻译 / 生图 / 设置"] -.-> B
```

**关键规则**

- **四段顺序固定**：`insight → listing → compliance → quality`（`backend/app/domain/revision.py` 的 `SECTION_ORDER`）。改写某段后，其后已生成段落标记 `needs_review`，可在界面上看到「待复核」并重新质检。
- **首次直出即版本 1**：四段首次生成时写入 `section_revision`，当前版本为 1；改写/重算产生新版本，上限 20（`MAX_REVISIONS`）。
- **合规行独立状态机**：`待处理 / 已整改 / 不适用 / 已确认`；红黄行只有离开「待处理」才计入已处理。合规重跑时，`row_key` 可靠对应的旧状态保留，新增/变化的行回「待处理」。
- **导出门禁**：后端 `POST /api/v1/tasks/{task_id}/export` 在待处理 > 0 时返回 422（`COMPLIANCE_PENDING`），前端 `useComplianceGate` 同屏显示原因并禁用。
- **独立工具不依赖任务**：自由问答、翻译、生图、设置走各自端点，与四段流水线解耦。

## 3. 分层架构

```mermaid
flowchart TB
    subgraph Client["浏览器：Vue 3 SPA（hash 路由）"]
      V1["views：Home / Workbench / Report / Ask / Translate / ImageStudio / Help / About / Settings"]
      V2["Pinia stores（task / settings / catalog / prefill）<br/>composables（useTaskStream / useComplianceGate / useFocusTrap）"]
      V3["api/endpoints：fetch 封装 + OpenAPI 生成类型"]
    end

    subgraph Assembly["装配层 backend/app/main.py"]
      M1["中间件：Metrics → Request-ID → RateLimit → App-Key → GZip → CORS"]
      M2["异常处理：/api/v1 统一错误模型；/api/* 保持字符串 error"]
      M3["静态资源：/（index.html）/static /assets /static/generated"]
    end

    subgraph Routes["路由层 backend/app/api/v1"]
      R1["新形状 /api/v1/*（tasks / sections / chat / compliance / images / translate / settings / intent / exports）"]
      R2["兼容旧 /api/*（generate / task / chat / ask / revise / export-docx 等）"]
    end

    subgraph Domain["领域层 backend/app/domain"]
      D1["pipeline：四段后台任务体（演示 / 真实）"]
      D2["compliance：行解析、row_key、状态保留、门禁计数"]
      D3["revision：改写、版本、needs_review 传播"]
      D4["intent / catalog / tools：意图解析与枚举单一来源"]
    end

    subgraph Agents["Agent 层 backend/app/agents"]
      A1["client：OpenAI 兼容网关、提示词加载、调用记录"]
      A2["pipeline_agents：洞察 / 文案 / 合规 / 质检"]
      A3["chat_agents / vision / image_gen：追问、识图、生图"]
      A4["llm_config：请求级配置；huaweicloud：MaaS 预设；prompts/*.md"]
    end

    subgraph Storage["存储层 backend/app/storage"]
      S1["repository：Protocol + memory + SQLModel（sqlite）"]
      S2["models：task / task_section / section_revision / compliance_row / chat_message / image_asset / llm_call"]
      S3["objects：local / obs（缺凭据回落 local）"]
      S4["llm_trace：任务/段落的调用上下文"]
    end

    subgraph Obs["可观测 backend/app/observability"]
      O1["metrics：请求数 / LLM 耗时直方图 / 任务状态"]
      O2["logging：密钥脱敏 mask_secret"]
    end

    X1[("外部 LLM<br/>OpenAI 兼容 / ModelArts Studio MaaS")]
    X2[("对象存储 OBS")]
    DB[("SQLite / PostgreSQL")]

    Client --> Assembly --> Routes --> Domain --> Agents
    Agents --> X1
    Domain --> Storage
    Storage --> DB
    Storage --> X2
    Obs -. "计数 / 耗时" .-> Assembly
    S4 -.-> A1
```

**分层职责**

| 层 | 位置 | 职责 | 约束 |
| --- | --- | --- | --- |
| 客户端 | `frontend/src` | 视图、状态、请求、a11y、响应式布局 | 只走 `/api/v1/*`（自由问答除外）；颜色/字号只用 `var(--*)` |
| 装配层 | `backend/app/main.py` | 中间件顺序、异常模型、静态托管、启动建表 | 静态资源只挂子路径，绝不挂根路径吞掉 `/api/*` |
| 路由层 | `backend/app/api/v1` | 参数校验、鉴权/限流短路、调用领域层、错误映射 | v1 统一错误形状；旧 `/api/*` 行为不回退 |
| 领域层 | `backend/app/domain` | 流水线、合规、版本、意图、枚举 | 纯逻辑，不依赖 Request/HTTP |
| Agent 层 | `backend/app/agents` | 模型调用、提示词、演示回退 | 密钥不落盘、不进日志、不进数据库 |
| 存储层 | `backend/app/storage` | 仓储 Protocol 与两种实现、对象存储、调用追踪 | memory 实现用于测试；sqlite 为默认 |
| 可观测 | `backend/app/observability` | Prometheus 文本、脱敏日志 | 指标只暴露聚合值，不含任务正文 |

**为什么保留两套路由？** v5.0 客户端与外部脚本使用 `/api/*`；v6.0 前端迁到 `/api/v1/*` 以便统一错误模型与契约。迁移期两套并存，旧路径行为冻结（这属于明确的兼容成本，不是冗余设计）。

## 4. 数据模型

七张表的定义在 `backend/app/storage/models.py`。**表之间没有物理外键**，关联字段为字符串 `task_id`（或有索引），由仓储负责一致性；这使内存实现与 SQLite 实现共享同一份数据形状。

```mermaid
erDiagram
    TASK ||--o{ TASK_SECTION : "task_id"
    TASK ||--o{ SECTION_REVISION : "task_id"
    TASK ||--o{ COMPLIANCE_ROW : "task_id"
    TASK ||--o{ CHAT_MESSAGE : "task_id"
    TASK ||--o{ IMAGE_ASSET : "task_id"
    TASK ||--o{ LLM_CALL : "task_id"

    TASK {
      string id PK
      string status
      string stage
      int progress
      string product
      string selling_points
      string params
      string category
      string platform
      string market
      json languages
      bool demo
      string mode_source
      string error
      json needs_review
      json meta_result
      float created_at
    }

    TASK_SECTION {
      int id PK
      string task_id
      string section
      text content
      text raw
      int current_version
      float updated_at
    }

    SECTION_REVISION {
      int id PK
      string task_id
      string section
      int version
      text content
      string instruction
      float content_time
    }

    COMPLIANCE_ROW {
      int id PK
      string task_id
      int idx
      string row_key
      string item
      string risk_level
      string basis
      string action
      string need_verify
      string status
      bool source_ok
    }

    CHAT_MESSAGE {
      int id PK
      string task_id
      string section
      string role
      text content
      float created_at
    }

    IMAGE_ASSET {
      int id PK
      string task_id
      string kind
      string scene
      string storage
      string key
      bool demo
      float created_at
    }

    LLM_CALL {
      int id PK
      string task_id
      string section
      string capability
      string provider
      string model
      string prompt_version
      int latency_ms
      int tokens_in
      int tokens_out
      string status
      string error
      float created_at
    }
```

| 表 | 粒度 | 关键字段与语义 |
| --- | --- | --- |
| `task` | 一次生成任务 | `status`（running/done/failed）、`stage`、四段结果以外的元数据；`languages` / `needs_review` / `meta_result` 为 JSON |
| `task_section` | 每任务每段一行（唯一约束 `task_id + section`） | `content` 当前正文；`raw` 合规原文（其余段为空）；`current_version` 当前版本号 |
| `section_revision` | 每段每个历史版本一行 | `version` 从 1 递增；`instruction` 改写指令（首次直出为固定文案）；上限 20 |
| `compliance_row` | 每条合规风险一行 | `row_key` 稳定标识用于重跑保留状态；`risk_level` 红/黄/绿；`status` 处理状态；`source_ok` 是否有可核实依据；`need_verify` 是否需人工核实 |
| `chat_message` | 追问消息 | `section` 决定追问归属段；`role` user/assistant；最近 3 轮（6 条）送模型 |
| `image_asset` | 生成图资产 | `kind`（main/detail/detail_square/scene/other）、`scene`（outdoor/home/gift）、`storage`（local/obs）、`key` 对象键 |
| `llm_call` | 单次模型调用 | `provider` 只记 base_url 主机名；`prompt_version` 固定 `m1b-v1`；`status` success/error；**永不记录 API Key** |

**容量约束（`backend/app/storage/repository.py`）**：任务 100（`MAX_TASKS`）、每段版本 20（`MAX_REVISIONS`）、追问 10 轮（`MAX_CHAT_ROUNDS`）、图集 60（`MAX_IMAGES` / `DEFAULT_IMAGES`）。

## 5. LLM 网关与提示词治理

### 5.1 网关

- **统一入口**：`backend/app/agents/client.py` 封装 OpenAI SDK。`call_llm()` 用于两消息场景，`call_llm_messages()` 接受完整 messages；`temperature` 默认 0.3（改写等场景可按需覆盖）。
- **客户端**：惰性单例；`timeout=180`、`max_retries=1`。请求级配置存在时构造临时 client，不污染全局。
- **配置优先级**：请求头（`X-LLM-Base-Url` / `X-LLM-Key` / `X-LLM-Model` / `X-Vision-Model` / `X-Image-Model`）> `.env`（`API_BASE_URL` / `API_KEY` / `MODEL`；识图与生图有独立 `VISION_*` / `IMAGE_*`）> 演示模式。解析逻辑在 `backend/app/agents/llm_config.py`。
- **托管模式**：`GET /api/v1/settings` 返回 `managed`（由 `SECURITY_ALLOW_BROWSER_LLM_CONFIG` 推导）；`managed=true` 时前端设置页整体只读。注意：这是**前端约束**，后端为兼容旧客户端仍接受请求头配置——生产环境应由网关/反向代理限制，或改造为服务端拒绝（见 §9）。
- **华为云 MaaS 预设**：`backend/app/agents/huaweicloud.py` 读取 `HUAWEICLOUD_BASE_URL` / `HUAWEICLOUD_API_KEY` / `HUAWEICLOUD_MODEL`，复用同一 OpenAI 兼容调用链；未配置时 `configured=false` 且不抛错。
- **演示回退**：任务未拿到可用文本配置或请求带 `X-Force-Mode: demo` 时，走 `backend/app/demo/*` 的内置数据与本地合成图，不产生模型调用。
- **调用追踪**：每次调用（成功/失败）写一行 `llm_call`，包含 `task_id` / `section`（来自 `llm_trace` 上下文）、能力、provider 主机名、模型名、提示词版本、耗时、token、状态与错误；错误文本先经 `mask_secret` 去密钥并截断 500 字符。

### 5.2 提示词治理

| 机制 | 实现 |
| --- | --- |
| 提示词外置 | `backend/app/agents/prompts/*.md`：`insight` / `listing` / `compliance` / `quality` / `revision` / `chat`（`ask.md`） / `intent` / `image` / `translate` |
| 枚举注入 | `load_prompt()` 把 `{{categories}}` / `{{platforms}}` / `{{markets}}` / `{{languages}}` 渲染为 `domain/catalog` 的单一枚举来源，避免提示词与下拉项漂移 |
| 版本标记 | `PROMPT_VERSION = "m1b-v1"` 写入每行 `llm_call`，便于按版本回溯质量变化 |
| 演示语料 | `prompts/demo_answers.json` 仅用于演示模式问答，不进入真实调用 |
| 产品信息拼装 | `build_info_text()` 把 7 项资料拼成文本，空字段标「未提供」而不猜测 |

> 提示词变更属于业务行为变更：需同步提升 `PROMPT_VERSION`，并通过 golden 测试与真实调用抽检确认输出结构未被破坏。

## 6. 安全设计

| 控制 | 实现位置 | 默认行为 | 开启方式 |
| --- | --- | --- | --- |
| **CORS 白名单** | `backend/app/security.py` `resolve_cors_origins` + `main.py` | 留空 = 仅同源，**不再放行 `*`** | `SECURITY_CORS_ORIGINS=https://a.example.com,https://b.example.com` |
| **App-Key** | `security.py` `check_app_key` + `AppKeyMiddleware` | 未配置即放行（开发态） | `SECURITY_APP_KEY=<长串>`；写接口（POST/PUT/PATCH/DELETE `/api/*`）须带 `X-App-Key`，缺失/错误 401 |
| **限流** | `security.py` `check_rate_limit` + `RateLimitMiddleware` | 未配置即关闭 | `SECURITY_RATE_LIMIT=10/120`：每 IP 60s 滑动窗口，LLM 路径 10 次、其它 120 次，超限 429 |
| **上传魔数** | `security.py` `sniff_image_kind` | 只认 JPEG `FF D8 FF` / PNG `89 50 4E 47` | 始终生效；伪造扩展名的文本文件返回 400 |
| **SSRF 防护** | `backend/app/security_net.py` `safe_download_image` | 强制 `https` + `LLM_IMAGE_HOST_ALLOWLIST` 主机白名单 + 20MB 上限 + 30s 超时；违规抛 `UnsafeDownloadError` | 设置白名单；空集合意味着一律拒绝 |
| **密钥处理** | `observability/logging.py` `mask_secret`；`llm_config.py` 不落盘 | `.env` 不入库；页面配置仅存浏览器 `localStorage`；`llm_call` 不含 Key | 生产使用 `.env` / K8s Secret / 控制台服务扩展点 |
| **错误形状** | `api/v1/errors.py` | `/api/v1/*` 统一 `{error:{code,message,details}}`；旧 `/api/*` 保持字符串 error；未捕获异常 500 不含堆栈与密钥 | 始终生效 |
| **容器** | `deploy/Dockerfile` | 非 root（uid 1000）、运行镜像 slim、CJK 字体预装 | 始终生效 |
| **反向代理** | `deploy/huaweicloud.md` §4 | ELB HTTPS + SCM 证书；安全组只放通 ELB 回源端口；`X-Forwarded-For` 首段用于限流 | 云上部署时配置 |

**中间件顺序（外 → 内）**：CORS → Metrics → Request-ID → RateLimit → App-Key → GZip → 业务路由。CORS 在最外层，保证 401/429 短路响应也带跨域头；Metrics 在安全中间件外层，使被拒绝的请求也计入指标。

**上线安全检查清单**（与 `deploy/huaweicloud.md` §9 一致）：

- [ ] `SECURITY_APP_KEY` 非空，写接口无 Key 返回 401；
- [ ] `SECURITY_CORS_ORIGINS` 为正式域名，不含 `*`；
- [ ] `SECURITY_RATE_LIMIT=10/120`，超限返回 429；
- [ ] `LLM_IMAGE_HOST_ALLOWLIST` 收敛到实际图片域名；
- [ ] `STORAGE_BACKEND=obs` 且 `OBS_*` 由 Secret 注入；
- [ ] 日志与响应中 `grep sk-` 为空；
- [ ] 容器非 root、HTTPS 强制、数据库非单机 SQLite（多副本场景）。

## 7. 部署拓扑

```mermaid
flowchart LR
    U["浏览器"] -->|HTTPS 443| ELB["ELB + SCM 证书"]
    ELB -->|回源 8000| ECS["ECS<br/>docker compose -f deploy/docker-compose.yml"]
    ELB --> CCE["CCE<br/>Deployment ×2 + Service"]
    SWR[("SWR 镜像仓库")] -. 拉取 .-> ECS
    SWR -. 拉取 .-> CCE
    ECS --> V1[("命名卷<br/>sailcompass-data / sailcompass-generated")]
    CCE --> V2[("PVC / SFS / EVS")]
    ECS --> DB[("RDS for PostgreSQL / GaussDB")]
    CCE --> DB
    ECS --> OBS[("OBS 桶")]
    CCE --> OBS
    ECS --> OBSV["LTS 日志 / AOM 指标"]
    CCE --> OBSV
    X["外部 LLM<br/>OpenAI 兼容 / MaaS"] -. 出网 .-> ECS
    X -. 出网 .-> CCE
```

| 形态 | 组件 | 持久化 | 适用 |
| --- | --- | --- | --- |
| 本地 | `uvicorn backend.app.main:app` + `frontend/dist` 静态托管；或 Vite dev + proxy | `./data/sailcompass.db`、`frontend/generated/` | 开发、演示、单机试用 |
| Docker（单机） | 根 `docker-compose.yml` 或 `deploy/docker-compose.yml`（app + 可选 postgres profile） | 命名卷 `sailcompass-data` / `sailcompass-generated` | 服务器单机多人共用 |
| 华为云 ECS | SWR 镜像 + Compose | 命名卷（或挂 EVS）；RDS/OBS 可选 | 小规模生产 |
| 华为云 CCE | Deployment（2 副本）+ Service + Ingress/ELB | **必须** RDS/GaussDB + PVC（示例 `emptyDir` 仅验证） | 弹性扩容 |

**部署事实边界**：M6a 交付的是配置与模板（`deploy/`），未执行真实云部署；开发机未安装 Docker，镜像构建与 Compose 全链路未在本机实测。M6b 由人工注入 AK/SK、数据库密码、证书与模型 Key 后执行。

## 8. 性能

> 数据来源：`backend/scripts/loadtest.py --write-doc` 自动生成（最近一次：2026-12-01 12:45，目标 `http://127.0.0.1:8000`）。
> 演示模式为本地示例流水线，不调用模型；真实模式耗时取决于模型供应商与网络。

| 模式 | 并发 | 任务数 | 成功率 | 创建 P50 (s) | 创建 P95 (s) | 端到端 P50 (s) | 端到端 P95 (s) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| demo | 10 | 10 | 100.0% | 0.252 | 0.485 | 3.006 | 3.160 |

**解读与边界**

- 上表为 M6a 的演示模式实测，**M7 未重新压测**；真实模式（调用外部模型）不在此表范围内。
- 演示流水线每段固定约 0.6s（`DEMO_STEP_SECONDS`），四段约 2.4s，端到端约 3s 与前端轮询 / SSE 节奏一致。
- 前端构建体积按 M2 验收口径：gzip 后 JS < 250 KB（不含 `marked` 独立 chunk），见 `docs/codearts-log/M2-2026-12-01.md`。
- 真实模式下识图/生图/长文生成为同步调用，耗时主要由供应商决定；反向代理需放大读超时（见 §9）。

## 9. 已知限制

> 以下为**已核实**的限制，按影响面排序；每项给出定位，便于后续里程碑处理。

| # | 限制 | 事实与定位 | 影响 | 计划 |
| --- | --- | --- | --- | --- |
| 1 | 自由问答未 v1 化 | 前端 `frontend/src/api/endpoints/ask.ts` 调 `POST /api/ask`；`backend/app/api/v1/ask.py` 也定义 `/api/ask`，不存在 `/api/v1/ask` | 前端问答不受 v1 统一错误模型覆盖；契约不一致 | 后续里程碑新增 v1 端点并保留旧路径 |
| 2 | 图集删除仅前端移除 | `frontend/src/views/ImageStudio.vue` 注释明确「后端没有删除图集的端点，刷新后会重新从库中读到」；`images_v1.py` 只有 analyze / generate / list | 用户删除图集后刷新恢复 | 增加 `DELETE /api/v1/images/{id}` 并接线 |
| 3 | OBS 未接真实凭据 | `backend/requirements.txt` 未含 obs SDK；`storage/objects.py` 缺凭据回落 `local` 并 WARN | 当前只能本地存储；跨实例共享图不可用 | M6b 安装 SDK、注入子用户 AK/SK 并验证 |
| 4 | Docker 未本机实测 | 开发机无 Docker；`deploy/Dockerfile` 与两份 compose 未在本机 build | 镜像构建问题可能在首次部署才暴露 | M6b/CI 首次构建验证 |
| 5 | PostgreSQL 驱动缺失 | `requirements.txt` 无 `psycopg`；`deploy/docker-compose.yml` postgres profile 注释已标注 | 切 RDS/GaussDB 前会启动失败 | 补 `psycopg[binary]` 并核对 sqlmodel 兼容性 |
| 6 | 单实例假设 | 任务上限 100、限流桶、指标、SSE 连接均在进程内存；CCE 示例用 `emptyDir` | 多副本共享 SQLite 冲突、限流不共享 | 外置数据库 + 集中限流 + 共享存储 |
| 7 | 鉴权仅共享 App-Key | `security.py` 校验单一 `SECURITY_APP_KEY`；未配置时放行；无用户/租户隔离 | 无法区分用户与配额；开发态裸奔风险 | 接入登录与租户配额；生产必须配置 Key |
| 8 | 浏览器模型配置非强制 | `managed` 仅让前端只读；后端 `llm_config.resolve_llm_config` 仍接受请求头 | 托管模式下仍可绕过前端传 Key | 服务端按开关拒绝 header，或在网关层限制 |
| 9 | LLM 调用同步 | `client.py` 超时 180s、重试 1 次；无任务队列/异步 worker | 高并发下连接占用高，失败需用户重试 | 引入队列与幂等重试 |
| 10 | a11y 加固进行中 | Toast/Modal/焦点环/风险徽标文字与 `axe.spec.ts` 由 M7 T1 实施 | 当前仅部分组件具备 role/aria-live；全量 axe 清零未验证 | 以 M7 验收的 axe 扫描结果为准 |
| 11 | 演示数据非真实结论 | `backend/app/demo/builder.py` 为内置示例（覆盖多品类/平台/市场/语言） | 演示模式的市场/合规结论不可作为业务依据 | 演示仅用于功能展示；真实结论需模型 + 人工复核 |
| 12 | 容量上限 | `repository.py`：任务 100、每段版本 20、追问 10 轮、图集 60 | 超出后需删除或扩容 | 按需调整常量或迁移到数据库分页 |
| 13 | 仅响应式 Web | 无原生 App；375px 起适配 | 无法使用系统级推送/离线能力 | 后续可做 PWA 或小程序 |
| 14 | 导出依赖第三方库许可 | PDF 用 PyMuPDF（AGPL-3.0 / 商业双许可） | 闭源分发需商业授权 | 见 README §4 许可提示 |