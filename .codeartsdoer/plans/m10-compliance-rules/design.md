# 1. Requirements

## 1.1 Requirement Areas

### R1 规则库数据模型与可追溯依据

The system shall 把硬编码在 `backend/app/compliance_words.json` 的合规词库升级为可管理、可追溯依据的规则库。

- The system shall 为每条规则保存 `id`、`kind`、`value`、`platform`、`market`、`category`、`enabled`、`revision` 与依据字段 `source`、`source_url`、`verified`、`verified_at`、`note`。
- `kind` shall 仅取 `banned_word`、`risky_word`、`certification`、`category_risk` 四值。
- 当规则的官方依据已取得并核对通过时，the system shall 置 `verified = true` 并写入 `source_url`。
- 当未取得官方依据时，the system shall 置 `verified = false` 且 `note` 以「待核实：」开头说明缺失内容。
- The system shall 不写入任何未经实际核验的 URL、书名或条款编号。

### R2 既有词库迁移

The system shall 通过独立可执行入口把现有词库逐项迁移为规则，并逐项给出依据。

- When 迁移脚本执行时，the system shall 把 `platforms` 的 `banned` 迁为 `banned_word`、`risky` 迁为 `risky_word`，`certifications` 迁为 `certification`（含 `category` 为空的市场默认规则），`category_risks` 迁为 `category_risk`。
- The system shall 保证迁移可重复执行：已存在的规则（同 kind、同范围、同 value）跳过，不覆盖人工修改。
- When 迁移结束，the system shall 输出新增条数、跳过条数、`verified` 条数与 `unverified` 条数。

### R3 规则库读写 API

The system shall 提供规则库的读取、新建与修改接口，并按权限区分只读与可写。

- When 调用 `GET /api/v1/compliance/rules`，the system shall 返回含停用记录在内的完整规则列表与 `can_edit` 标志。
- While 当前部署处于只读模式，the system shall 对创建与修改返回 403 且 `can_edit = false`。
- When 调用创建接口且 `kind`、`value`、范围字段合法且不重复，the system shall 返回 201 与新规则。
- If 提交字段非法，the system shall 返回 400 并在 `details` 中给出字段路径。
- If 修改时 `expected_revision` 与当前版本不一致，the system shall 返回 409 与 `RULE_REVISION_CONFLICT`。
- If 同 `kind`、同范围、同 `value` 的规则已存在，the system shall 返回 409 与 `RULE_DUPLICATE`。
- If 目标规则不存在，the system shall 返回 404。
- The system shall 在响应中把不适用的范围字段显式为 `null`。

### R4 生成链路接入与规则集版本

The system shall 让「生成报告」与「重新体检」读取启用规则，并保证每次体检固定使用同一规则集版本。

- When 一次体检取规则集时，the system shall 以该次读取的规则集版本号贯穿本次体检的全部规则查询。
- When 合规结果落库时，the system shall 持久化不可变快照并记录该次体检使用的 `rules_version`。
- The system shall 保留既有报告与历史快照的原体检结果，新规则不得追溯改写旧结果。
- The system shall 延续既有默认覆盖顺序：平台禁用词 → 平台风险词 → 市场认证 → 类目风险。
- While 规则库中不存在适用于该产品/平台的启用规则，the system shall 回退到 `compliance_words.json` 的既有行为。

### R5 验收与文档

The system shall 提供可执行验收证据。

- The system shall 保持既有 332 个用例全部通过，并新增不少于 20 个覆盖 CRUD、版本冲突、重复、权限、迁移幂等与规则接入的用例。
- The system shall 提供独立迁移入口 `scripts/migrate_compliance_rules.py`。
- The system shall 通过 `python scripts/export_openapi.py` 更新契约文件，且不改动前端。
- The system shall 在 `docs/codearts-log/` 写入含迁移统计与依据清单的里程碑日志。

# 2. Technical Design

## 2.1 Architecture and Implementation Boundaries

