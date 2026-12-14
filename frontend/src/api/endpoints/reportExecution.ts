import { get, post } from '@/api/client'
import type { ReviewSource } from './tasks'

export const reviewLabels = {
  PASS: '当前核验通过', WARNING: '有合规提示', BLOCKED: '禁止发布', NEEDS_REVIEW: '需人工复核',
} as const

export type ReviewStatus = keyof typeof reviewLabels

export interface ReportFinding {
  source: string
  dimension: string
  status?: ReviewStatus
  basis: string
  action: string
  quote: string
  data_type?: string
  origin?: 'rule' | 'model'
}

export interface AuditFinding extends ReportFinding {
  finding_id: string
  field: string
  category: 'FACTUAL' | 'LOGIC' | 'COMPLIANCE' | 'QUALITY'
  severity: 'HIGH' | 'MEDIUM' | 'LOW'
  confidence: 'CONFIRMED' | 'SUSPECTED' | 'UNVERIFIED'
  evidence: { source: string; value: string; data_type: string; formula?: string }[]
  auto_fixable: boolean
  requires_human_review: boolean
}

export interface AgentAudit {
  audit_id: string
  audit_version: number
  overall_status: ReviewStatus
  summary: string
  source_versions: Record<ReviewSource, number>
  lineage?: { section: ReviewSource; version: number; submitted_at: number | null; recorded_at: number | null;
    excerpt: string; data_type: 'AI_INFERENCE' | 'REPORT_REVISION'; execution_id: string | null;
    input_versions: Partial<Record<ReviewSource, number>> | null }[]
  agent_results: Record<string, ReviewStatus>
  findings: AuditFinding[]
  reviewed_at: number
  phase: 'initial' | 're-audit' | 'human-recheck'
  final_recommendation: string
}

export interface AgentRepair {
  attempt: number
  audit_id: string
  followup_audit_id?: string
  finding_ids: string[]
  sections: ReviewSource[]
  changes?: { section: ReviewSource; from_version: number; to_version: number; before: string; after: string }[]
  state: 'running' | 'reviewed' | 'unchanged' | 'failed' | 'interrupted'
}

export interface AuditAction {
  submission_id: string
  audit_id: string
  finding_id: string
  action: 'acknowledge' | 'provide_evidence' | 'escalate'
  note: string
  actor: string
  created_at: number
  verification_status: 'unverified' | null
}

export interface RuleEvidence {
  rule_id: string | number
  value: string
  source: string
  source_url: string
  collected_at: number | string | null
  data_type: string
}

export interface ReportExecution {
  runs: { run_id: string; section: string; state: string; started_at: number; finished_at: number | null;
    demo: boolean; error_code?: string; execution_id?: string; phase?: string; retry_count?: number;
    input_versions?: Partial<Record<ReviewSource, number>>; output_version?: number }[]
  calls: { section: string | null; capability?: string; status: string; latency_ms: number | null;
    created_at?: number | string | null }[]
  word_check: { version: string | number; hits?: unknown[] } | null
  review: { overall_status: ReviewStatus; demo: boolean; rules_version: number | null; pending_count: number;
    evidence: RuleEvidence[]; findings: ReportFinding[]; audit_id?: string } | null
  audits?: AgentAudit[]
  repairs?: AgentRepair[]
  repair_limit?: number
  recoverable?: boolean
  cancellable_run?: string | null
  stops?: { reason: 'CANCELLED' | 'LEASE_EXPIRED'; at: number; stage: ReviewSource | 'compliance' }[]
  human_actions?: AuditAction[]
}

export function cancelReport(taskId: string, runId: string): Promise<{ stopped: boolean }> {
  return post('/api/v1/tasks/' + encodeURIComponent(taskId) + '/cancel', { run_id: runId })
}

export function saveAuditAction(
  taskId: string, auditId: string, input: Pick<AuditAction, 'submission_id' | 'finding_id' | 'action' | 'note'>,
): Promise<{ action: AuditAction }> {
  return post('/api/v1/tasks/' + encodeURIComponent(taskId) + '/audits/' + encodeURIComponent(auditId) + '/actions', input)
}

export function getReportExecution(taskId: string, signal: AbortSignal): Promise<ReportExecution> {
  return get<ReportExecution>('/api/v1/tasks/' + encodeURIComponent(taskId) + '/execution', { signal })
}

const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'short', timeStyle: 'medium' })

export function evidenceTime(value?: string | number | null): string {
  if (!value) return '未记录'
  const date = new Date(typeof value === 'number' ? value * 1000 : value)
  return Number.isFinite(date.getTime()) ? dateFormat.format(date) : '未记录'
}

export function evidenceUrl(value: string): string | undefined {
  try {
    const url = new URL(value)
    if (['http:', 'https:'].includes(url.protocol) && !url.username && !url.password) return url.href
  } catch {
    return undefined
  }
}

