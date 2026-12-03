"""十二张 SQLModel 表：task / task_section / section_revision / compliance_row / compliance_snapshot / chat_message / image_asset / llm_call / compliance_rule / compliance_rule_version / user / session。"""
from typing import Optional

from sqlalchemy import JSON, Column, LargeBinary, Text, UniqueConstraint
from sqlmodel import Field, SQLModel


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
