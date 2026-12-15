"""SQLModel 表集合：task / task_section / section_revision / compliance_row / compliance_snapshot / chat_message / image_asset / llm_call / compliance_rule / compliance_rule_version / user / session 等；M24c 新增 compliance_scan / compliance_change / skill_update_candidate / skill_lifecycle / skill_source_snapshot / skill_update_audit。"""
from typing import Optional

from sqlalchemy import JSON, Column, LargeBinary, Text, UniqueConstraint
from sqlmodel import Field, SQLModel


class WarehouseItem(SQLModel, table=True):
    __tablename__ = "warehouse_item"
    __table_args__ = (UniqueConstraint("owner_id", "scope_key"),)

    owner_id: str = Field(primary_key=True)
    id: str = Field(primary_key=True)
    scope_key: str
    revision: int
    stock: dict = Field(sa_column=Column(JSON, nullable=False))
    forecast: Optional[dict] = Field(default=None, sa_column=Column(JSON, nullable=True))


class SelectionRecord(SQLModel, table=True):
    __tablename__ = "selection_record"

    owner_id: str = Field(primary_key=True)
    kind: str = Field(primary_key=True)
    id: str = Field(primary_key=True)
    payload: dict = Field(sa_column=Column(JSON, nullable=False))


class Task(SQLModel, table=True):
    """任务主表：状态、请求信息、非 section 的结果元数据。"""

    __tablename__ = "task"

    id: str = Field(primary_key=True)
    status: str = "running"
    stage: str = ""
    progress: int = 0
    product: str = ""
    selling_points: str = ""
    params: str = ""
    category: str = ""
    platform: str = ""
    market: str = ""
    languages: list = Field(default_factory=list, sa_column=Column(JSON))
    demo: bool = False
    mode_source: str = ""
    error: str = ""
    needs_review: list = Field(default_factory=list, sa_column=Column(JSON))
    meta_result: dict = Field(default_factory=dict, sa_column=Column(JSON))
    owner_id: str = Field(default="", index=True)
    # M21：软删除时间戳（0 表示未删除）；删除报告只写此字段，不物理删，读取路径据此过滤
    deleted_at: float = Field(default=0.0)
    opportunity_score: Optional[int] = Field(default=None, nullable=True)
    opportunity_reason: str = Field(default="", sa_column=Column(Text))
    opportunity_recommendation: str = Field(default="", sa_column=Column(Text))
    # M24a：工作流版本（1=旧四段流程，2=v2 五段流程含 product）；新建任务由仓储写 2，旧库补列默认 1
    workflow_version: int = Field(default=1)
    # M27：合规核验 review（任务级单值当前状态 {"state", "checks"} 的 JSON 序列化；NULL/脏串读侧按 pending 回退）
    compliance_review_json: Optional[str] = Field(default=None, sa_column=Column(Text))
    created_at: float = 0.0