- 存储层：`backend/app/storage/models.py` 新增 `ComplianceRule` 与 `ComplianceRuleVersion` 两张表；`ComplianceSnapshot` 增加 `rules_version: int = 0`。`backend/app/storage/repository.py` 在 `TaskRepository` Protocol 及各实现中新增规则读写与版本方法。
- 领域层：新增 `backend/app/domain/rules.py` 承担字段校验、稳定 ID 生成、重复判定、规则 CRUD 编排与启停筛选；`backend/app/domain/tools.py` 改为优先读取规则库，规则库无适用规则时回退 `compliance_words.json`。
- 接口层：新增 `backend/app/api/v1/compliance_rules_v1.py` 三个端点；`backend/app/api/v1/__init__.py` 注册路由；`backend/app/settings.py` 增加只读开关。
- 链路层：`backend/app/domain/pipeline.py`、`backend/app/domain/compliance.py`、`backend/app/demo/builder.py` 在体检时取一次规则集并把 `rules_version` 写入快照。
- 迁移与依据：`scripts/migrate_compliance_rules.py` + `backend/app/compliance_rule_sources.json`（依据映射）。依据真实性以本机实测为准，白名单见 §2.2 C-MIGRATION@1。
- 不改前端：`frontend/src/views/ComplianceRules.vue` 与 `frontend/src/api/endpoints/complianceRules.ts` 已就绪，字段集与 §2.2 C-RULE-API@1 一致。
- 不在本次范围：规则删除、审计日志界面、规则库分页、前端依依据字段展示。

## 2.2 Interface Contracts

### C-RULE-STORE@1: 规则存储与规则集版本

- Provider / Consumers: 存储层（T1）；消费者为 `backend/app/domain/rules.py`（T2）、`backend/app/api/v1/compliance_rules_v1.py`（T3，间接经 domain）、`backend/app/domain/pipeline.py` 与 `backend/app/domain/compliance.py`（T4）。Requirements: R1, R4
- Public surface（exact）:
  - `backend/app/storage/models.py`
    ```python
    class ComplianceRule(SQLModel, table=True):
        __tablename__ = "compliance_rule"
        id: str = Field(primary_key=True)          # 由 domain 生成，形如 "rule-<sha1[:16]>"
        kind: str = ""
        value: str = ""
        platform: Optional[str] = None
        market: Optional[str] = None
        category: Optional[str] = None
        enabled: bool = True
        revision: int = 1
        source: str = ""
        source_url: str = ""
        verified: bool = False
        verified_at: float = 0.0
        note: str = ""
        created_at: float = 0.0
        updated_at: float = 0.0

    class ComplianceRuleVersion(SQLModel, table=True):
        __tablename__ = "compliance_rule_version"
        id: int = Field(default=1, primary_key=True)   # 单行表
        version: int = 0
        updated_at: float = 0.0
    ```
  - `ComplianceSnapshot` 追加字段 `rules_version: int = 0`（默认 0，历史行保持原值）。
  - `TaskRepository` Protocol 新增：
    ```python
    def list_compliance_rules(self) -> list[dict]: ...        # 全部规则（含停用），按 (kind, platform, market, category, value) 升序
    def get_compliance_rule(self, rule_id: str) -> Optional[dict]: ...
    def create_compliance_rule(self, rule: dict) -> dict: ...  # id 已存在则抛 ValueError("RULE_DUPLICATE")
    def update_compliance_rule(self, rule_id: str, patch: dict, expected_revision: int) -> Optional[dict]: ...
    def get_rules_version(self) -> int: ...
    def bump_rules_version(self) -> int: ...                   # 原子 +1 并返回新值
    def add_compliance_snapshot(self, task_id: str, section_versions: dict, rows: list, rules_version: int = 0) -> int: ...
    ```
- 返回 dict 形状（Memory 与 Sql 必须一致，键名英文、值为原始值）：
  `{"id","kind","value","platform","market","category","enabled","revision","source","source_url","verified","verified_at","note","created_at","updated_at"}`
- 语义：
  - `create_compliance_rule`：写入前把 `id` 视为唯一键；冲突抛 `ValueError("RULE_DUPLICATE")`。成功后在同一事务内 `bump_rules_version()`，返回写入后的完整 dict（`revision=1`，`created_at==updated_at==time.time()`）。
  - `update_compliance_rule`：若规则不存在返回 `None`；若 `expected_revision != 当前 revision` 返回 `None`（由 domain 区分二者，见 C-RULE-DOMAIN@1）；成功后 `revision = 当前+1`、`updated_at` 刷新、`bump_rules_version()`，返回新 dict。
  - `bump_rules_version`：单行 upsert，初始 0，返回 `version+1`；并发下由数据库唯一主键保证只有一行。
  - `add_compliance_snapshot`：新增 `rules_version` 关键字参数，默认 0；写入快照行时原样保存；快照仍然只增不改。
  - `list_compliance_rules` 不返回 `ComplianceRuleVersion` 行。
