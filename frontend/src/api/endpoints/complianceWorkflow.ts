/**
 * 合规检测工作台 · API 服务层（唯一请求出口，字段与 SailCompass_Compliance_API.md 对齐）。
 * 统一信封：成功 {success, data, message} → 这里解包返回 data；失败由 client 抛 ApiError（error.code/message）。
 */
import { get, patch, post, requestBlob, type BlobResult } from '@/api/client'
import type { ProcessingStatus } from '@/config/complianceStatus'

const BASE = '/api/v1/compliance'
const enc = encodeURIComponent

interface Envelope<T> { success: boolean; data: T; message: string }
const unwrap = <T>(res: Envelope<T>): T => res.data

/* ------------------------------- 类型 ------------------------------- */

export interface RiskItem {
  risk_id: string
  task_id: string
  item: string
  risk_level: string
  basis: string
  action: string
  need_verify: string
  processing_status: ProcessingStatus
  source_ok?: boolean | null
}

export interface RiskListResponse { items: RiskItem[]; page: number; page_size: number; total: number }

export interface RiskStatistics {
  total: number
  high: number
  medium: number
  low: number
  pending: number
  processing: number
  awaiting_review: number
  verified: number
  rejected: number
  further_review: number
  no_action_required: number
  processing_rate: number
  review_pass_rate: number
  by_level: Record<string, number>
  by_status: Record<string, number>
}

export interface AssignResult { risk_id: string; handler_id: string; processing_status: ProcessingStatus }

export interface EvidenceItem {
  evidence_id: string
  project_id: string
  task_id: string
  risk_id: string
  evidence_type: string
  evidence_name: string
  evidence_content: string
  source_url: string
  source_type: string
  source_agent: string
  source_file_id: string
  captured_at: string
  source_version: string
  verification_status: string
  created_at: string
}

export interface EvidenceInput {
  evidence_type: string
  evidence_name: string
  evidence_content?: string
  source_type?: string
  source_url?: string
  captured_at?: string
  source_agent?: string
  source_file_id?: string
  source_version?: string
  verification_status?: string
}

export interface RemediationItem {
  remediation_id: string
  risk_id: string
  project_id: string
  task_id: string
  handler_id: string
  remediation_action: string
  remediation_notes: string
  attachment_ids: string[]
  remediation_status: string
  submitted_at: string
  created_at: string
  updated_at: string
}

export interface RemediationInput {
  task_id: string
  handler_id: string
  remediation_action: string
  remediation_notes?: string
  attachment_ids?: string[]
}

export interface SubmitInput {
  remediation_action?: string
  remediation_notes?: string
  attachment_ids?: string[]
}

export interface ReviewItem {
  review_id: string
  risk_id: string
  remediation_id: string
  task_id: string
  reviewer_id: string
  review_result: 'approved' | 'rejected' | 'additional_material' | string
  review_comment: string
  review_evidence_ids: string[]
  reviewed_at: string
  created_at: string
}

export interface ReviewInput {
  review_result: 'approved' | 'rejected' | 'additional_material'
  review_comment?: string
  review_evidence_ids?: string[]
}

export interface TimelineItem {
  log_id: string
  project_id: string
  risk_id: string
  task_id: string
  operator_id: string
  operator_type: 'user' | 'agent' | 'system' | string
  action_type: string
  old_value: string
  new_value: string
  description: string
  created_at: string
}

export interface AiSuggestion {
  risk_id: string
  task_id: string
  risk_item: string
  risk_level: string
  risk_basis: string
  risk_action: string
  risk_need_verify: string
  root_cause: string
  remediation_steps: string[]
  required_documents: string[]
  suggested_listing_changes: string[]
  verification_requirements: string[]
  limitations: string[]
  source: 'ai' | 'rule' | string
  demo: boolean
}

export interface BatchItemResult {
  risk_id: string
  ok: boolean
  processing_status?: ProcessingStatus
  handler_id?: string
  error?: { code: string; message: string }
  remediation?: RemediationItem
}
export interface BatchResult { total: number; success: number; failed: number; results: BatchItemResult[] }

export interface BatchStatusRow {
  risk_id: string
  ok: boolean
  processing_status?: ProcessingStatus
  risk_level?: string
  latest_remediation_status?: string | null
  remediations_count?: number
  error?: { code: string; message: string }
}

