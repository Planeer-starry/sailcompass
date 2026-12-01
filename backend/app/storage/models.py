"""八张 SQLModel 表：task / task_section / section_revision / compliance_row / compliance_snapshot / chat_message / image_asset / llm_call。"""
from typing import Optional

from sqlalchemy import JSON, Column, Text, UniqueConstraint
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
    created_at: float = 0.0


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
    kind: str = ""
    scene: str = ""
    storage: str = "local"
    key: str = ""
    demo: bool = False
    created_at: float = 0.0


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
    status: str = "success"
    error: str = ""
    created_at: float = 0.0