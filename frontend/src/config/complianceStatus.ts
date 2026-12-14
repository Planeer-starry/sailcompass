/**
 * 合规检测工作台 · 统一枚举与展示映射（与 SailCompass_Compliance_API.md 对齐）。
 * 后端风险等级：红 / 黄 / 绿；统计字段：high / medium / low。
 */

export type ProcessingStatus =
  | 'pending'
  | 'processing'
  | 'awaiting_review'
  | 'verified'
  | 'rejected'
  | 'further_review'
  | 'no_action_required'

export type Tone = 'warn' | 'info' | 'accent' | 'good' | 'danger' | 'muted'

export interface StatusMeta {
  value: ProcessingStatus
  label: string
  short: string
  tone: Tone
  description: string
}

/** 七状态展示顺序（统计卡片 / 状态分布共用）。 */
export const PROCESSING_STATUSES: StatusMeta[] = [
  { value: 'pending', label: '待处理', short: '待处理', tone: 'warn', description: '风险已识别，尚未开始处理' },
  { value: 'processing', label: '处理中', short: '处理中', tone: 'info', description: '已分配处理人并开始整改' },
  { value: 'awaiting_review', label: '已整改待复核', short: '待复核', tone: 'accent', description: '整改已提交，等待人工复核' },
  { value: 'verified', label: '已复核通过', short: '已通过', tone: 'good', description: '人工复核通过（终态）' },
  { value: 'rejected', label: '复核不通过', short: '不通过', tone: 'danger', description: '复核驳回，需重新整改' },
  { value: 'further_review', label: '需进一步复核', short: '需复核', tone: 'danger', description: '需补充材料后再审' },
  { value: 'no_action_required', label: '无需整改', short: '无需整改', tone: 'muted', description: '经核查无需整改（终态）' },
]

export const STATUS_META: Record<ProcessingStatus, StatusMeta> = PROCESSING_STATUSES.reduce(
  (acc, item) => { acc[item.value] = item; return acc },
  {} as Record<ProcessingStatus, StatusMeta>,
)

export function statusMeta(status: string | null | undefined): StatusMeta {
  const key = (status || 'pending') as ProcessingStatus
  return STATUS_META[key] ?? { value: 'pending', label: status || '待处理', short: status || '待处理', tone: 'muted', description: '' }
}

/** 状态合法流转（仅用于提示，最终以后端校验为准）。 */
export const STATUS_TRANSITIONS: Record<ProcessingStatus, ProcessingStatus[]> = {
  pending: ['processing', 'no_action_required'],
  processing: ['awaiting_review', 'no_action_required'],
  awaiting_review: ['verified', 'rejected', 'further_review'],
  rejected: ['processing'],
  further_review: ['awaiting_review'],
  verified: [],
  no_action_required: [],
}

export interface RiskLevelMeta { value: string; label: string; statKey: 'high' | 'medium' | 'low'; tone: Tone }

/** 风险等级统一映射：后端中文值 ↔ 统计字段 high/medium/low。 */
export const RISK_LEVELS: RiskLevelMeta[] = [
  { value: '红', label: '高风险', statKey: 'high', tone: 'danger' },
  { value: '黄', label: '中风险', statKey: 'medium', tone: 'warn' },
  { value: '绿', label: '低风险', statKey: 'low', tone: 'good' },
]
export const RISK_LEVEL_MAP: Record<string, RiskLevelMeta> = RISK_LEVELS.reduce(
  (acc, item) => { acc[item.value] = item; return acc },
  {} as Record<string, RiskLevelMeta>,
)
export function riskLevelMeta(level: string | null | undefined): RiskLevelMeta {
  return RISK_LEVEL_MAP[level || ''] ?? { value: level || '', label: level || '未定级', statKey: 'low', tone: 'muted' }
}

export interface Option { value: string; label: string }

export const EVIDENCE_TYPES: Option[] = [
  { value: 'user_material', label: '用户上传资料' },
  { value: 'product_spec', label: '商品参数' },
  { value: 'listing_text', label: 'Listing 原文' },
  { value: 'web_search', label: '联网搜索' },
  { value: 'official_rule', label: '官方规则' },
  { value: 'ai_analysis', label: 'AI 分析' },
  { value: 'manual_supplement', label: '人工补充' },
  { value: 'test_report', label: '检测报告' },
]
export const SOURCE_TYPES: Option[] = [
  { value: 'user', label: '用户提供' },
  { value: 'external', label: '外部来源' },
  { value: 'ai', label: 'AI 推断' },
  { value: 'manual', label: '人工复核依据' },
]
export const VERIFICATION_STATUSES: Option[] = [
  { value: 'unverified', label: '待核验' },
  { value: 'verified', label: '已核验' },
  { value: 'rejected', label: '已驳回' },
]
export const REVIEW_RESULTS: Option[] = [
  { value: 'approved', label: '通过' },
  { value: 'rejected', label: '不通过' },
  { value: 'additional_material', label: '需补充材料' },
]
export const REPORT_TYPES: Option[] = [
  { value: 'full', label: '完整合规审查报告' },
  { value: 'remediation', label: '风险整改报告' },
  { value: 'review', label: '合规复核报告' },
]
export const ACTION_LABELS: Record<string, string> = {
  status_change: '状态变更',
  reassigned: '重新分配处理人',
  evidence_added: '新增证据',
  remediation_created: '创建整改',
  remediation_submitted: '提交整改',
  reviewed: '人工复核',
}
export const OPERATOR_TYPES: Record<string, { label: string; tone: Tone }> = {
  user: { label: '人工操作', tone: 'info' },
  agent: { label: 'AI Agent', tone: 'accent' },
  system: { label: '系统', tone: 'muted' },
}
export const REMEDIATION_STATUS_LABELS: Record<string, string> = {
  draft: '草稿',
  submitted: '已提交',
  approved: '已通过',
  rejected: '已驳回',
}

export function optionLabel(options: Option[], value: string | null | undefined): string {
  return options.find((item) => item.value === value)?.label ?? (value || '未记录')
}