export interface ReportItem {
  report_id: string
  report_type: 'full' | 'remediation' | 'review' | string
  project_id: string
  task_id: string
  generated_by: string
  generated_at: string
  report_status: 'passed' | 'blocked' | string
  blocked_reasons: string[]
  file_path: string
  report_version: number
  summary?: Record<string, unknown>
}

export interface AgentSection {
  section: string
  label: string
  has_content: boolean
  content_length: number
  version: number | null
}

export interface AgentAuditFinding {
  finding_id?: string
  field?: string
  category?: string
  severity?: string
  status?: string
  basis?: string
  action?: string
  quote?: string
  [key: string]: unknown
}

export interface AgentAuditRecord {
  audit_id: string
  audit_version: number
  overall_status: string
  summary: string
  findings?: AgentAuditFinding[]
  agent_results?: Record<string, string>
  phase?: string
  reviewed_at?: number
  final_recommendation?: string
  [key: string]: unknown
}

export interface ComplianceReviewInfo {
  state?: string
  checks?: Record<string, { status?: string; summary?: string; version?: number }>
}

export interface AgentsResponse {
  task_id: string
  status: string
  workflow_version: number
  sections: AgentSection[]
  agent_audits: AgentAuditRecord[]
  compliance_review: ComplianceReviewInfo
}

export interface AuditResponse {
  task_id: string
  compliance_review: ComplianceReviewInfo
  agent_audits: AgentAuditRecord[]
  needs_review: string[]
  recheck_history: Record<string, unknown>[]
}

export interface RecheckResponse { rows: unknown[]; preserved: string[] }

export interface StatisticsQuery {
  task_id: string
  risk_level?: string
  status?: string
  date_from?: string
  date_to?: string
}

/* ------------------------------ 风险管理 ------------------------------ */

export async function getRiskStatistics(q: StatisticsQuery, signal?: AbortSignal): Promise<RiskStatistics> {
  const params = new URLSearchParams()
  params.set('task_id', q.task_id)
  if (q.risk_level) params.set('risk_level', q.risk_level)
  if (q.status) params.set('status', q.status)
  if (q.date_from) params.set('date_from', q.date_from)
  if (q.date_to) params.set('date_to', q.date_to)
  const res = await get<Envelope<RiskStatistics>>(`${BASE}/risks/statistics?${params}`, { signal })
  return unwrap(res)
}

export async function listRisks(q: { task_id: string; risk_level?: string; status?: string; page?: number; page_size?: number }, signal?: AbortSignal): Promise<RiskListResponse> {
  const params = new URLSearchParams()
  params.set('task_id', q.task_id)
  if (q.risk_level) params.set('risk_level', q.risk_level)
  if (q.status) params.set('status', q.status)
  params.set('page', String(q.page ?? 1))
  params.set('page_size', String(q.page_size ?? 20))
  const res = await get<Envelope<RiskListResponse>>(`${BASE}/risks?${params}`, { signal })
  return unwrap(res)
}

export async function getRisk(taskId: string, riskId: string, signal?: AbortSignal): Promise<RiskItem> {
  const res = await get<Envelope<RiskItem>>(`${BASE}/risks/${enc(riskId)}?task_id=${enc(taskId)}`, { signal })
  return unwrap(res)
}

export async function assignRisk(taskId: string, riskId: string, handlerId: string): Promise<AssignResult> {
  const res = await patch<Envelope<AssignResult>>(`${BASE}/risks/${enc(riskId)}/assign`, { task_id: taskId, handler_id: handlerId })
  return unwrap(res)
}

/* ------------------------------ 证据 ------------------------------ */

export async function listEvidence(taskId: string, riskId: string, signal?: AbortSignal): Promise<{ items: EvidenceItem[]; total: number }> {
  const res = await get<Envelope<{ items: EvidenceItem[]; total: number }>>(`${BASE}/risks/${enc(riskId)}/evidence?task_id=${enc(taskId)}`, { signal })
  return unwrap(res)
}

export async function addEvidence(taskId: string, riskId: string, body: EvidenceInput, signal?: AbortSignal): Promise<EvidenceItem> {
  const res = await post<Envelope<EvidenceItem>>(`${BASE}/risks/${enc(riskId)}/evidence`, { task_id: taskId, ...body }, { signal })
  return unwrap(res)
}

/* ------------------------------ 整改 ------------------------------ */