- Ownership: T1 独占 `backend/app/storage/models.py`、`backend/app/storage/repository.py`。其他任务不得修改这两个文件；消费者调用上述方法并由自身文件承担编排。
- Failure semantics: 存储层不抛业务异常，只抛 `ValueError("RULE_DUPLICATE")` 表示主键冲突；版本冲突与不存在均以 `None` 表达，供 domain 转换为 409/404。
- Interaction semantics / status: READY

### C-RULE-DOMAIN@1: 规则校验、重复判定与 CRUD 编排

- Provider / Consumers: `backend/app/domain/rules.py`（T2）。消费者：`backend/app/api/v1/compliance_rules_v1.py`（T3）、`scripts/migrate_compliance_rules.py`（T5）、`backend/app/domain/pipeline.py` 与 `backend/app/domain/compliance.py`（T4）。Requirements: R1, R2, R3, R4
- Public surface（exact，模块路径 `backend/app/domain/rules.py`）:
  ```python
  RULE_KINDS: tuple[str, ...] = ("banned_word", "risky_word", "certification", "category_risk")

  class RuleValidationError(ValueError):
      def __init__(self, details: dict[str, str]): ...   # details: 字段路径 -> 中文原因

  class DuplicateRuleError(Exception): ...
  class RevisionConflictError(Exception): ...
  class RuleNotFoundError(Exception): ...

  def normalize_rule_fields(payload: dict) -> dict
      # 返回 {"kind","value","platform","market","category","enabled"}
  def rule_id_for(kind: str, value: str, platform: str | None, market: str | None, category: str | None) -> str
  def duplicate_key(kind: str, value: str, platform: str | None, market: str | None, category: str | None) -> str
  def list_rules() -> list[dict]
  def create_rule(payload: dict) -> dict
  def update_rule(rule_id: str, payload: dict) -> dict
  def active_ruleset() -> dict          # {"version": int, "rules": list[dict]}
  ```
- `normalize_rule_fields` 精确规则（校验失败抛 `RuleValidationError(details)`）：
  - `kind`：必须为 `RULE_KINDS` 之一，否则 `details["kind"] = "kind 必须是 banned_word/risky_word/certification/category_risk"`。
  - `value`：`str(payload.get("value") or "").strip()`，长度 1–120，否则 `details["value"] = "value 去空白后需为 1-120 字符"`。
  - `platform`/`market`/`category`：`None` 或空串归一为 `None`；非空则 `strip()` 后长度 1–100，否则对应字段 `details[字段] = "<字段> 去空白后需为 1-100 字符"`。
  - 范围必填与置空（校验顺序：kind → value → 范围长度 → 范围适用范围）：
    - `banned_word`/`risky_word`：`platform` 必填，`market`、`category` 必须归一为 `None`。
    - `certification`：`market` 必填，`platform` 必须为 `None`，`category` 可空。
    - `category_risk`：`category` 必填，`platform`、`market` 必须为 `None`。
    - 缺失必填 → `details[字段] = "该 kind 需要 <字段> 字段"`；出现不适用字段 → `details[字段] = "该 kind 不适用 <字段> 字段"`。
  - `enabled`：缺失视为 `True`；必须能 `bool()` 化为 bool（`None` 视为 `True`）。
  - 返回值中不适用的范围字段一律为 `None`。
- `rule_id_for`：`"rule-" + hashlib.sha1(f"{kind}|{platform or ''}|{market or ''}|{category or ''}|{value}".encode("utf-8")).hexdigest()[:16]`。
- `duplicate_key`：`f"{kind}|{platform or ''}|{market or ''}|{category or ''}|{value}"`（值与范围在调用前已归一）。
- `create_rule(payload)`：`normalize_rule_fields` 透传可选依据字段（`source`、`source_url`、`verified`、`verified_at`、`note`，缺失取默认 `""/""/False/0.0/""`）→ 若 `duplicate_key` 已存在于 `list_rules()` 则抛 `DuplicateRuleError` → `id = rule_id_for(...)` → `repo.create_compliance_rule({...})` → 返回 rule dict。重复判定以 `list_rules()` 在调用时刻的快照为准。
- `update_rule(rule_id, payload)`：先 `repo.get_compliance_rule(rule_id)`，为 `None` 抛 `RuleNotFoundError`；`expected_revision` 必须为 int 且与当前 `revision` 相等，否则抛 `RevisionConflictError`（缺失或非 int 同样抛 `RevisionConflictError`）；`normalize_rule_fields` 后按新的 `duplicate_key` 在 `list_rules()` 中排除自身查重，命中抛 `DuplicateRuleError`；`repo.update_compliance_rule(rule_id, normalized, expected)` 返回 `None` 时抛 `RevisionConflictError`（并发冲突）；`id` 不变，依据字段保持原值（PATCH 不修改 `source`/`source_url`/`verified`/`verified_at`/`note`）。
- 幂等/边界：同一 payload 连续 `create_rule` 第二次抛 `DuplicateRuleError`，不产生第二行；`update_rule` 用 `expected_revision` 乐观锁，重复提交同版本第二次必抛 `RevisionConflictError`。
- Ownership: T2 独占 `backend/app/domain/rules.py` 与 `backend/app/domain/tools.py`。
- Interaction semantics / status: READY

