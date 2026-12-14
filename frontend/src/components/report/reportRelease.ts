import type { ReportExecution } from '@/api/endpoints/reportExecution'
import type { Task, ComplianceRow } from '@/api/endpoints/tasks'
import { isPendingComplianceRisk } from '@/data/complianceRisk'
import { isSerialWorkflow, reviewBlockReason } from '@/data/reportWorkflow'

interface ReleaseInput {
  task: Task | null
  pending: number
  review?: ReportExecution['review']
  loading?: boolean
  error?: boolean
  busy?: boolean
}

export interface ReportRelease {
  label: string
  reason: string
  state: 'waiting' | 'review' | 'blocked' | 'ready' | 'unavailable'
}

/** 仅判断当前报告。历史版本始终由服务端按所选版本组合和核验快照判断。 */
export function reportRelease({ task, pending, review, loading, error, busy }: ReleaseInput): ReportRelease {
  if (task?.status !== 'done') return { state: 'waiting', label: '尚未生成', reason: '等待报告完成。' }
  if (busy) return { state: 'waiting', label: '正在更新', reason: '正在更新报告，请稍后再导出。' }
  const missing = reviewBlockReason(task)
  if (missing) return { state: 'review', label: '等待合规核验', reason: missing }
  if (isSerialWorkflow(task.workflow_version)) {
    if (loading) return { state: 'waiting', label: '读取判断中', reason: '正在读取发布判断。' }
    if (error || !review || !['PASS', 'WARNING', 'BLOCKED', 'NEEDS_REVIEW'].includes(review.overall_status)) {
      return { state: 'unavailable', label: '判断未就绪', reason: '暂时无法确认发布判断，请重试读取执行记录。' }
    }
    if (typeof review.pending_count === 'number' && review.pending_count !== pending) {
      return { state: 'unavailable', label: '风险状态已变', reason: '待处理数量与当前报告不一致，请刷新报告后再导出。' }
    }
    if (review.overall_status === 'BLOCKED') {
      return { state: 'blocked', label: '发布已阻断', reason: '合规审查已阻断发布。请处理风险并重新审查。' }
    }
    if (!pending && review.overall_status === 'NEEDS_REVIEW') {
      return { state: 'review', label: '等待人工复核', reason: '仍有需要人工复核的结论，请核实证据后重新审查。' }
    }
  }
  if (pending > 0) {
    return { state: 'blocked', label: '等待处理风险', reason: `还有 ${pending} 项红黄风险待处理，处理后才能导出。` }
  }
  return { state: 'ready', label: task.demo ? '可导出演示稿' : '可申请导出', reason: '' }
}

/** 同次核验可能移除和新增不同的风险；总数相减不能代表新增数。 */
function pendingKeys(rows: ComplianceRow[], total: number): Set<string> | null {
  const keys = rows.filter(isPendingComplianceRisk).map((row) => row.row_key?.trim())
  const unique = new Set(keys)
  return keys.length === total && keys.length === unique.size && keys.every(Boolean) ? unique : null
}

export function recheckMessage(before: ComplianceRow[], after: ComplianceRow[], counts: { before: number; after: number }, serial: boolean): string {
  const prefix = serial ? '核验完成' : '合规重跑完成'
  const priorKeys = pendingKeys(before, counts.before)
  const nextKeys = pendingKeys(after, counts.after)
  if (!priorKeys || !nextKeys) return `${prefix}，当前有 ${counts.after} 项红黄风险待处理。`
  const added = [...nextKeys].filter((key) => !priorKeys.has(key)).length
  if (!serial) return added ? `合规重跑完成，新增 ${added} 项需处理` : '合规重跑完成，无新增待处理项'
  return added ? `核验完成，新增 ${added} 项待处理风险。` : '核验完成，无新增待处理风险。'
}
