import { defineStore } from 'pinia'
import { ApiError } from '@/api/client'
import {
  getTask,
  retryTask,
  type ComplianceRow,
  type Task,
  type TaskSection,
  type TaskSections,
} from '@/api/endpoints/tasks'
import {
  recheckCompliance as recheckComplianceApi,
  updateComplianceStatus,
  type ComplianceStatus,
} from '@/api/endpoints/compliance'
import { chat } from '@/api/endpoints/chat'
import {
  deleteRevisions as deleteRevisionsApi,
  getRevisions,
  patchSection,
  qualityRecheck,
  restoreVersion as restoreVersionApi,
  type RevisionItem,
  type RevisionSection,
  type SectionPatchBody,
} from '@/api/endpoints/sections'
import { isSerialWorkflow } from '@/data/reportWorkflow'
import { isPendingComplianceRisk } from '@/data/complianceRisk'

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  attachmentText?: string
  /** assistant 气泡回答失败标记，供 UI 展示「重试」。 */
  error?: boolean
  demo?: boolean
}

export interface RevisionState {
  current: string
  current_time: number
  current_version: number
  history: RevisionItem[]
  limit: number
}

export interface PreviewState {
  section: RevisionSection
  version: number
  content: string
}

export interface RecheckComplianceResult {
  before: number
  after: number
  pendingDelta: number
}

/** 任务详情中的待复核段列表（GET /api/v1/tasks/{id} 的 needs_review）。 */
type TaskWithReview = Task & { needs_review?: string[] }

// 新路由、刷新和重试之间，只有最后一次详情请求可以写回。
let requestSequence = 0

interface TaskState {
  detailRequest: number
  revisionRequests: Partial<Record<TaskSection, number>>
  current: Task | null
  loading: boolean
  error: string | null
  revisionConflict: boolean
  section: TaskSection
  chatDrafts: Record<string, string>
  chatMessages: Record<TaskSection, ChatMessage[]>
  revisions: Record<TaskSection, RevisionState | null>
  previewVersion: PreviewState | null
  /** 后端回填的红黄待处理数；null 表示按 compliance_rows 现算。 */
  pending: number | null
}

const EMPTY_SECTIONS: TaskSections = { product: '', insight: '', listing: '', compliance: '', quality: '' }
function countPending(rows: ComplianceRow[]): number {
  return rows.filter(isPendingComplianceRisk).length
}

function emptyChatMessages(): Record<TaskSection, ChatMessage[]> {
  return { product: [], insight: [], listing: [], compliance: [], quality: [] }
}

function emptyRevisions(): Record<TaskSection, RevisionState | null> {
  return { product: null, insight: null, listing: null, compliance: null, quality: null }
}

