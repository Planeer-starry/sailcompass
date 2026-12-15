"""API 请求模型与任务响应模型（M24a 起新增任务响应模型）。"""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ...domain.usage import UsageSection


class GenerateRequest(BaseModel):
    """生成请求：产品六字段，产品名称必填"""
    product: str
    selling_points: str = ""
    params: str = ""
    category: str = ""
    platform: str = ""
    market: str = ""
    languages: list[str] = []


def generate_to_info(req: GenerateRequest) -> dict:
    """请求模型转 info dict（契约六字段）"""
    return {
        "product": req.product.strip(),
        "selling_points": req.selling_points.strip(),
        "params": req.params.strip(),
        "category": req.category.strip(),
        "platform": req.platform.strip(),
        "market": req.market.strip(),
        "languages": req.languages,
    }


class ChatRequest(BaseModel):
    """追问请求：某个任务某个 Tab 的一句提问"""
    task_id: str
    tab: str
    question: str


class AskRequest(BaseModel):
    """首页自由问答请求：问题 + 前端维护的最近对话历史"""
    question: str
    history: list[dict] = []
    attachment_text: str = Field(default="", max_length=8000)


class TranslateRequest(BaseModel):
    """05 多语翻译请求：材料类型 + 原文 + 目标语言 + 可选术语/市场/平台

    M38：market_style 为可选文案风格（benefit/evidence/usage/lifestyle），
    必须与 market 配对使用；省略走现有逻辑。
    """
    text: str = ""
    doc_type: str = "商品上架文案"
    languages: list[str] = []
    terms: str = ""
    market: str = ""
    platform: str = ""
    market_style: str = ""


class ReviseRequest(BaseModel):
    task_id: str
    section: str
    instruction: str


class RevisionDeleteRequest(BaseModel):
    versions: list[int] = []


class RecheckRequest(BaseModel):
    task_id: str


class TestConfigRequest(BaseModel):
    """连通测试请求：不落盘、不记录密钥"""
    base_url: str = ""
    api_key: str = ""
    model: str = ""


class LoginRequest(BaseModel):
    """登录请求：用户名去首尾空白，密码原样校验（长度在路由层校验）。"""
    username: str = ""
    password: str = ""


class RegisterRequest(BaseModel):
    """注册请求只接收用户名与密码。"""

    model_config = ConfigDict(extra="forbid")
    username: str
    password: str


class GenerateImageRequest(BaseModel):
    """02 生图请求：商品主图 / 详情长图 / 场景图，可带描述和参考图

    M38：market / market_style 为可选分市场风格（studio/detail/soft/context），
    market_style 必须与 market 配对；同一请求内所有图共享同一风格。
    """
    product: str
    scene: str = "outdoor"
    description: str = ""
    image_kind: str = "scene"
    reference_image: str = ""
    source_asset_id: str = ""
    auto_source: bool = False
    count: int = 1
    market: str = ""
    market_style: str = ""


class ParseIntentRequest(BaseModel):
    """一句话需求描述"""
    text: str = ""

class TaskCreateRequest(GenerateRequest):
    """M3a v1 创建任务请求：字段与旧 GenerateRequest 一致，product 必填"""


class RetryRequest(BaseModel):
    """M8b v1 重试请求：from_stage 可选，缺省时按失败段或任务当前 stage 恢复"""
    from_stage: str | None = None


class ComplianceStatusRequest(BaseModel):
    """M3a v1 合规处理状态：待处理 / 已整改 / 不适用 / 已确认"""
    status: str


class ExportRequest(BaseModel):
    """M3a v1 导出请求：格式 + 可选章节过滤 + 可选内容覆盖 + 可选段落版本"""
    format: str = "docx"
    sections: list[str] = []
    contents: dict = {}
    versions: dict[str, int] = {}

class SectionPatchRequest(BaseModel):
    """M4a v1 段落改写：优先 instruction（模型改写），仅 content 时直接替换"""
    instruction: str = ""
    content: str | None = None
    original: str | None = Field(default=None, max_length=120_000)