### C-RULESET-CONSUMER@1: 规则驱动的词库查询（含回退）

- Provider / Consumers: `backend/app/domain/tools.py`（T2）；消费者 `backend/app/domain/pipeline.py`、`backend/app/domain/compliance.py`、`backend/app/demo/builder.py`（T4）。Requirements: R4
- Public surface（exact）：
  ```python
  # backend/app/domain/tools.py
  def check_text(text, platform="", ruleset=None) -> dict
  def certifications_for(market, category, ruleset=None) -> list[str]
  def category_risks(category, ruleset=None) -> list[str]
  ```
  `ruleset` 形状为 `{"version": int, "rules": list[dict]}`（即 `active_ruleset()` 的返回值）；`None` 表示函数内部自行取一次 `active_ruleset()`。
- 行为：
  - `check_text`：只在 `ruleset` 中存在 `enabled=True` 且 `kind in ("banned_word","risky_word")` 且 `platform` 等于入参 `platform`（入参空则视为 `"其他"`）的规则时改用规则库；命中集合按「先全部 `banned_word` 命中，再全部 `risky_word` 命中」排列，`hits` 元素仍为 `{"word","level"}`，`level` 取 `"banned"`/`"risky"`；`version` 返回 `str(ruleset["version"])`。无适用规则时整体回退现有 `compliance_words.json` 逻辑（含 `platforms["其他"]` 回退），返回值结构不变（`version` 取 JSON 的 `version`）。
  - `certifications_for`：仅在 `ruleset` 中存在 `kind == "certification"`、`enabled=True`、`market` 匹配（精确匹配优先；否则 `market` 包含/被包含匹配；否则回退 `"全球市场"`）的规则时改用规则库；同市场内 `category` 精确匹配优先，其次取 `category is None` 的市场默认规则；若该市场无任何启用认证规则，回退 `compliance_words.json`（含 `default` 与 `["按目标国确认"]` 兜底）。返回值始终为 `list[str]`，去重并保持规则库返回顺序。
  - `category_risks`：仅在存在 `kind == "category_risk"`、`enabled=True`、`category` 精确相等的规则时改用规则库；否则回退 JSON。
- 覆盖顺序（不可变）：平台禁用词 → 平台风险词 → 市场认证 → 类目风险；`check_text` 内部即为 banned 先于 risky。
- Ownership: T2 独占 `backend/app/domain/tools.py`；T4 只在自身文件中调用以上函数。
- Interaction semantics / status: READY

### C-RULE-API@1: 规则库 HTTP 接口与权限

- Provider / Consumers: `backend/app/api/v1/compliance_rules_v1.py`（T3）；消费者为前端 `frontend/src/api/endpoints/complianceRules.ts`（不改动）与验收脚本。Requirements: R3
- Public surface（exact）:
  - `GET /api/v1/compliance/rules` → 200 `{"rules": [Rule], "can_edit": bool}`；`rules` 为 `list_rules()` 结果（含停用）。
  - `POST /api/v1/compliance/rules` → 201 `{"rule": Rule}`。
  - `PATCH /api/v1/compliance/rules/{rule_id}` → 200 `{"rule": Rule}`。
  - `Rule` = C-RULE-STORE@1 的返回 dict，字段全含。
  - 请求体模型放在 `backend/app/api/v1/schemas.py`：
    ```python
    class RuleWriteRequest(BaseModel):
        kind: str | None = None
        value: str | None = None
        platform: str | None = None
        market: str | None = None
        category: str | None = None
        enabled: bool | None = None
        expected_revision: int | None = None
    ```
  - 只读开关：`backend/app/settings.py` 增加 `compliance_rules_read_only: bool`，取环境变量 `COMPLIANCE_RULES_READONLY`，仅 `"1"/"true"/"yes"`（忽略大小写与空白）为只读，默认 `False`。`can_edit = not get_settings().compliance_rules_read_only`。
