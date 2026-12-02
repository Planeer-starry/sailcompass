# M17 项目 Skill 展示后端 — 技术设计

## 1. Requirements

### R1: 静态 Skill 清单生成

系统应提供仓库内生成脚本，把项目级 Skill 目录的元数据固化为可随镜像发布的交付物。
- When `python scripts/gen_skills_manifest.py` 在仓库根执行，the system shall 扫描 `.codeartsdoer/skills/*/SKILL.md`，解析 frontmatter 的 `name` 与 `description`，为已知 Skill 补上来源与功能映射，写出 `backend/app/skills_manifest.json`。
- The system shall 仅用标准库正则解析 frontmatter，不得引入 PyYAML 等新依赖。
- When 同一命令在源文件未变时重复执行，the system shall 产出除 `generated_at` 外完全一致的清单（幂等）。
- When 脚本以 `--check` 运行且清单与当前 Skill 源不一致或清单缺失，the system shall 以非零退出码结束；一致时以 0 退出。
- If `.codeartsdoer/skills` 目录不存在，the system shall 输出空清单并在标准错误打印警告，而不是崩溃。

### R2: Skill 展示接口

系统应暴露公开只读接口，让访客与评委查看项目使用了哪些 Skill 及其功能落点。
- When 客户端请求 `GET /api/v1/skills`，the system shall 返回 200 与 `{skills, total, generated_at}` 结构。
- While 请求未携带登录会话或 App-Key，the system shall 仍返回 200 展示数据（无需登录）。
- The system shall 仅返回 `name`、`description`、`source`、`used_in{feature,prompt,endpoint}`，不返回 SKILL.md 正文与服务器绝对路径。
- If 清单文件缺失、JSON 损坏或结构非法，the system shall 返回 200 与 `{skills: [], total: 0}`，不得返回 5xx。
- The system shall 在响应中设置 `Cache-Control: no-cache`。

### R3: 部署独立性

- The system shall 在运行时只读取仓库内 `backend/app/skills_manifest.json`，不得读取 `.codeartsdoer/`。
- The system shall 保证清单文件随 `deploy/Dockerfile` 的 `COPY backend ./backend` 进入生产镜像。

### R4: 验收与文档

- When 全量 `pytest` 执行，the system shall 保持既有用例全绿并新增 ≥6 条覆盖清单与接口的用例。
- When `python scripts/export_openapi.py` 执行，the system shall 在 `docs/api/openapi.json` 中新增 `/api/v1/skills` 路径。
- The system shall 在 `docs/codearts-log/M17-skills-2026-12-02.md` 记录真实验收输出。

## 2. Technical Design

### 2.1 Architecture and Implementation Boundaries

生成期与运行期彻底分离：

- **生成期（开发机 / CI）**：`scripts/gen_skills_manifest.py` 扫描 `.codeartsdoer/skills/*/SKILL.md`，用正则解析 frontmatter，按脚本内写死的 `SKILL_SOURCES` / `SKILL_USAGE` 映射生成 `backend/app/skills_manifest.json`。输出不含任何绝对路径、不含 SKILL.md 正文。
- **运行期（生产镜像）**：`backend/app/api/v1/skills.py` 只读同目录的 `skills_manifest.json`（`Path(__file__).resolve().parents[2] / "skills_manifest.json"`），不 import 也不触碰 `.codeartsdoer/`；清单缺失或损坏时降级为空结果。
- **路由注册**：在 `backend/app/api/v1/__init__.py` include `skills.router`。
- **发布**：清单位于 `backend/` 内，Dockerfile 的 `COPY backend ./backend` 自动带入，无需改 Dockerfile。
- **数据模型**：单一 JSON 清单（结构见 C-MANIFEST-SCHEMA@1），无数据库表、无迁移。
- **非目标**：前端展示页、运行时读取 SKILL.md 正文、登录鉴权、`.codeartsdoer/` 随镜像发布。

### 2.2 Interface Contracts

### C-MANIFEST-SCHEMA@1: 静态 Skill 清单文件结构

