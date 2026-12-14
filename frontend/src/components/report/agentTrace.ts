import type { ReportExecution } from '@/api/endpoints/reportExecution'
import type { ReviewSource, Task } from '@/api/endpoints/tasks'
import { REPORT_STAGES, REVIEW_SOURCES, hasCurrentReview, STAGE_LABELS } from '@/data/reportWorkflow'

/** /execution 的旧记录可能没有智能体标识；不从任务完成状态推断模型执行。 */
type Run = ReportExecution['runs'][number] & { agent_id?: string; task_id?: string }
const labels: Record<ReviewSource, string> = { product: '产品', insight: '市场', listing: '文案' }
const purposes = {
  product: '梳理规格、卖点与待确认项',
  insight: '分析目标市场和使用场景',
  listing: '准备标题、五点与关键词',
  compliance: '核对三段正文和风险依据',
}
const outcomes = { pass: '通过', risk: '有风险', manual_review: '需人工复核' }
const runStates: Record<string, string> = { completed: '已完成', running: '执行中', interrupted: '已中断', failed: '失败' }
const phases: Record<string, string> = {
  generate: '生成', repair: '定向修订', revalidate: '依赖更新', 're-audit': '复审', 'human-recheck': '人工发起复审',
}

function version(value?: number): string {
  return value && Number.isSafeInteger(value) && value > 0 ? 'v' + value : ''
}

export function agentTrace(task: Task, data?: ReportExecution) {
  const rows: Run[] = (data?.runs ?? []).filter((run: Run) => !run.task_id || run.task_id === task.id)
  const current = hasCurrentReview(task.compliance_review)
  return REPORT_STAGES.map((section) => {
    // 记录按追加顺序保存。同一时间出现两次执行时使用后一次，不复用较早成功记录的输出。
    const run = rows.filter(item => item.section === section)
      .reduce<Run | undefined>((latest, item) => latest && latest.started_at > item.started_at ? latest : item, undefined)
    const inputs = REVIEW_SOURCES.map((source) => {
      const value = version(run?.input_versions?.[source])
      return value ? labels[source] + ' ' + value : ''
    }).filter(Boolean)
    const check = current && section !== 'compliance' ? task.compliance_review?.checks[section] : undefined
    return {
      section,
      role: section === 'compliance' ? '独立审查' : STAGE_LABELS[section],
      id: run?.agent_id, purpose: purposes[section],
      state: run?.state,
      status: run && Object.prototype.hasOwnProperty.call(runStates, run.state) ? runStates[run.state] : '未记录',
      input: inputs.join(' · ') || (run && section === 'product' && run.phase === 'generate' ? '产品资料' : '未记录'),
      output: run?.state === 'completed' ? version(run.output_version) : '',
      phase: run?.phase && Object.prototype.hasOwnProperty.call(phases, run.phase) ? phases[run.phase] : '',
      reviewed: check ? version(check.version) + ' · ' + outcomes[check.status] : '',
      demo: run?.demo,
    }
  })
}
