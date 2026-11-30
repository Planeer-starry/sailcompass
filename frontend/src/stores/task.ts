import { defineStore } from 'pinia'
import {
  getTask,
  retryTask,
  type ComplianceRow,
  type Task,
  type TaskSection,
  type TaskSections,
} from '@/api/endpoints/tasks'
import { updateComplianceStatus, type ComplianceStatus } from '@/api/endpoints/compliance'

interface TaskState {
  current: Task | null
  loading: boolean
  error: string | null
  section: TaskSection
  chatDrafts: Record<string, string>
  /** 后端回填的红黄待处理数；null 表示按 compliance_rows 现算。 */
  pending: number | null
}

const EMPTY_SECTIONS: TaskSections = { insight: '', listing: '', compliance: '', quality: '' }
const RISKY_LEVELS = ['红', '黄']
const PENDING_STATUS = '待处理'

function countPending(rows: ComplianceRow[]): number {
  return rows.filter(
    (row) => RISKY_LEVELS.includes(row.risk_level) && row.action_status === PENDING_STATUS,
  ).length
}

export const useTaskStore = defineStore('task', {
  state: (): TaskState => ({
    current: null,
    loading: false,
    error: null,
    section: 'insight',
    chatDrafts: {},
    pending: null,
  }),
  getters: {
    pendingCount: (state): number =>
      state.pending !== null ? state.pending : countPending(state.current?.compliance_rows ?? []),
    sections: (state): TaskSections => state.current?.sections ?? EMPTY_SECTIONS,
    ready: (state): boolean => state.current?.status === 'done',
  },
  actions: {
    setTask(task: Task): void {
      this.current = task
      this.pending = null
    },
    /** 拉取任务详情；失败记录 error 并返回 null。 */
    async loadTask(id: string): Promise<Task | null> {
      this.loading = true
      this.error = null
      try {
        const { task } = await getTask(id)
        this.current = task
        this.pending = null
        return task
      } catch (err) {
        this.error = err instanceof Error ? err.message : String(err)
        return null
      } finally {
        this.loading = false
      }
    },
    /** 进入任务并载入快照；实时 SSE/轮询由 useTaskStream 在视图层订阅。 */
    async startStream(id: string): Promise<Task | null> {
      if (this.current?.id === id) return this.current
      return this.loadTask(id)
    },
    /** 沿用原资料重跑，合并状态字段并保留已有四段内容（重试返回为轻量快照）。 */
    async retry(fromStage?: string): Promise<Task | null> {
      if (!this.current) return null
      this.loading = true
      this.error = null
      try {
        const { task } = await retryTask(this.current.id, fromStage)
        this.current = { ...this.current, ...task }
        this.pending = null
        return this.current
      } catch (err) {
        this.error = err instanceof Error ? err.message : String(err)
        return null
      } finally {
        this.loading = false
      }
    },
    setPending(pending: number): void {
      this.pending = pending
    },
    /** 落库更新单条合规状态，改写 current.compliance_rows 并回填 pending。 */
    async setComplianceStatus(rowKey: string, status: ComplianceStatus): Promise<void> {
      if (!this.current) return
      const { row, pending_count } = await updateComplianceStatus(this.current.id, rowKey, status)
      const rows = this.current.compliance_rows.map((item) =>
        item.row_key === rowKey ? { ...item, ...row } : item,
      )
      this.current = { ...this.current, compliance_rows: rows }
      this.pending = pending_count
    },
    setDraft(section: TaskSection, text: string): void {
      this.chatDrafts[section] = text
    },
  },
})