export async function listRemediations(taskId: string, riskId: string, signal?: AbortSignal): Promise<{ items: RemediationItem[]; total: number }> {
  const res = await get<Envelope<{ items: RemediationItem[]; total: number }>>(`${BASE}/risks/${enc(riskId)}/remediations?task_id=${enc(taskId)}`, { signal })
  return unwrap(res)
}

export async function createRemediation(taskId: string, riskId: string, body: RemediationInput, signal?: AbortSignal): Promise<RemediationItem> {
  const res = await post<Envelope<RemediationItem>>(`${BASE}/risks/${enc(riskId)}/remediations`, { ...body, task_id: taskId }, { signal })
  return unwrap(res)
}

export async function submitRemediation(remediationId: string, body: SubmitInput, signal?: AbortSignal): Promise<RemediationItem> {
  const res = await post<Envelope<RemediationItem>>(`${BASE}/remediations/${enc(remediationId)}/submit`, body, { signal })
  return unwrap(res)
}

export async function reviewRemediation(remediationId: string, body: ReviewInput, signal?: AbortSignal): Promise<ReviewItem> {
  const res = await post<Envelope<ReviewItem>>(`${BASE}/remediations/${enc(remediationId)}/review`, body, { signal })
  return unwrap(res)
}

export async function listReviews(taskId: string, riskId: string, signal?: AbortSignal): Promise<{ items: ReviewItem[]; total: number }> {
  const res = await get<Envelope<{ items: ReviewItem[]; total: number }>>(`${BASE}/risks/${enc(riskId)}/reviews?task_id=${enc(taskId)}`, { signal })
  return unwrap(res)
}

export async function listTimeline(taskId: string, riskId: string, signal?: AbortSignal): Promise<{ items: TimelineItem[]; total: number }> {
  const res = await get<Envelope<{ items: TimelineItem[]; total: number }>>(`${BASE}/risks/${enc(riskId)}/timeline?task_id=${enc(taskId)}`, { signal })
  return unwrap(res)
}

/* ------------------------------ 批量 ------------------------------ */

export async function batchAssign(taskId: string, riskIds: string[], handlerId: string): Promise<BatchResult> {
  const res = await post<Envelope<BatchResult>>(`${BASE}/risks/batch-assign`, { task_id: taskId, risk_ids: riskIds, handler_id: handlerId })
  return unwrap(res)
}

export interface BatchSubmitItem {
  risk_id: string
  remediation_id?: string
  remediation_action?: string
  remediation_notes?: string
  attachment_ids?: string[]
}

export async function batchSubmit(taskId: string, items: BatchSubmitItem[]): Promise<BatchResult> {
  const res = await post<Envelope<BatchResult>>(`${BASE}/risks/batch-submit`, { task_id: taskId, items })
  return unwrap(res)
}

export async function batchStatus(taskId: string, riskIds: string[]): Promise<{ total: number; results: BatchStatusRow[] }> {
  const res = await post<Envelope<{ total: number; results: BatchStatusRow[] }>>(`${BASE}/risks/batch-status`, { task_id: taskId, risk_ids: riskIds })
  return unwrap(res)
}

/** CSV 导出（UTF-8 BOM 流）。 */
export function exportRisksCsv(taskId: string, signal?: AbortSignal): Promise<BlobResult> {
  return requestBlob(`${BASE}/risks/export?task_id=${enc(taskId)}`, { signal })
}

/* ------------------------------ AI 整改助手 ------------------------------ */

export async function suggestRemediation(taskId: string, riskId: string, useAi = true, signal?: AbortSignal): Promise<AiSuggestion> {
  const res = await post<Envelope<AiSuggestion>>(`${BASE}/risks/${enc(riskId)}/suggest-remediation`, { task_id: taskId, use_ai: useAi }, { signal })
  return unwrap(res)
}

/* ------------------------------ Agent 审查 ------------------------------ */

export async function getTaskAgents(taskId: string, signal?: AbortSignal): Promise<AgentsResponse> {
  const res = await get<Envelope<AgentsResponse>>(`${BASE}/tasks/${enc(taskId)}/agents`, { signal })
  return unwrap(res)
}

export async function getTaskAudit(taskId: string, signal?: AbortSignal): Promise<AuditResponse> {
  const res = await get<Envelope<AuditResponse>>(`${BASE}/tasks/${enc(taskId)}/audit`, { signal })
  return unwrap(res)
}