- 错误映射（统一走 `ApiError`，`_error_body` 结构）：
  - `RuleValidationError` → 400 `VALIDATION_ERROR`，`message = "规则字段不合法"`，`details` 为 `dict[str, str]`（字段路径 → 原因）。
  - `DuplicateRuleError` → 409 `RULE_DUPLICATE`，`message = "已存在同类型、同范围的规则"`。
  - `RevisionConflictError` → 409 `RULE_REVISION_CONFLICT`，`message = "规则已被其他人修改，请刷新后重试"`。
  - `RuleNotFoundError` → 404 `NOT_FOUND`，`message = "规则不存在"`。
  - 只读模式下 POST/PATCH → 403 `FORBIDDEN`，`message = "当前为只读模式，无法修改合规规则"`。
- Ownership: T3 独占 `backend/app/api/v1/compliance_rules_v1.py`、`backend/app/api/v1/schemas.py`、`backend/app/api/v1/__init__.py`、`backend/app/settings.py`。
- Failure semantics: 端点不吞异常；403 判定在调用 domain 之前完成；`details` 中不得包含请求原文以外的敏感内容。
- Interaction semantics / status: READY

### C-SNAPSHOT-RULES-VERSION@1: 体检规则集版本固定与快照引用

- Provider / Consumers: `backend/app/domain/pipeline.py`、`backend/app/domain/compliance.py`、`backend/app/demo/builder.py`（T4）。Requirements: R4
- Public surface（exact）:
  - `backend/app/domain/pipeline.py`：`def write_compliance_snapshot(task_id: str, rules_version: int = 0) -> None`，内部调用 `repo.add_compliance_snapshot(task_id, section_versions, repo.get_compliance_rows(task_id), rules_version=rules_version)`。
  - `backend/app/demo/builder.py`：`def build_demo_result(info, ruleset=None)`；内部 `tools.certifications_for(market_name, category_name, ruleset)`、`tools.check_text(listing, platform_name, ruleset)`。
  - `backend/app/domain/compliance.py`：`recheck_compliance_business(task_id: str, demo: bool, cfg=None) -> dict` 签名不变，内部在调用 `compliance_check` 前取一次 `ruleset = active_ruleset()` 并 `tools.check_text(..., ruleset=ruleset)`，落库快照时传 `rules_version=ruleset["version"]`。
- 语义：
  - 一次体检只取一次 `active_ruleset()`，`word_result` 与快照 `rules_version` 必须来自同一次读取。
  - 生成链路与重新体检都写新快照，既有快照行与既有 `compliance_row` 不被改写。
  - `run_demo_pipeline` 与 `run_pipeline` 的合规段都必须在段内取本次 `ruleset`。
- Ownership: T4 独占 `backend/app/domain/pipeline.py`、`backend/app/domain/compliance.py`、`backend/app/demo/builder.py`。
- Interaction semantics / status: READY

### C-MIGRATION@1: 词库迁移与依据映射

- Provider / Consumers: `scripts/migrate_compliance_rules.py` 与 `backend/app/compliance_rule_sources.json`（T5）。Requirements: R1, R2
- Public surface（exact）:
  - 入口：`python scripts/migrate_compliance_rules.py`（从仓库根执行），`sys.path.insert(0, <repo>/backend)`；调用 `init_db()` 后使用 `get_repository()` 与 `app.domain.rules`。
  - 数据源：`backend/app/compliance_words.json`（既有词库）与 `backend/app/compliance_rule_sources.json`（依据映射，本任务新建）。
  - `compliance_rule_sources.json` 形状：
    ```json
    {
      "by_platform": {"<platform>": {"source": str, "source_url": str, "verified": bool, "note": str}},
      "by_value": {"<kind>::<value>": {"source": str, "source_url": str, "verified": bool, "note": str}},
      "by_certification": {"<认证名>": {"source": str, "source_url": str, "verified": bool, "note": str}},
      "by_category_risk": {"<category>::<value>": {...}},
      "defaults": {"banned_word": {...}, "risky_word": {...}, "certification": {...}, "category_risk": {...}}
    }
    ```
    查找顺序：`category_risk` 先 `by_category_risk["<category>::<value>"]`、再 `defaults.category_risk`；`banned_word`/`risky_word` 先 `by_value["<kind>::<value>"]`、再 `by_platform[platform]`、再 `defaults.<kind>`；`certification` 先 `by_certification[value]`、再 `defaults.certification`。
  - 迁移生成规则：`platforms[p].banned[*]` → `kind=banned_word, platform=p`；`platforms[p].risky[*]` → `kind=risky_word, platform=p`；`certifications[m][cat]` 中 `cat == "default"` → `kind=certification, market=m, category=None`，其余 `cat` → `category=cat`；`category_risks[c][*]` → `kind=category_risk, category=c`。
  - 幂等：以 `duplicate_key` 与 `list_rules()` 比对，存在即跳过（不调用 `create_rule`，不覆盖人工修改）。规则 `id` 由 `rule_id_for()` 生成。
  - 输出（stdout，单行汇总 + 明细各一行）：`迁移完成：新增 X 条，已存在跳过 Y 条；verified Z 条 / unverified W 条`，随后输出 `unverified 清单：<kind>::<value>` 每行一条。
  - 退出码：成功 0；异常打印中文原因并以非 0 退出。