class RevisionVersionsRequest(BaseModel):
    """M4a v1 删除历史版本：要删除的版本号列表"""
    versions: list[int] = []


class ChatV1Request(BaseModel):
    """M4a v1 追问请求：section 缺省 insight；M26 起支持 product（工作流 v2 的产品分析段）"""
    section: str | None = Field(
        default="insight",
        description="追问段落：product / insight / listing / compliance / quality，缺省 insight",
    )
    question: str = ""
    attachment_text: str = Field(default="", max_length=8000)


class BatchDeleteImagesRequest(BaseModel):
    """M26 v1 图集批量删除请求：ids 接收 1-60 个正整数，可去重；格式校验在路由层统一 400。"""
    ids: Any = None

class ComparisonProductModel(BaseModel):
    """M8a v1 竞品产品：字段类型宽松，业务校验交给 domain"""
    name: str = ""
    quote: dict | None = None
    specs: str | None = None
    selling_points: str | None = None
    source_url: str | None = None


class CompetitorImportRequest(BaseModel):
    """M8a v1 竞品链接导入：只收 url"""
    url: str = ""


class ReportContext(BaseModel):
    task_id: str


class CompetitorCompareRequest(BaseModel):
    """M8a v1 竞品对比：自家产品 + 1–4 个竞品 + 是否追加 AI 分析"""
    own_product: ComparisonProductModel = ComparisonProductModel()
    competitors: list[ComparisonProductModel] = []
    analyze: bool = True
    report_context: ReportContext | None = None


class CostAmount(BaseModel):
    currency: str
    amount_micros: int


class UsageTotals(BaseModel):
    calls: int
    input_tokens: int | None
    output_tokens: int | None
    unpriced_calls: int
    costs: list[CostAmount]


class SectionUsage(UsageTotals):
    section: UsageSection | None


class TaskUsageResponse(BaseModel):
    demo: bool
    totals: UsageTotals
    breakdown: list[SectionUsage]

class RuleWriteRequest(BaseModel):
    """M10 规则库写入请求：字段宽松，业务校验与归一交给 domain.rules"""
    kind: str | None = None
    value: str | None = None
    platform: str | None = None
    market: str | None = None
    category: str | None = None
    enabled: bool | None = None
    expected_revision: int | None = None

class PersonalModelPutRequest(BaseModel):
    """M15 个人模型配置写入：api_key 只写不读，可省略表示沿用已存密钥。"""
    base_url: str = ""
    model: str = ""
    api_key: str | None = None


class UpgradeRequestModel(BaseModel):
    """M15 套餐升级申请：plan_id 取内置套餐 id。"""
    plan_id: str = ""

class BrandBriefModel(BaseModel):
    """M15 品牌运营 brief：字符串字段宽松，业务校验交给 domain.brand_operations。"""
    product: str = ""
    brand: str = ""
    market: str = ""
    channel: str = ""
    goal: str = "launch"
    days: int = 30
    notes: str = ""


class BrandRevisionModel(BaseModel):
    """M15 品牌运营续改：指令 + 上一版完整成稿。"""
    instruction: str = ""
    previous_plan: str = ""


class BrandPlanRequest(BaseModel):
    """M15 品牌运营生成请求：brief 必填，revision 可选。"""
    brief: BrandBriefModel = Field(default_factory=BrandBriefModel)
    revision: BrandRevisionModel | None = None


class BrandPlanExportRequest(BaseModel):
    """M24b 品牌运营方案导出请求：format 决定渲染目标，内容校验交给 domain.brand_operations。"""
    format: Literal["docx", "pdf"]
    product: str = ""
    plan_markdown: str = ""
    demo: bool = False


class CertificateFieldsModel(BaseModel):
    """M15 证书字段：空串表示缺失，业务校验交给 domain.certificates。"""
    scheme: str = "other"
    number: str = ""
    issuer: str = ""
    holder: str = ""
    model: str = ""
    issued_on: str = ""
    expires_on: str = ""