- Provider / Consumers: T1 生成器（提供）/ T2 接口（消费）/ T3 测试（消费）; Requirements: R1, R2, R3
- Public surface:
  - 文件路径：`backend/app/skills_manifest.json`，UTF-8，末尾单个换行。
  - 顶层对象，键严格为 `generated_at`（str，ISO 8601、`+08:00`、秒级）与 `skills`（array）。
  - `skills` 按 `name` 升序排列；每个元素键严格为 `name`、`description`、`source`、`used_in`。
  - `source` 取值仅允许 `"fal-ai-community/skills"` 或 `"本项目自建"`。
  - `used_in` 为数组，元素键严格为 `feature`、`prompt`、`endpoint`，三者均为非空字符串。
  - `prompt` 必须是仓库根相对 POSIX 路径（如 `backend/app/agents/prompts/image_agent.md`），禁止以 `/`、盘符或 `..` 开头。
  - `endpoint` 形如 `"POST /api/v1/images/generate"`。
  - 固定白名单六个 Skill 及其映射（生成器写死，与顺序无关，输出时按 name 升序）：

| name | source | used_in（feature / prompt / endpoint） |
| --- | --- | --- |
| commercial | fal-ai-community/skills | 商品主图生成 / backend/app/agents/prompts/image_agent.md / POST /api/v1/images/generate；商品详情图生成 / 同上 prompt / 同上 endpoint；商品场景图生成 / 同上 prompt / 同上 endpoint |
| fal-models-catalog | fal-ai-community/skills | 智能生图模型选型 / backend/app/agents/prompts/image_agent.md / POST /api/v1/images/generate；商品详情图生成 / 同上 / 同上；商品场景图生成 / 同上 / 同上 |
| fal-prompting | fal-ai-community/skills | 商品主图生成 / backend/app/agents/prompts/image_agent.md / POST /api/v1/images/generate；智能生图提示词撰写 / 同上 / 同上；商品场景图生成 / 同上 / 同上 |
| model-routing | fal-ai-community/skills | 智能生图模型选型 / backend/app/agents/prompts/image_agent.md / POST /api/v1/images/generate；商品主图生成 / 同上 / 同上；商品场景图生成 / 同上 / 同上 |
| market-localized-copy | 本项目自建 | 上架文案分市场差异化 / backend/app/agents/prompts/listing.md / POST /api/v1/tasks；商品文案翻译按市场本地化 / backend/app/agents/prompts/translate.md / POST /api/v1/translate |
| translate-materials | 本项目自建 | 5 种材料类型的翻译规范 / backend/app/agents/prompts/translate.md / POST /api/v1/translate |

- Ownership: 提供方 `scripts/gen_skills_manifest.py` 与产物 `backend/app/skills_manifest.json`（T1）；消费方只读，不写：`backend/app/api/v1/skills.py`（T2）、`backend/tests/api/test_v1_m17_skills.py`（T3）。
- Failure semantics: 某白名单 Skill 的 `SKILL.md` 不存在时生成器跳过该条并写 stderr 警告，不生成该 Skill；`.codeartsdoer/skills` 整体缺失时 `skills: []`、`generated_at` 仍存在并写 stderr 警告。
- Interaction semantics / status: READY。清单是只读快照；重复生成不产生重复项，`skills` 只由白名单与源 frontmatter 决定。

### C-SKILLS-API@1: GET /api/v1/skills 公开只读接口

- Provider / Consumers: T2 路由（提供）/ T3 测试（消费）；Requirements: R2, R3
- Public surface:
  - `GET /api/v1/skills`，无鉴权依赖、无请求参数。
  - 成功响应 200，body 为清单内容的字段白名单投影：`{"skills": [{"name","description","source","used_in":[{"feature","prompt","endpoint"}]}], "total": int, "generated_at": str}`；`total == len(skills)`。
  - 运行时仅读取 `Path(__file__).resolve().parents[2] / "skills_manifest.json"`（即 `backend/app/skills_manifest.json`），不得读取 `.codeartsdoer/`。
  - 投影规则：每个 skill 只保留上述 4 键；`used_in` 每条只保留 3 键。绝对路径判定为 `prompt.startswith("/")` **或** `Path(prompt).is_absolute()` **或**匹配 `^[A-Za-z]:[\\\\/]`；命中则丢弃该 `used_in` 条目（Windows 盘符路径与 POSIX `/` 开头路径都必须丢弃）。
  - 条目级容错：skill 非对象、缺 `name`/`description`/`source`/`used_in` 任一键、`used_in` 非数组、或 name/description/source 非字符串时，丢弃该 skill；`used_in` 项非对象、缺 `feature`/`prompt`/`endpoint` 任一键或值不是非空字符串时，丢弃该条目；过滤后 `used_in` 为空的 skill 仍保留（`used_in: []`）。
  - 降级：文件不存在、读取异常、JSON 解析失败、顶层非对象、`skills` 非数组时，返回 200 与 `{"skills": [], "total": 0}`（不含 `generated_at`）；单个条目非法不得导致整体降级。所有响应均带 `Cache-Control: no-cache`。