function messageOf(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

function chatError(err: unknown, section: TaskSection): string {
  if (err instanceof ApiError) {
    if (section === 'product' && err.status === 400 && err.code === 'VALIDATION_ERROR'
      && /^未知的页面[：:]\s*product$/u.test(err.message)) {
      return '当前服务尚未接入产品分析追问。你可以在市场洞察、上架文案或合规检测中追问各自的内容。'
    }
    if (err.status >= 500 || err.code === 'NETWORK_ERROR') return '暂时无法获取回复，请稍后重试。'
  }
  return messageOf(err)
}

function updateSection(task: Task, section: RevisionSection, content: string): Task {
  return {
    ...task,
    sections: { ...task.sections, [section]: content },
    compliance_review: isSerialWorkflow(task.workflow_version) && section !== 'quality'
      ? { state: 'stale', checks: {} } : task.compliance_review,
  }
}

export const useTaskStore = defineStore('task', {
  state: (): TaskState => ({
    detailRequest: 0,
    revisionRequests: {},
    current: null,
    loading: false,
    error: null,
    revisionConflict: false,
    section: 'insight',
    chatDrafts: {},
    chatMessages: emptyChatMessages(),
    revisions: emptyRevisions(),
    previewVersion: null,
    pending: null,
  }),
  getters: {
    pendingCount: (state): number =>
      state.pending !== null ? state.pending : countPending(state.current?.compliance_rows ?? []),
    sections: (state): TaskSections => state.current?.sections ?? EMPTY_SECTIONS,
    ready: (state): boolean => state.current?.status === 'done',
    needsReview: (state): string[] => (state.current as TaskWithReview | null)?.needs_review ?? [],
    isSectionNeedsReview: (state): ((section: string) => boolean) => {
      const needs = (state.current as TaskWithReview | null)?.needs_review ?? []
      return (section: string) => needs.includes(section)
    },
  },
  actions: {
    setTask(task: Task): void {
      if (this.current?.id !== task.id) {
        this.chatDrafts = {}
        this.chatMessages = emptyChatMessages()
        this.revisions = emptyRevisions()
        this.revisionRequests = {}
        this.revisionConflict = false
        this.previewVersion = null
        this.error = null
      }
      this.detailRequest = 0
      this.loading = false
      this.current = task
      this.pending = null
    },
    /** 拉取任务详情；失败记录 error 并返回 null。 */
    async loadTask(id: string): Promise<Task | null> {
      const token = ++requestSequence
      this.detailRequest = token
      this.loading = true
      this.error = null
      try {
        const { task } = await getTask(id)
        if (this.detailRequest !== token || task.id !== id) return null
        this.setTask(task)
        return task
      } catch (err) {
        if (this.detailRequest === token) this.error = messageOf(err)
        return null
      } finally {
        if (this.detailRequest === token) this.loading = false
      }
    },
    /** 进入任务并载入快照；实时 SSE/轮询由 useTaskStream 在视图层订阅。 */
    async startStream(id: string): Promise<Task | null> {
      if (this.current?.id === id) return this.current
      return this.loadTask(id)
    },
    /** 沿用原资料重跑，合并状态字段并保留已有四段内容（重试返回为轻量快照）。 */
    async retry(fromStage?: string, onStale?: (stage: string) => void): Promise<Task | null> {
      if (!this.current) return null
      const token = ++requestSequence
      this.detailRequest = token
      this.loading = true
      this.error = null
      try {
        const { task } = await retryTask(this.current.id, fromStage)
        if (this.detailRequest !== token || this.current?.id !== task.id) return null
        this.current = { ...this.current, ...task }
        this.pending = null
        return this.current
      } catch (err) {
        if (this.detailRequest === token) {
          this.error = messageOf(err)
          if (err instanceof ApiError && err.code === 'STALE_CHECKPOINT') {
            const stage = (err.details as { stage?: unknown } | undefined)?.stage
            if (stage === 'insight' || stage === 'listing') onStale?.(stage)
          }
        }
        return null
      } finally {
        if (this.detailRequest === token) this.loading = false
      }
    },
    setPending(pending: number): void {
      this.pending = pending
    },
    /** 落库更新单条合规状态，改写 current.compliance_rows 并回填 pending。 */
    async setComplianceStatus(rowKey: string, status: ComplianceStatus): Promise<void> {
      if (!this.current) return
      const id = this.current.id
      const { row, pending_count } = await updateComplianceStatus(id, rowKey, status)
      if (this.current?.id !== id) return
      const rows = this.current.compliance_rows.map((item) =>
        item.row_key === rowKey ? { ...item, ...row } : item,
      )
      this.current = { ...this.current, compliance_rows: rows }
      this.pending = pending_count
    },
    setDraft(section: TaskSection, text: string): void {
      this.chatDrafts[section] = text
    },

    /** 拉取某段当前内容与历史版本，写入 revisions（限流判断供 UI 使用）。 */
    async loadRevisions(section: RevisionSection): Promise<RevisionState | null> {
      if (!this.current) return null
      const id = this.current.id
      const token = ++requestSequence
      this.revisionRequests[section] = token
      try {
        const data = await getRevisions(id, section)
        if (this.current?.id !== id || this.revisionRequests[section] !== token) return null
        this.revisions[section] = data
        return data
      } catch (err) {
        if (this.current?.id === id && this.revisionRequests[section] === token) this.error = messageOf(err)
        return null
      }
    },

    /**
     * 整段改写：成功替换该段内容（响应含 quality 时同步第 4 段），再拉详情刷新
     * needs_review / compliance；版本达上限等失败场景记录 error 并返回 null。
     */
    async reviseSection(
      section: RevisionSection,
      body: SectionPatchBody,
    ): Promise<{ section: RevisionSection; content: string; quality?: string } | null> {
      if (!this.current) return null
      const id = this.current.id
      this.error = null
      this.revisionConflict = false
      try {
        const result = await patchSection(id, section, body)
        if (this.current?.id !== id) return null
        this.current = updateSection(this.current, section, result.content)
        if (result.quality !== undefined) this.current.sections.quality = result.quality
        await this.loadRevisions(section)
        if (this.current?.id !== id) return null
        await this.loadTask(id)
        if (this.current?.id !== id) return null
        return { section, content: result.content, quality: result.quality }
      } catch (err) {
        if (this.current?.id === id) {
          this.error = messageOf(err)
          this.revisionConflict = err instanceof ApiError && err.code === 'REVISION_VERSION_CONFLICT'
        }
        return null
      }
    },

    /** 重新质检：替换第 4 段并拉详情刷新 needs_review。 */
    async recheckQuality(): Promise<string | null> {
      if (!this.current) return null
      const id = this.current.id
      this.error = null
      try {
        const { quality } = await qualityRecheck(id)
        if (this.current?.id !== id) return null
        this.current = {
          ...this.current,
          sections: { ...this.current.sections, quality },
        }
        if (this.revisions.quality) await this.loadRevisions('quality')
        if (this.current?.id !== id) return null
        await this.loadTask(id)
        if (this.current?.id !== id) return null
        return quality
      } catch (err) {
        if (this.current?.id === id) this.error = messageOf(err)
        return null
      }
    },

    /** 返回净变化；界面另按 row_key 判断实际新增的待处理风险。 */
    async recheckCompliance(): Promise<RecheckComplianceResult | null> {
      if (!this.current) return null
      const id = this.current.id
      const before = this.pendingCount
      this.error = null
      try {
        const { rows } = await recheckComplianceApi(id)
        if (this.current?.id !== id) return null
        const detail = await this.loadTask(id)
        if (this.current?.id !== id) return null
        if (!detail) {
          // 复核已提交但详情回读失败，不能把之前的核验状态套用到新的风险行。
          this.current = { ...this.current, compliance_rows: rows,
            compliance_review: isSerialWorkflow(this.current.workflow_version)
              ? { state: 'pending', checks: {} } : this.current.compliance_review }
          this.pending = null
          return null
        }
        const after = this.pendingCount
        return { before, after, pendingDelta: after - before }
      } catch (err) {
        if (this.current?.id === id) this.error = messageOf(err)
        return null
      }
    },

    /** 就当前段追问：先落用户气泡，失败时落带 error 标记的 assistant 气泡供重试。 */
    async sendChat(section: TaskSection, question: string, attachmentText?: string): Promise<void> {
      if (!this.current || !question.trim()) return
      const messages = this.chatMessages[section]
      messages.push(attachmentText ? { role: 'user', content: question, attachmentText } : { role: 'user', content: question })
      this.chatDrafts[section] = ''
      try {
        const { answer, demo } = attachmentText
          ? await chat(this.current.id, section, question, attachmentText)
          : await chat(this.current.id, section, question)
        messages.push({ role: 'assistant', content: answer, demo })
      } catch (err) {
        messages.push({ role: 'assistant', content: chatError(err, section), error: true })
      }
    },

    /** 回退到历史版本：替换内容、退出预览并刷新历史与任务详情。 */
    async restoreVersion(section: RevisionSection, version: number): Promise<boolean> {
      if (!this.current) return false
      const id = this.current.id
      this.error = null
      try {
        const { content } = await restoreVersionApi(id, section, version)
        if (this.current?.id !== id) return false
        this.current = updateSection(this.current, section, content)
        if (this.previewVersion?.section === section) this.previewVersion = null
        await this.loadRevisions(section)
        if (this.current?.id !== id) return false
        await this.loadTask(id)
        return this.current?.id === id
      } catch (err) {
        if (this.current?.id === id) this.error = messageOf(err)
        return false
      }
    },

    /** 批量删除历史版本并同步历史列表。 */
    async deleteRevisions(section: RevisionSection, versions: number[]): Promise<boolean> {
      if (!this.current) return false
      const id = this.current.id
      this.error = null
      try {
        const { history } = await deleteRevisionsApi(id, section, versions)
        if (this.current?.id !== id) return false
        const state = this.revisions[section]
        if (state) this.revisions[section] = { ...state, history }
        return true
      } catch (err) {
        if (this.current?.id === id) this.error = messageOf(err)
        return false
      }
    },

    /** 只读预览某个历史版本（不改服务端内容）。 */
    setPreview(section: RevisionSection, version: number, content: string): void {
      this.previewVersion = { section, version, content }
    },

    clearPreview(): void {
      this.previewVersion = null
    },
  },
})