export async function recheckComplianceTask(taskId: string, signal?: AbortSignal): Promise<RecheckResponse> {
  const res = await post<Envelope<RecheckResponse>>(`${BASE}/tasks/${enc(taskId)}/recheck`, {}, { signal })
  return unwrap(res)
}

/* ------------------------------ 报告 ------------------------------ */

export async function generateReport(taskId: string, reportType: 'full' | 'remediation' | 'review', format: 'pdf' | 'markdown', signal?: AbortSignal): Promise<ReportItem> {
  const res = await post<Envelope<ReportItem>>(`${BASE}/reports/generate`, { task_id: taskId, report_type: reportType, format }, { signal })
  return unwrap(res)
}

export async function listReports(taskId: string, reportType = '', signal?: AbortSignal): Promise<{ items: ReportItem[]; total: number }> {
  const params = new URLSearchParams({ task_id: taskId })
  if (reportType) params.set('report_type', reportType)
  const res = await get<Envelope<{ items: ReportItem[]; total: number }>>(`${BASE}/reports?${params}`, { signal })
  return unwrap(res)
}

export async function getReport(reportId: string, signal?: AbortSignal): Promise<ReportItem> {
  const res = await get<Envelope<ReportItem>>(`${BASE}/reports/${enc(reportId)}`, { signal })
  return unwrap(res)
}

/** 报告下载（文件流；同源 Cookie 由 fetch 默认 same-origin 携带）。 */
export function downloadReport(reportId: string, signal?: AbortSignal): Promise<BlobResult> {
  return requestBlob(`${BASE}/reports/${enc(reportId)}/download`, { signal })
}

/* ------------------------------ 列表富化（处理人 / 更新时间） ------------------------------ */

export interface RiskEnrichment {
  handler?: string
  updated_at?: string
  /** 数据来自整改记录/时间线，不是列表接口字段。 */
  source: 'timeline' | 'remediation' | 'none'
}

/**
 * 后端风险列表不返回处理人/更新时间。
 * 这里按风险并发读取时间线与整改记录，取真实数据（不编造）：
 *  - 处理人：最近一条整改的 handler_id；无整改时取时间线里「分配处理人：xxx」的 xxx；
 *  - 更新时间：时间线最新一条 created_at（无时间线时取整改 updated_at）。
 */
export async function enrichRiskRow(taskId: string, riskId: string, signal?: AbortSignal): Promise<RiskEnrichment> {
  const [timeline, remediations] = await Promise.allSettled([
    listTimeline(taskId, riskId, signal),
    listRemediations(taskId, riskId, signal),
  ])
  const events = timeline.status === 'fulfilled' ? timeline.value.items : []
  const rems = remediations.status === 'fulfilled' ? remediations.value.items : []
  let handler: string | undefined
  if (rems.length) {
    const latest = [...rems].sort((a, b) => (a.created_at || '').localeCompare(b.created_at || '')).pop()
    handler = latest?.handler_id || undefined
  }
  if (!handler) {
    for (const event of events) {
      const match = /(?:重新)?分配处理人：(.+)$/.exec(event.description || '')
      if (match) { handler = match[1].trim(); break }
    }
  }
  let updatedAt: string | undefined
  if (events.length) {
    updatedAt = events[0]?.created_at
    for (const event of events) if ((event.created_at || '') > (updatedAt || '')) updatedAt = event.created_at
  } else if (rems.length) {
    updatedAt = [...rems].map((r) => r.updated_at || r.created_at).sort().pop()
  }
  return { handler, updated_at: updatedAt, source: handler || updatedAt ? (rems.length ? 'remediation' : 'timeline') : 'none' }
}

/* ------------------------------ 管理员用户列表（分配处理人用） ------------------------------ */

export interface HandlerOption { id: string; username: string; role?: string; status?: string }

/**
 * 复用现有管理员用户列表接口（仅管理员可用）取真实用户。
 * 非管理员或接口不可用时返回空（由界面提供「分配给我自己」方案，不虚构处理人）。
 */
export async function listHandlerOptions(query = '', signal?: AbortSignal): Promise<HandlerOption[]> {
  try {
    const params = new URLSearchParams({ limit: '50' })
    if (query) params.set('q', query)
    const res = await get<{ items: HandlerOption[]; next_cursor?: string | null }>(`/api/v1/admin/users?${params}`, { signal })
    return (res.items || []).filter((user) => !user.status || user.status === 'active')
  } catch {
    return []
  }
}
