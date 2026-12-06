import type { ComplianceReview, Task, TaskSection } from '@/api/endpoints/tasks'
import { workspaceIcons } from './workspaceIcons'

export const REVIEW_SOURCES = ['product', 'insight', 'listing'] as const
export const REPORT_STAGES = [...REVIEW_SOURCES, 'compliance'] as const
const LEGACY_STAGES = ['insight', 'listing', 'compliance', 'quality'] as const

export const STAGE_LABELS: Record<TaskSection, string> = {
  product: '产品分析',
  insight: '市场洞察',
  listing: 'Listing 优化',
  compliance: '合规检测',
  quality: '交叉质检',
}

export const LEGACY_STAGE_LABELS = {
  ...STAGE_LABELS,
  listing: '上架文案',
  compliance: '合规体检',
}

export const STAGE_ICONS = {
  product: workspaceIcons.product,
  insight: workspaceIcons.insights,
  listing: workspaceIcons.listing,
  compliance: workspaceIcons.compliance,
  quality: 'quality',
} as const

export function isSerialWorkflow(version?: number): boolean {
  return version === 2
}

export function reportStages(version?: number): readonly TaskSection[] {
  return isSerialWorkflow(version) ? REPORT_STAGES : LEGACY_STAGES
}

export function reportSection(value: unknown): TaskSection | undefined {
  return typeof value === 'string' && Object.prototype.hasOwnProperty.call(STAGE_LABELS, value)
    ? value as TaskSection : undefined
}

export function hasCurrentReview(review?: ComplianceReview): boolean {
  return review?.state === 'current' && REVIEW_SOURCES.every((source) => {
    const check = review.checks?.[source]
    return check != null && ['pass', 'risk', 'manual_review'].includes(check.status)
      && Number.isSafeInteger(check.version) && check.version > 0 && typeof check.summary === 'string' && !!check.summary.trim()
  })
}

export function reviewBlockReason(task: Pick<Task, 'workflow_version' | 'compliance_review'> | null): string {
  if (!task || !isSerialWorkflow(task.workflow_version) || hasCurrentReview(task.compliance_review)) return ''
  return task.compliance_review?.state === 'stale'
    ? '前三步内容已更新，请重新核验后导出。'
    : '等待合规检测完成对前三步的核验。'
}