class TaskSection(SQLModel, table=True):
    """段落内容表：每任务每段一行，承载正文、合规原文与当前版本/时间。"""

    __tablename__ = "task_section"
    __table_args__ = (UniqueConstraint("task_id", "section"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: str = Field(index=True)
    section: str = ""
    content: str = Field(default="", sa_column=Column(Text))
    raw: str = Field(default="", sa_column=Column(Text))
    current_version: int = 0
    updated_at: float = 0.0


class ReportFeedback(SQLModel, table=True):
    """一条报告段落反馈，提交标识用于合并网络重试。"""

    __tablename__ = "report_feedback"

    id: str = Field(primary_key=True)
    task_id: str = Field(index=True, foreign_key="task.id")
    section: str
    rating: str
    comment: str = Field(default="", sa_column=Column(Text))
    created_at: float


class ProductSuggestion(SQLModel, table=True):
    """用户提交的产品建议，独立于报告及段落。"""

    __tablename__ = "product_suggestion"

    id: str = Field(primary_key=True)
    owner_id: str = Field(index=True)
    category: str
    content: str = Field(sa_column=Column(Text, nullable=False))
    created_at: float


class SectionRevision(SQLModel, table=True):
    """段落历史版本表。"""

    __tablename__ = "section_revision"

    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: str = Field(index=True)
    section: str = ""
    version: int = 0
    content: str = Field(default="", sa_column=Column(Text))
    instruction: str = ""
    content_time: float = 0.0


class ComplianceRow(SQLModel, table=True):
    """合规体检结构化行。"""

    __tablename__ = "compliance_row"

    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: str = Field(index=True)
    idx: int = 0
    row_key: str = ""
    item: str = ""
    risk_level: str = ""
    basis: str = ""
    action: str = ""
    need_verify: str = ""
    status: str = "待处理"
    source_ok: bool = True
    # M47：合规风险闭环——业务 risk_id（默认取 row_key）与 7 状态 processing_status
    risk_id: str = ""
    processing_status: str = "pending"


class ManualProcessingVersion(SQLModel, table=True):
    """Append-only decisions attached to the stable compliance row key."""

    __tablename__ = "manual_processing_version"
    __table_args__ = (UniqueConstraint("task_id", "row_key", "request_id"),)

    task_id: str = Field(primary_key=True)
    row_key: str = Field(primary_key=True)
    revision: int = Field(primary_key=True)
    request_id: str
    request_hash: str
    snapshot: dict = Field(sa_column=Column(JSON, nullable=False))


class ComplianceSnapshot(SQLModel, table=True):
    """合规结果不可变快照：一次合规落库对应一行，版本组合 + 当时合规行。"""

    __tablename__ = "compliance_snapshot"

    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: str = Field(index=True)
    section_versions: dict = Field(default_factory=dict, sa_column=Column(JSON))
    rows: list = Field(default_factory=list, sa_column=Column(JSON))
    rules_version: int = 0
    # M27：三检查结果 JSON（{"product"|"insight"|"listing": {...}}），与 section_versions 对应；NULL=未核验
    checks_json: Optional[str] = Field(default=None, sa_column=Column(Text))
    created_at: float = 0.0


class ComplianceRule(SQLModel, table=True):
    """合规规则表（M10 规则库）：四种 kind，带可追溯依据字段。"""

    __tablename__ = "compliance_rule"

    id: str = Field(primary_key=True)  # 由 domain 生成，形如 "rule-<sha1[:16]>"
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
    """规则集版本表：全局单行递增（id=1）。"""

    __tablename__ = "compliance_rule_version"

    id: int = Field(default=1, primary_key=True)  # 单行表
    version: int = 0
    updated_at: float = 0.0


class ChatMessage(SQLModel, table=True):
    """追问对话消息表。"""

    __tablename__ = "chat_message"

    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: str = ""
    section: str = ""
    role: str = ""
    content: str = Field(default="", sa_column=Column(Text))
    created_at: float = 0.0


class ImageReservation(SQLModel, table=True):
    """Short-lived outstanding image slots, not a billing ledger."""
    __tablename__ = "image_reservation"
    id: str = Field(primary_key=True)
    owner_id: str = Field(index=True)
    remaining: int
    expires_at: float


class ImageAsset(SQLModel, table=True):
    """图片资产表（M1b 仅建表，不深度接入）。"""

    __tablename__ = "image_asset"

    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: str = ""
    owner_id: str = Field(default="", index=True)
    kind: str = ""
    scene: str = ""
    storage: str = "local"
    key: str = ""
    demo: bool = False
    created_at: float = 0.0
    # M22：拍照识别原图字节随记录保存（source 记录），读取以 DB 为准
    data: Optional[bytes] = Field(default=None, sa_column=Column(LargeBinary, nullable=True))
    # M26：软删除时间戳（0=未删除；软删保留归属信息，支撑批量删除幂等重试）
    deleted_at: float = 0.0
    # M33：原图格式（png / jpg），决定内容 URL 扩展名与 Content-Type
    format: str = ""
    # M33：私有资产存储键（local: assets/<hex>.png；obs: generated-assets/<hex>.png），
    # 记录实际写入位置；空串表示无外部存储（仅库内 data 字节或旧记录）
    object_key: str = ""


class LlmCall(SQLModel, table=True):
    """LLM 调用记录表（密钥永不落库）。"""

    __tablename__ = "llm_call"

    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: str = ""
    section: str = ""
    capability: str = "text"
    provider: str = ""
    model: str = ""
    prompt_version: str = ""
    latency_ms: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    usage_details: Optional[dict] = Field(default=None, sa_column=Column(JSON, nullable=True))
    status: str = "success"
    error: str = ""
    created_at: float = 0.0

class User(SQLModel, table=True):
    """账号表（M12a）：登录身份与加盐口令哈希，username 唯一。"""

    __tablename__ = "user"

    id: str = Field(primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str = ""
    role: str = "user"
    status: str = "active"  # M25：active | disabled（旧库迁移回填 active）
    version: int = 1  # M25：乐观锁版本（旧库迁移回填 1）
    created_at: float = 0.0


class UserSession(SQLModel, table=True):
    """服务端可撤销会话表（M12a）：只存 token 的 sha256 哈希，绝不落明文。"""

    __tablename__ = "session"

    token_hash: str = Field(primary_key=True)
    user_id: str = Field(index=True)
    created_at: float = 0.0
    expires_at: float = 0.0

class PersonalModelConfig(SQLModel, table=True):
    """普通账号个人模型配置（M15）：按 (user_id, kind) 唯一，密钥加密列只写不读。"""

    __tablename__ = "personal_model_config"
    __table_args__ = (UniqueConstraint("user_id", "kind"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    kind: str = ""
    base_url: str = ""
    model: str = ""
    api_key_enc: str = Field(default="", sa_column=Column(Text))
    created_at: float = 0.0
    updated_at: float = 0.0


class NotificationRead(SQLModel, table=True):
    """通知已读状态（M15）：按 (user_id, notification_id) 唯一，仅记录已读。"""

    __tablename__ = "notification_read"
    __table_args__ = (UniqueConstraint("user_id", "notification_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    notification_id: str = ""
    read_at: float = 0.0


class UpgradeRequest(SQLModel, table=True):
    """套餐升级申请（M15）：同账号同套餐在途申请幂等，request_id 为稳定主键。"""

    __tablename__ = "upgrade_request"
    __table_args__ = (UniqueConstraint("user_id", "plan_id"),)

    request_id: str = Field(primary_key=True)
    user_id: str = Field(index=True)
    plan_id: str = ""
    status: str = "pending"
    created_at: float = 0.0

class CertificateLookup(SQLModel, table=True):
    """证书查询记录（M15）：按账号隔离，record 为官方原始字段或 null，sources 为可回查来源。"""

    __tablename__ = "certificate_lookup"

    id: str = Field(primary_key=True)
    user_id: str = Field(index=True)
    scheme: str = ""
    number: str = ""
    match: str = "unverified"
    validity: str = "unknown"
    checked_at: str = ""
    summary: str = Field(default="", sa_column=Column(Text))
    record: Optional[dict] = Field(default=None, sa_column=Column(JSON, nullable=True))
    sources: list = Field(default_factory=list, sa_column=Column(JSON))
    demo: bool = False
    context_task_id: str = ""
    created_at: float = 0.0


class CertificateReview(SQLModel, table=True):
    """人工复核记录（M15）：按账号隔离，绑定可选 lookup_id 与证面资料快照。"""

    __tablename__ = "certificate_review"

    id: str = Field(primary_key=True)
    user_id: str = Field(index=True)
    lookup_id: str = ""
    outcome: str = ""
    checked_fields: list = Field(default_factory=list, sa_column=Column(JSON))
    source_url: str = ""
    note: str = Field(default="", sa_column=Column(Text))
    certificate: dict = Field(default_factory=dict, sa_column=Column(JSON))
    context_task_id: str = ""
    created_at: float = 0.0

class PlanMembership(SQLModel, table=True):
    """专业版会员权益（M18）：每账号一行；到期在查询时判定，不依赖定时任务。"""

    __tablename__ = "plan_membership"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True, unique=True)
    plan_id: str = ""
    status: str = "none"  # active | expired | none | revoked（M25 允许 revoked）
    starts_at: float = 0.0
    expires_at: float = 0.0
    version: int = 1  # M25：乐观锁版本（不存在记录时按 0，已有行迁移回填 1）
    created_at: float = 0.0


class AuditEvent(SQLModel, table=True):
    """管理操作审计表（M25）：追加写入，无删除/改写入口。

    绝不记录：Cookie、密码哈希、密钥、模型输入输出、账单明细；
    操作原因（reason）为受限内部字段，列表接口不回传。
    """

    __tablename__ = "audit_event"

    id: str = Field(primary_key=True)  # 服务端生成 "audit-" + hex
    occurred_at: str = Field(index=True)  # UTC ISO 8601（秒级 Z）
    actor_id: str = Field(index=True)
    actor_username: str = ""
    action: str = Field(index=True)  # user.enable | user.disable | membership.grant | ...
    target_type: str = ""
    target_id: str = Field(index=True)
    outcome: str = ""  # success | rejected
    request_id: str = ""
    reason: str = Field(default="", sa_column=Column(Text))
    old_value: Optional[dict] = Field(default=None, sa_column=Column(JSON, nullable=True))
    new_value: Optional[dict] = Field(default=None, sa_column=Column(JSON, nullable=True))


class SkillImport(SQLModel, table=True):
    """专业版 Skill 导入记录（M18）：(user_id, digest) 唯一，防并发重复导入。"""

    __tablename__ = "skill_import"
    __table_args__ = (UniqueConstraint("user_id", "digest"),)

    id: str = Field(primary_key=True)  # 服务端生成
    user_id: str = Field(index=True)
    name: str = ""
    description: str = Field(default="", sa_column=Column(Text))
    original_filename: str = ""
    content: str = Field(default="", sa_column=Column(Text))
    digest: str = Field(index=True)
    created_at: float = 0.0


class PlanModelSelection(SQLModel, table=True):
    """专业版 AI 模型选择（M18）：(user_id, capability) 唯一，值为平台模型 ID。"""

    __tablename__ = "plan_model_selection"
    __table_args__ = (UniqueConstraint("user_id", "capability"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    capability: str = ""
    model_id: str = ""
    created_at: float = 0.0

class ComplianceScan(SQLModel, table=True):
    """合规检查扫描（M24c）：状态机 queued→running→succeeded/failed，仅终态写 checked_at。"""

    __tablename__ = "compliance_scan"

    id: str = Field(primary_key=True)  # 形如 "scan-<uuid16>"
    status: str = "queued"
    checked_at: Optional[float] = Field(default=None, nullable=True)
    warnings_json: str = "[]"  # 抓取失败 / LLM 不可用等 warning 文本数组
    applied_keys_json: str = "[]"  # apply 幂等键（排序后的 skill_id 逗号串）列表
    created_at: float = 0.0


class ComplianceChange(SQLModel, table=True):
    """合规变化记录（M24c）：一次扫描核验出的官方来源变化，sources 为可回查官方 HTTPS 来源。"""

    __tablename__ = "compliance_change"

    id: str = Field(primary_key=True)  # 形如 "change-<uuid16>"
    scan_id: str = Field(index=True)
    kind: str = ""  # certification | requirement
    title: str = ""
    summary: str = Field(default="", sa_column=Column(Text))
    market: str = ""
    effective_date: Optional[str] = Field(default=None, nullable=True)  # ISO 日期字符串或 None
    sources_json: str = "[]"  # [{"title": ..., "url": ...}]
    created_at: float = 0.0


class SkillUpdateCandidate(SQLModel, table=True):
    """Skill 候选更新（M24c）：绑定扫描与基准修订号，apply 乐观锁校验通过后迁移为 applied。"""

    __tablename__ = "skill_update_candidate"

    id: str = Field(primary_key=True)  # 形如 "cand-<uuid16>"
    scan_id: str = Field(index=True)
    skill_id: str = ""
    scope: str = ""  # project | import
    revision: int = 1  # 生成时的基准修订号
    summary: str = Field(default="", sa_column=Column(Text))
    change_ids_json: str = "[]"  # 关联的已核验变化 id（候选可直更需非空）
    status: str = "ready"  # ready | review_required | applied | stale
    proposed_patch: str = Field(default="", sa_column=Column(Text))
    applied_at: Optional[float] = Field(default=None, nullable=True)
    applied_by: Optional[str] = Field(default=None, nullable=True)
    created_at: float = 0.0


class SkillLifecycle(SQLModel, table=True):
    """Skill 生命周期（M24c）：(skill_id, scope) 唯一，惰性写入；无行默认 enabled/revision=1。"""

    __tablename__ = "skill_lifecycle"
    __table_args__ = (UniqueConstraint("skill_id", "scope"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    skill_id: str = Field(index=True)
    scope: str = ""  # project | import
    owner_id: str = ""  # scope=import 时为导入所有者，project 为空
    enabled: bool = True
    revision: int = 1
    updated_at: float = 0.0


class SkillSourceSnapshot(SQLModel, table=True):
    """官方来源正文快照（M24c）：按 url 幂等覆盖，哈希比对判定来源是否变化。"""

    __tablename__ = "skill_source_snapshot"

    url: str = Field(primary_key=True)
    content_hash: str = ""
    body_hash: str = ""
    fetched_at: float = 0.0


class SkillUpdateAudit(SQLModel, table=True):
    """Skill 更新审计（M24c，设计补充表）：apply 成功的完整证据链，历史按当时内容与版本回查。"""

    __tablename__ = "skill_update_audit"

    id: str = Field(primary_key=True)  # 形如 "audit-<uuid16>"
    scan_id: str = ""
    candidate_id: str = ""
    skill_id: str = ""
    scope: str = ""
    old_revision: int = 0
    new_revision: int = 0
    old_content: str = Field(default="", sa_column=Column(Text))  # scope=import 时保存旧正文全文
    operator_id: str = ""
    sources_json: str = "[]"
    applied_at: float = 0.0

class WarehouseShipmentLine(SQLModel, table=True):
    """在途货件行（M36）：业务标识 (owner_id, shipment_line_id) 唯一，PUT 幂等替换。

    待收 = shipped_qty - received_qty - cancelled_qty；已收部分以入仓库存快照为准，
    不重复计入在途（handoff「仓位、库存池和在途」）。日期存 ISO 字符串。
    """

    __tablename__ = "warehouse_shipment_line"
    __table_args__ = (UniqueConstraint("owner_id", "shipment_line_id"),)

    owner_id: str = Field(primary_key=True)
    shipment_line_id: str = Field(primary_key=True)
    sku_id: str = Field(index=True)
    from_warehouse: str = ""
    to_warehouse: str = ""
    shipped_qty: int = 0
    received_qty: int = 0
    cancelled_qty: int = 0
    status: str = "in_transit"
    eta_on: Optional[str] = None
    available_on: Optional[str] = None
    source: str = ""
    updated_at: str = ""
    revision: int = 1


class WarehouseInventoryPool(SQLModel, table=True):
    """库存池行（M36）：同一 pool_id 代表同一份实物库存，行按渠道（market/platform）引用。

    多渠道引用同一池时按池去重；allocated_qty 为该渠道明确配额，NULL=未分配（待核对）。
    """

    __tablename__ = "warehouse_inventory_pool"
    __table_args__ = (UniqueConstraint("owner_id", "pool_id", "market", "platform"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: str = Field(index=True)
    pool_id: str = Field(index=True)
    sku_id: str = Field(index=True)
    warehouse: str = ""
    market: str = ""
    platform: str = ""
    actual_qty: int = 0
    reserved_qty: int = 0
    frozen_qty: int = 0
    available_qty: int = 0
    allocated_qty: Optional[int] = None
    transfer_days: Optional[int] = None
    updated_at: str = ""


class WarehousePromotionEvent(SQLModel, table=True):
    """促销活动（M36）：活动日需求倍率进入逐日推演，倒推最晚备货时间。"""

    __tablename__ = "warehouse_promotion_event"
    __table_args__ = (UniqueConstraint("owner_id", "event_id"),)

    owner_id: str = Field(primary_key=True)
    event_id: str = Field(primary_key=True)
    market: str = ""
    platform: str = ""
    sku_ids: list = Field(default_factory=list, sa_column=Column(JSON))
    starts_on: str = ""
    ends_on: str = ""
    lead_time_days: int = 0
    demand_multiplier: str = "1"
    scenario: str = "promotion"
    updated_at: str = ""
    revision: int = 1


# ---------------------------------------------------------------------------
# M47 合规风险闭环：证据 / 整改 / 人工复核 / 时间线
# 与既有 compliance_row（风险行）通过 risk_id 关联；owner_id 做账号隔离。
# ---------------------------------------------------------------------------


class RiskEvidence(SQLModel, table=True):
    """风险证据（M47）：一条风险可关联多条证据；区分用户/外部/AI/人工四类来源。"""

    __tablename__ = "risk_evidence"

    evidence_id: str = Field(primary_key=True)
    owner_id: str = Field(index=True)
    project_id: str = ""
    task_id: str = Field(index=True)
    risk_id: str = Field(index=True)
    evidence_type: str = "user_material"
    evidence_name: str = ""
    evidence_content: str = ""
    source_url: str = ""
    source_type: str = "user"  # user / external / ai / manual
    source_agent: str = ""
    source_file_id: str = ""
    captured_at: str = ""
    source_version: str = ""
    verification_status: str = "unverified"
    created_at: str = ""


class RiskRemediation(SQLModel, table=True):
    """风险整改（M47）：一个风险可有多条整改记录，不覆盖历史。"""

    __tablename__ = "risk_remediation"

    remediation_id: str = Field(primary_key=True)
    owner_id: str = Field(index=True)
    risk_id: str = Field(index=True)
    project_id: str = ""
    task_id: str = Field(index=True)
    handler_id: str = ""
    remediation_action: str = ""
    remediation_notes: str = ""
    attachment_ids: list = Field(default_factory=list, sa_column=Column(JSON))
    remediation_status: str = "draft"  # draft / submitted
    submitted_at: str = ""
    created_at: str = ""
    updated_at: str = ""
    revision: int = 1


class RiskReview(SQLModel, table=True):
    """人工复核（M47）：每次复核独立留痕，支持通过/不通过/补充材料。"""

    __tablename__ = "risk_review"

    review_id: str = Field(primary_key=True)
    owner_id: str = Field(index=True)
    risk_id: str = Field(index=True)
    remediation_id: str = ""
    task_id: str = Field(index=True)
    reviewer_id: str = ""
    review_result: str = ""  # approved / rejected / additional_material
    review_comment: str = ""
    review_evidence_ids: list = Field(default_factory=list, sa_column=Column(JSON))
    reviewed_at: str = ""
    created_at: str = ""


class RiskTimeline(SQLModel, table=True):
    """风险处理时间线（M47）：append-only 操作审计，不可删改。"""

    __tablename__ = "risk_timeline"

    log_id: str = Field(primary_key=True)
    owner_id: str = Field(index=True)
    project_id: str = ""
    risk_id: str = Field(index=True)
    task_id: str = Field(index=True)
    operator_id: str = ""
    operator_type: str = "user"  # user / agent / system
    action_type: str = ""
    old_value: str = ""
    new_value: str = ""
    description: str = ""
    created_at: str = ""


class ComplianceReport(SQLModel, table=True):
    """合规报告（M47）：完整审查/整改/复核三类，持久化 + 版本 + 下载。"""

    __tablename__ = "compliance_report"

    report_id: str = Field(primary_key=True)
    report_type: str = "full"  # full / remediation / review
    project_id: str = ""
    task_id: str = Field(index=True)
    owner_id: str = Field(index=True)
    generated_by: str = ""
    generated_at: str = ""
    report_status: str = "draft"  # passed / blocked
    blocked_reasons: list = Field(default_factory=list, sa_column=Column(JSON))
    file_path: str = ""
    report_version: int = 1
    summary: dict = Field(default_factory=dict, sa_column=Column(JSON))