- 依据真实性白名单（仅以下 URL 允许 `verified=true`，且仅用于下列规则）：
  | URL | 允许标记的规则 |
  | --- | --- |
  | `https://single-market-economy.ec.europa.eu/single-market/ce-marking_en` | 认证 `CE` |
  | `https://environment.ec.europa.eu/topics/chemicals/reach-regulation_en` | 认证 `REACH` |
  | `https://environment.ec.europa.eu/topics/waste-and-recycling/rohs-directive_en` | 认证 `RoHS` |
  | `https://www.gov.uk/guidance/using-the-ukca-marking` | 认证 `UKCA` |
  | `https://www.meti.go.jp/english/policy/economy/consumer/pse/index.html` | 认证 `PSE` |
  | `https://www.gesetze-im-internet.de/lfgb/` | 认证 `LFGB` |
  | `https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15` | 认证 `FCC`；类目风险 `3C电子::无线认证` |
  
  其余全部 `verified=false`：`source` 填已识别的法规/机构/政策名称（事实名称，不得虚构条款号），`source_url` 留空字符串，`note` 以「待核实：」开头写明缺什么（例：平台政策页需登录、监管机构站点不可公开访问、未取得可核验的官方原文链接）。
- Ownership: T5 独占 `scripts/migrate_compliance_rules.py`、`backend/app/compliance_rule_sources.json`。
- Interaction semantics / status: READY

## 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| API POST/PATCH（T3） | domain rules.py（T2） | `create_rule` / `update_rule` | 不共享事务：domain 校验+查重先做，写库在 repository 内部单事务 | 先读规则集快照再写单行，无跨表锁 | 重复提交由 `duplicate_key` + 主键冲突拒绝；修改由 `expected_revision` 拒绝 |
| API GET（T3） | domain rules.py（T2） | `list_rules` | 只读 | 无 | 幂等 |
| domain rules.py（T2） | repository（T1） | `list_compliance_rules` / `get_compliance_rule` / `create_compliance_rule` / `update_compliance_rule` | 单行写 + 同一事务内 `bump_rules_version` | 先写 `compliance_rule` 行，再 upsert `compliance_rule_version`，固定顺序避免死锁 | `create` 主键冲突抛 `ValueError`；`update` 以 revision 条件更新 |
| pipeline / compliance / demo builder（T4） | domain rules.py（T2） | `active_ruleset` | 只读一次并复用 | 无 | 同一体检内版本固定 |
| pipeline / compliance / demo builder（T4） | domain tools.py（T2） | `check_text` / `certifications_for` / `category_risks` | 纯计算 | 无 | 幂等（同一 ruleset 同一输入同一输出） |
| pipeline / compliance（T4） | repository（T1） | `add_compliance_snapshot(..., rules_version=...)` | 单行插入 | 无 | 每次体检追加一行，不改旧行 |
| 迁移脚本（T5） | domain rules.py（T2） | `list_rules` / `create_rule` / `rule_id_for` / `duplicate_key` | 逐条校验后单行写 | 同上 | 以 `duplicate_key` 跳过已存在条目 |

Open decisions（已收敛）：
- 权限模型：项目无用户体系，只用 `COMPLIANCE_RULES_READONLY` 环境变量区分只读/可写，默认可写；不做角色系统。
- 规则集版本：全局单行递增（`ComplianceRuleVersion.id=1`），不做每规则集分支版本。
- 快照回填：历史 `ComplianceSnapshot` 的 `rules_version` 保持 0，不追溯。
- 规则库为空时的行为：沿用 `compliance_words.json`，保证既有 332 用例与老报告不受影响。