- Ownership: `backend/app/api/v1/skills.py` 与 `backend/app/api/v1/__init__.py` 的 include 行（T2）；T2 不得创建或修改清单文件。
- Failure semantics: 任何清单问题都不得冒泡为 5xx；接口层捕获后降级为空。
- Interaction semantics / status: READY。接口无状态、每次请求重新读文件，清单更新后下一次请求即可见（配合 no-cache）。

### C-GEN-CLI@1: 生成脚本 CLI 与可导入函数

- Provider / Consumers: T1 脚本（提供）/ T3 测试（消费）; Requirements: R1, R4
- Public surface:
  - 文件：`scripts/gen_skills_manifest.py`（仓库根 `scripts/`）。
  - 常量：`PROJECT_ROOT`（脚本上级目录）、`SKILLS_DIR = PROJECT_ROOT / ".codeartsdoer" / "skills"`、`MANIFEST_PATH = PROJECT_ROOT / "backend" / "app" / "skills_manifest.json"`。
  - 函数：`build_manifest(skills_dir: Path, generated_at: str) -> dict`，返回 C-MANIFEST-SCHEMA@1 结构；`main(argv: list[str] | None = None) -> int`。
  - CLI：无参数 → 生成并写 `MANIFEST_PATH`，返回 0，stdout 打印输出路径。`--check` → 读取现有清单并与 `build_manifest(SKILLS_DIR, "")` 的 `skills` 部分按 `json.dumps(..., ensure_ascii=False, sort_keys=True)` 比较（忽略 `generated_at`）：一致则 0 并打印 `skills manifest is up to date`；文件缺失打印 `skills manifest missing` 到 stderr 并返回 1；不一致打印 `skills manifest is stale` 到 stderr 并返回 1。
  - frontmatter 解析：首个 `---` 与下一个 `---` 之间的行；`name:` / `description:` 取冒号后剩余全文，去除首尾空白，若被成对单/双引号包裹则去掉一层引号。不使用 PyYAML。
  - `generated_at` 由调用方传入；CLI 生成时使用 `datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")`。
- Ownership: `scripts/gen_skills_manifest.py`（T1）；T3 只调用/导入，不修改。
- Failure semantics: 解析失败的 Skill 跳过并 stderr 警告；不得抛出未捕获异常（目录缺失、文件不可读均走空清单/跳过）。
- Interaction semantics / status: READY。仅标准库；`--check` 不写文件。

### 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| --- | --- | --- | --- | --- | --- |
| T1 生成器 | 文件系统 `.codeartsdoer/skills` | `Path.read_text` | 无事务 | 无锁（只读） | 重复生成结果稳定，仅 `generated_at` 变化 |
| T1 生成器 | `backend/app/skills_manifest.json` | `Path.write_text` | 单文件覆盖写 | 无锁（单写者） | 覆盖写幂等，内容由源文件决定 |
| T2 路由 | `backend/app/skills_manifest.json` | `Path.read_text` + `json.loads` | 无事务 | 无锁（只读） | 每次请求重读，失败降级空结果 |
| T3 测试 | T1 脚本 | `importlib` 加载 `build_manifest` / `subprocess --check` | 无事务 | 无锁 | 只读调用，不写仓库文件 |

无未决事项。前端展示页、SKILL.md 正文透出、`.codeartsdoer` 进镜像均明确不在本期范围。