class CertificateContextModel(BaseModel):
    """M15 证书核验可选报告上下文。"""
    task_id: str = ""


class CertificateVerifyRequest(BaseModel):
    """M15 证书联网查询请求。"""
    certificate: CertificateFieldsModel = Field(default_factory=CertificateFieldsModel)
    context: CertificateContextModel | None = None


class CertificateReviewRequest(BaseModel):
    """M15 人工复核记录请求。"""
    certificate: CertificateFieldsModel = Field(default_factory=CertificateFieldsModel)
    context: CertificateContextModel | None = None
    lookup_id: str | None = None
    outcome: str = "inconclusive"
    checked_fields: list[str] = Field(default_factory=list)
    source_url: str = ""
    note: str = ""

class SalesForecastRequest(BaseModel):
    """M15 销量预测请求：市场/渠道必填，周期 30/60/90，关键词可空。"""
    market: str = ""
    platform: str = ""
    horizon_days: int = 30
    query: str = ""

class PlanModelSelectionRequest(BaseModel):
    """M18 专业版 AI 模型选择：selections 三键 text/vision/image，值为 model_id 或 null。"""
    selections: dict = {}

# ---------------------------------------------------------------------------
# M24a 任务响应模型：字段精确覆盖现有响应键 + workflow_version（FastAPI 过滤不丢字段）
# ---------------------------------------------------------------------------

class TaskBriefOut(BaseModel):
    """任务轻量视图：创建 / 重试后的即时快照"""
    id: str
    status: str
    stage: str
    progress: int
    error: str
    created: float
    info: dict
    workflow_version: int


class TaskCreateOut(BaseModel):
    """创建任务响应"""
    task: TaskBriefOut


class TaskRetryOut(BaseModel):
    """重试任务响应"""
    task: TaskBriefOut
    from_stage: str


class TaskListItemOut(BaseModel):
    """任务列表项"""
    id: str
    status: str
    stage: str
    progress: int
    created: float
    info: dict
    error: str
    demo: bool
    workflow_version: int


class TaskListOut(BaseModel):
    """任务列表响应"""
    tasks: list[TaskListItemOut]


class TaskDetailData(BaseModel):
    """详情响应 task 对象字段（product 空段占位 + workflow_version）"""
    id: str
    status: str
    stage: str
    progress: int
    error: str
    created: float
    info: dict
    opportunity_score: int | None
    opportunity_recommendation: str
    # M28（C-OPENAPI@1）：v2 任务为四段（product/insight/listing/compliance，无 quality），
    # v1 任务另含 quality 段
    sections: dict[str, str] = Field(
        description="段落正文：v2 任务为 product/insight/listing/compliance 四段（M28 起 v2 流程无 quality 段）；v1 任务为 product 空段占位 + insight/listing/compliance/quality 五段",
    )
    needs_review: list[str]
    compliance_rows: list[dict]
    demo: bool
    demo_notice: str
    workflow_version: int
    # M27：合规核验状态（v2 任务为 {"state", "checks"} 结构，v1 任务为 None）
    compliance_review: dict | None = None


class TaskDetailOut(BaseModel):
    """任务详情响应：外层 task 包装（详情路由返回 {"task": ...}，响应形状与现状一致）"""
    task: TaskDetailData


class AdminUserStatusRequest(BaseModel):
    """M25 账号启停请求：status 枚举 / reason 5-300 / 乐观锁版本；业务校验在路由层。"""
    status: str
    reason: str
    expected_version: int


class AdminMembershipActionRequest(BaseModel):
    """会员开通、续期或撤销。开通、续期传 30 或 90 天。撤销省略有效期。

    plan：开通时可指定套餐（pro=专业版，team=团队版；缺省 pro）。
    """
    action: str
    duration_days: int | None = None
    reason: str = Field(description="去除首尾空白后须为 2–300 个字")
    expected_version: int
    plan: str = ""
