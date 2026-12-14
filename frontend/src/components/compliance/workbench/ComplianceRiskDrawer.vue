<script setup lang="ts">
/**
 * 风险详情抽屉：五个 Tab（风险详情 / 证据依据 / 整改记录 / 人工复核 / 操作历史）。
 * 数据与操作全部走真实接口（见 SailCompass_Compliance_API.md）；状态只用后端七状态，不调用旧 PATCH。
 */
import { computed, reactive, ref, watch } from 'vue'
import { ApiError } from '@/api/client'
import {
  addEvidence,
  assignRisk,
  createRemediation,
  getRisk,
  listEvidence,
  listHandlerOptions,
  listRemediations,
  listReviews,
  listTimeline,
  reviewRemediation,
  submitRemediation,
  type EvidenceItem,
  type HandlerOption,
  type RemediationItem,
  type ReviewItem,
  type RiskItem,
  type TimelineItem,
  type AiSuggestion,
} from '@/api/endpoints/complianceWorkflow'
import {
  EVIDENCE_TYPES,
  PROCESSING_STATUSES,
  REVIEW_RESULTS,
  SOURCE_TYPES,
  VERIFICATION_STATUSES,
  riskLevelMeta,
  statusMeta,
  optionLabel,
  ACTION_LABELS,
  OPERATOR_TYPES,
  REMEDIATION_STATUS_LABELS,
} from '@/config/complianceStatus'
import { errorText, formatDateTime, shortId } from '@/utils/complianceFormatter'
import ManualProcessing from '../ManualProcessing.vue'
import AiSuggestionCard from './AiSuggestionCard.vue'

const props = defineProps<{ taskId: string; risk: RiskItem; isAdmin: boolean; currentUserId: string; currentUsername: string }>()
const emit = defineEmits<{ close: []; changed: [] }>()

type TabKey = 'detail' | 'evidence' | 'remediation' | 'review' | 'timeline'

const TABS: { key: TabKey; label: string }[] = [
  { key: 'detail', label: '风险详情' },
  { key: 'evidence', label: '证据依据' },
  { key: 'remediation', label: '整改记录' },
  { key: 'review', label: '人工复核' },
  { key: 'timeline', label: '操作历史' },
]
const activeTab = ref<TabKey>('detail')

const detail = ref<RiskItem>({ ...props.risk })
const evidence = ref<EvidenceItem[]>([])
const remediations = ref<RemediationItem[]>([])
const reviews = ref<ReviewItem[]>([])
const timeline = ref<TimelineItem[]>([])

const loading = ref(false)
const loadError = ref('')
const notice = ref('')
const actionError = ref('')
let controller: AbortController | undefined

const state = computed(() => statusMeta(detail.value?.processing_status || props.risk.processing_status))
const level = computed(() => riskLevelMeta(detail.value?.risk_level || props.risk.risk_level))
const tabCount = (key: TabKey): number | null => {
  if (key === 'detail') return null
  if (key === 'evidence') return evidence.value.length
  if (key === 'remediation') return remediations.value.length
  if (key === 'review') return reviews.value.length
  return timeline.value.length
}

function apiMessage(cause: unknown, fallback: string): string {
  if (cause instanceof ApiError) {
    if (cause.status === 401) return '登录已失效，请重新登录后再试。'
    if (cause.status === 403) return cause.message || '当前账号无权执行该操作。'
    if (cause.status === 404) return '数据不存在或无权访问。'
    if (cause.status === 409) return cause.message || '数据已被更新，请刷新后重试。'
    if (cause.status === 503) return '模型暂不可用，请稍后再试。'
    return cause.message || fallback
  }
  return errorText(cause, fallback)
}

async function loadAll(showSpinner = true): Promise<void> {
  controller?.abort()
  const request = controller = new AbortController()
  if (showSpinner) loading.value = true
  loadError.value = ''
  const [d, e, r, rv, t] = await Promise.allSettled([
    getRisk(props.taskId, props.risk.risk_id, request.signal),
    listEvidence(props.taskId, props.risk.risk_id, request.signal),
    listRemediations(props.taskId, props.risk.risk_id, request.signal),
    listReviews(props.taskId, props.risk.risk_id, request.signal),
    listTimeline(props.taskId, props.risk.risk_id, request.signal),
  ])
  if (request.signal.aborted) return
  if (d.status === 'fulfilled') detail.value = d.value
  if (e.status === 'fulfilled') evidence.value = e.value.items || []
  if (r.status === 'fulfilled') remediations.value = r.value.items || []
  if (rv.status === 'fulfilled') reviews.value = rv.value.items || []
  if (t.status === 'fulfilled') timeline.value = t.value.items || []
  const failed = [d, e, r, rv, t].filter((result) => result.status === 'rejected') as PromiseRejectedResult[]
  if (failed.length) loadError.value = apiMessage(failed[0].reason, '部分风险详情加载失败')
  loading.value = false
}

async function refresh(msg: string): Promise<void> {
  notice.value = msg
  actionError.value = ''
  await loadAll(false)
  emit('changed')
}

watch(() => props.risk.risk_id, () => {
  detail.value = { ...props.risk }
  activeTab.value = 'detail'
  notice.value = ''; actionError.value = ''; loadError.value = ''
  editingRem.value = null; showRemForm.value = false; showEvidenceForm.value = false
  void loadAll()
})

/* ------------------------------ 处理人分配 ------------------------------ */

const handlerOptions = ref<HandlerOption[]>([])
const assignTarget = ref(props.currentUserId)
const assignBusy = ref(false)
const assignError = ref('')
const handlerLoading = ref(false)

async function loadHandlers(): Promise<void> {
  if (!props.isAdmin || handlerOptions.value.length) return
  handlerLoading.value = true
  try { handlerOptions.value = await listHandlerOptions('') } catch { handlerOptions.value = [] } finally { handlerLoading.value = false }
}

async function doAssign(): Promise<void> {
  if (assignBusy.value) return
  const target = props.isAdmin ? assignTarget.value : props.currentUserId
  if (!target) { assignError.value = '请选择处理人（处理人必须来自真实用户）。'; return }
  assignBusy.value = true
  assignError.value = ''
  try {
    await assignRisk(props.taskId, props.risk.risk_id, target)
    const label = handlerOptions.value.find((user) => user.id === target)?.username || target
    await refresh(`已分配处理人：${label}`)
  } catch (cause) {
    assignError.value = apiMessage(cause, '分配处理人失败')
  } finally {
    assignBusy.value = false
  }
}

void loadHandlers()

/* ------------------------------ 证据依据 ------------------------------ */

const showEvidenceForm = ref(false)
const evidenceBusy = ref(false)
const evidenceError = ref('')
const evForm = reactive({
  evidence_type: 'user_material', source_type: 'user', evidence_name: '', evidence_content: '',
  source_url: '', source_agent: '', source_version: '', verification_status: 'unverified', captured_at: '',
})

function resetEvidenceForm(): void {
  Object.assign(evForm, {
    evidence_type: 'user_material', source_type: 'user', evidence_name: '', evidence_content: '',
    source_url: '', source_agent: '', source_version: '', verification_status: 'unverified', captured_at: '',
  })
}

async function submitEvidence(): Promise<void> {
  if (evidenceBusy.value) return
  evidenceError.value = ''
  if (!evForm.evidence_name.trim()) { evidenceError.value = '请填写证据名称。'; return }
  if (evForm.evidence_type === 'official_rule' && evForm.source_type === 'ai') {
    evidenceError.value = 'AI 推断不能标记为官方证据，请调整证据类型或来源。'
    return
  }
  evidenceBusy.value = true
  try {
    await addEvidence(props.taskId, props.risk.risk_id, {
      evidence_type: evForm.evidence_type,
      evidence_name: evForm.evidence_name.trim(),
      evidence_content: evForm.evidence_content.trim(),
      source_type: evForm.source_type,
      source_url: evForm.source_url.trim(),
      source_agent: evForm.source_agent.trim(),
      source_version: evForm.source_version.trim(),
      verification_status: evForm.verification_status,
      ...(evForm.captured_at ? { captured_at: `${evForm.captured_at}:00+08:00` } : {}),
    })
    showEvidenceForm.value = false
    resetEvidenceForm()
    await refresh('证据已添加，已写入证据链。')
  } catch (cause) {
    evidenceError.value = apiMessage(cause, '新增证据失败')
  } finally {
    evidenceBusy.value = false
  }
}

/* ------------------------------ 整改记录 ------------------------------ */

const showRemForm = ref(false)
const remBusy = ref(false)
const remError = ref('')
const remForm = reactive({ handler_id: props.currentUserId, remediation_action: '', remediation_notes: '', attachments: '' })
const editingRem = ref<string | null>(null)
const editError = ref('')
const editBusy = ref(false)
const editForm = reactive({ remediation_action: '', remediation_notes: '', attachments: '' })

function parseAttachments(text: string): string[] {
  return text.split(/[,，\s]+/).map((item) => item.trim()).filter(Boolean)
}

async function submitRemediationCreate(): Promise<void> {
  if (remBusy.value) return
  remError.value = ''
  if (!remForm.remediation_action.trim()) { remError.value = '请填写整改措施。'; return }
  const handler = props.isAdmin ? (remForm.handler_id || props.currentUserId) : props.currentUserId
  if (!handler) { remError.value = '缺少处理人，请先分配处理人。'; return }
  remBusy.value = true
  try {
    await createRemediation(props.taskId, props.risk.risk_id, {
      task_id: props.taskId, handler_id: handler,
      remediation_action: remForm.remediation_action.trim(),
      remediation_notes: remForm.remediation_notes.trim(),
      attachment_ids: parseAttachments(remForm.attachments),
    })
    showRemForm.value = false
    Object.assign(remForm, { handler_id: props.currentUserId, remediation_action: '', remediation_notes: '', attachments: '' })
    await refresh('整改任务已创建，风险进入「处理中」。')
  } catch (cause) {
    remError.value = apiMessage(cause, '创建整改失败')
  } finally {
    remBusy.value = false
  }
}

function openSubmit(rem: RemediationItem): void {
  editingRem.value = rem.remediation_id
  editError.value = ''
  Object.assign(editForm, {
    remediation_action: rem.remediation_action || '',
    remediation_notes: rem.remediation_notes || '',
    attachments: (rem.attachment_ids || []).join(', '),
  })
}

async function doSubmit(rem: RemediationItem): Promise<void> {
  if (editBusy.value) return
  editError.value = ''
  if (!editForm.remediation_action.trim()) { editError.value = '整改措施不能为空。'; return }
  const attachments = parseAttachments(editForm.attachments)
  if (!attachments.length) { editError.value = '至少关联一个有效附件后才能提交整改。'; return }
  editBusy.value = true
  try {
    await submitRemediation(rem.remediation_id, {
      remediation_action: editForm.remediation_action.trim(),
      remediation_notes: editForm.remediation_notes.trim(),
      attachment_ids: attachments,
    })
    editingRem.value = null
    await refresh('整改已提交，等待人工复核。')
  } catch (cause) {
    editError.value = apiMessage(cause, '提交整改失败')
  } finally {
    editBusy.value = false
  }
}

function applySuggestion(suggestion: AiSuggestion): void {
  showRemForm.value = true
  remForm.remediation_action = (suggestion.remediation_steps || []).join('；') || suggestion.risk_action || ''
  remForm.remediation_notes = [
    suggestion.root_cause ? `风险原因：${suggestion.root_cause}` : '',
    suggestion.verification_requirements?.length ? `复核要求：${suggestion.verification_requirements.join('；')}` : '',
    suggestion.limitations?.length ? `使用限制：${suggestion.limitations.join('；')}` : '',
  ].filter(Boolean).join('\n')
  remForm.attachments = ''
  actionError.value = ''
}

/* ------------------------------ 人工复核 ------------------------------ */

const reviewForm = reactive({ remediation_id: '', review_result: 'approved', review_comment: '', evidence_ids: [] as string[] })
const reviewBusy = ref(false)
const reviewError = ref('')
const submittedRemediations = computed(() => remediations.value.filter((rem) => rem.remediation_status === 'submitted'))
const canReview = computed(() => props.isAdmin && detail.value.processing_status === 'awaiting_review' && submittedRemediations.value.length > 0)

watch(submittedRemediations, (list) => {
  if (!list.length) { reviewForm.remediation_id = ''; return }
  // 默认优先选「非本人处理」的待复核整改，避免默认落入自审（后端仍会强校验 SELF_REVIEW_FORBIDDEN）
  const reviewable = list.filter((rem) => rem.handler_id !== props.currentUserId)
  const preferred = reviewable.length ? reviewable : list
  if (!reviewable.some((rem) => rem.remediation_id === reviewForm.remediation_id)) {
    reviewForm.remediation_id = preferred[preferred.length - 1].remediation_id
  }
}, { immediate: true })

function toggleReviewEvidence(id: string): void {
  reviewForm.evidence_ids = reviewForm.evidence_ids.includes(id)
    ? reviewForm.evidence_ids.filter((item) => item !== id)
    : [...reviewForm.evidence_ids, id]
}

async function doReview(): Promise<void> {
  if (reviewBusy.value) return
  reviewError.value = ''
  const remediationId = reviewForm.remediation_id || submittedRemediations.value[submittedRemediations.value.length - 1]?.remediation_id
  if (!remediationId) { reviewError.value = '没有待复核的整改记录。'; return }
  if (reviewForm.review_result === 'rejected' && !reviewForm.review_comment.trim()) {
    reviewError.value = '复核不通过必须填写原因。'
    return
  }
  reviewBusy.value = true
  try {
    await reviewRemediation(remediationId, {
      review_result: reviewForm.review_result as 'approved' | 'rejected' | 'additional_material',
      review_comment: reviewForm.review_comment.trim(),
      review_evidence_ids: reviewForm.evidence_ids,
    })
    Object.assign(reviewForm, { remediation_id: '', review_result: 'approved', review_comment: '', evidence_ids: [] })
    await refresh('人工复核已提交。')
  } catch (cause) {
    reviewError.value = apiMessage(cause, '人工复核失败')
  } finally {
    reviewBusy.value = false
  }
}

/* ------------------------------ 展示辅助 ------------------------------ */

const REVIEW_TONE: Record<string, string> = { approved: 'good', rejected: 'danger', additional_material: 'warn' }
const reviewLabel = (value: string): string => optionLabel(REVIEW_RESULTS, value)
const evidenceTypeLabel = (value: string): string => optionLabel(EVIDENCE_TYPES, value)
const sourceTypeLabel = (value: string): string => optionLabel(SOURCE_TYPES, value)
const verificationLabel = (value: string): string => optionLabel(VERIFICATION_STATUSES, value)
const stateLabel = (value: string): string => (PROCESSING_STATUSES.find((item) => item.value === value)?.label) || value || '—'
const remTone = (status: string): string => status === 'submitted' ? 'accent' : status === 'approved' ? 'good' : status === 'rejected' ? 'danger' : 'muted'
const operatorMeta = (type: string) => OPERATOR_TYPES[type] || { label: type || '系统', tone: 'muted' }
const actionLabel = (type: string): string => ACTION_LABELS[type] || type || '操作'
void loadAll()

const oldNew = (item: TimelineItem): string => {
  if (!item.old_value && !item.new_value) return ''
  const oldText = PROCESSING_STATUSES.some((s) => s.value === item.old_value) ? stateLabel(item.old_value) : (item.old_value || '—')
  const newText = PROCESSING_STATUSES.some((s) => s.value === item.new_value) ? stateLabel(item.new_value) : (item.new_value || '—')
  return `${oldText} → ${newText}`
}
</script>

<template>
  <div class="cw-drawer-overlay" @click.self="emit('close')">
    <aside class="cw-drawer cw-risk-drawer" role="dialog" aria-modal="true" :aria-label="`风险详情：${detail.item}`">
      <header class="cw-drawer-head">
        <div>
          <p class="cw-eyebrow">风险详情</p>
          <h3>{{ detail.item || risk.item }}</h3>
          <div class="cw-drawer-badges">
            <span class="cw-badge" :data-tone="level.tone">{{ level.label }}（{{ detail.risk_level }}）</span>
            <span class="cw-badge" :data-tone="state.tone">{{ state.label }}</span>
            <span class="cw-muted">risk_id：{{ shortId(detail.risk_id, 18) }}</span>
          </div>
        </div>
        <button type="button" class="cw-icon-btn" aria-label="关闭风险详情" @click="emit('close')">✕</button>
      </header>

      <nav class="cw-tabs" role="tablist" aria-label="风险详情分区">
        <button
          v-for="tab in TABS" :key="tab.key" type="button" role="tab" class="cw-tab"
          :class="{ 'is-active': activeTab === tab.key }" :aria-selected="activeTab === tab.key" @click="activeTab = tab.key"
        >
          {{ tab.label }}<small v-if="tabCount(tab.key) !== null">{{ tabCount(tab.key) }}</small>
        </button>
      </nav>

      <div class="cw-drawer-body">
        <p v-if="loading" class="cw-state" role="status">正在读取风险详情…</p>
        <p v-if="loadError" class="cw-inline-error" role="alert">部分数据加载失败：{{ loadError }} <button type="button" class="cw-link" @click="loadAll()">重试</button></p>
        <p v-if="notice" class="cw-inline-success" role="status">{{ notice }}</p>
        <p v-if="actionError" class="cw-inline-error" role="alert">{{ actionError }}</p>

        <!-- Tab 1 风险详情 -->
        <template v-if="activeTab === 'detail'">
          <dl class="cw-detail-grid">
            <div><dt>风险名称</dt><dd>{{ detail.item || '—' }}</dd></div>
            <div><dt>风险等级</dt><dd><span class="cw-badge" :data-tone="level.tone">{{ level.label }}</span></dd></div>
            <div class="cw-wide"><dt>风险依据 / 风险说明 <small>basis</small></dt><dd>{{ detail.basis || '—' }}</dd></div>
            <div class="cw-wide"><dt>整改建议</dt><dd>{{ detail.action || '—' }}</dd></div>
            <div><dt>是否需要验证</dt><dd>{{ detail.need_verify || '未标注' }}</dd></div>
            <div><dt>当前处理状态</dt><dd><span class="cw-badge" :data-tone="state.tone">{{ state.label }}</span> <small class="cw-muted">{{ state.value }}</small></dd></div>
          </dl>
          <p class="cw-muted cw-hint">风险 ID 与任务归属由后端校验；风险描述以后端 basis 字段为准（未单独提供 description 字段）。</p>

          <section class="cw-subsection" aria-label="处理人分配">
            <h4>处理人分配</h4>
            <p v-if="!isAdmin" class="cw-muted">普通用户可将风险分配给自己（当前账号：{{ currentUsername || currentUserId || '未登录' }}）；其他处理人需管理员分配。</p>
            <div v-if="isAdmin" class="cw-inline-form">
              <label class="cw-field">处理人（来自现有用户列表）
                <select v-model="assignTarget" class="cw-input">
                  <option value="" disabled>{{ handlerLoading ? '正在读取用户列表…' : '请选择处理人' }}</option>
                  <option v-if="currentUserId && !handlerOptions.some((user) => user.id === currentUserId)" :value="currentUserId">{{ currentUsername }}</option>
                  <option v-for="user in handlerOptions" :key="user.id" :value="user.id">{{ user.username }}{{ user.role === 'admin' ? '（管理员）' : '' }}</option>
                </select>
              </label>
              <button type="button" class="cw-btn cw-btn--primary" :disabled="assignBusy" @click="doAssign">{{ assignBusy ? '正在分配…' : '分配处理人' }}</button>
            </div>
            <div v-else class="cw-inline-form">
              <button type="button" class="cw-btn cw-btn--primary" :disabled="assignBusy" @click="doAssign">{{ assignBusy ? '正在分配…' : '分配给我自己' }}</button>
            </div>
            <p v-if="assignError" class="cw-inline-error" role="alert">{{ assignError }}</p>
            <p class="cw-muted">分配处理人会把待处理风险推进到「处理中」，不会跳过整改与人工复核。</p>
          </section>

          <ManualProcessing :key="`${taskId}/${detail.risk_id}`" :task-id="taskId" :row-key="detail.risk_id" :row-name="detail.item" />
        </template>

        <!-- Tab 2 证据依据 -->
        <template v-else-if="activeTab === 'evidence'">
          <div class="cw-subhead">
            <h4>证据依据 <small>{{ evidence.length }} 条</small></h4>
            <button type="button" class="cw-btn cw-btn--ghost" @click="showEvidenceForm = !showEvidenceForm">{{ showEvidenceForm ? '收起表单' : '新增证据' }}</button>
          </div>
          <form v-if="showEvidenceForm" class="cw-form" @submit.prevent="submitEvidence">
            <p v-if="evidenceError" class="cw-inline-error" role="alert">{{ evidenceError }}</p>
            <div class="cw-form-grid">
              <label class="cw-field">证据类型 *
                <select v-model="evForm.evidence_type" class="cw-input">
                  <option v-for="item in EVIDENCE_TYPES" :key="item.value" :value="item.value">{{ item.label }}</option>
                </select>
              </label>
              <label class="cw-field">来源类型 *
                <select v-model="evForm.source_type" class="cw-input">
                  <option v-for="item in SOURCE_TYPES" :key="item.value" :value="item.value">{{ item.label }}</option>
                </select>
              </label>
              <label class="cw-field cw-wide">证据名称 *<input v-model="evForm.evidence_name" class="cw-input" maxlength="200" placeholder="例如：SGS 保温测试报告 / 广告法第九条原文" /></label>
              <label class="cw-field cw-wide">证据内容<textarea v-model="evForm.evidence_content" class="cw-input" rows="3" maxlength="8000" placeholder="证据原文或关键内容摘要…" /></label>
              <label class="cw-field">来源 URL<input v-model="evForm.source_url" class="cw-input" maxlength="500" placeholder="https://…" /></label>
              <label class="cw-field">关联 Agent<input v-model="evForm.source_agent" class="cw-input" maxlength="80" placeholder="例如 agent_4 / 人工" /></label>
              <label class="cw-field">版本<input v-model="evForm.source_version" class="cw-input" maxlength="80" placeholder="例如 v2 / 2026-12" /></label>
              <label class="cw-field">核验状态
                <select v-model="evForm.verification_status" class="cw-input">
                  <option v-for="item in VERIFICATION_STATUSES" :key="item.value" :value="item.value">{{ item.label }}</option>
                </select>
              </label>
              <label class="cw-field">采集时间（北京时间，选填）<input v-model="evForm.captured_at" type="datetime-local" class="cw-input" /></label>
            </div>
            <p class="cw-muted">约束：AI 推断不能标记为官方证据（evidence_type=official_rule 且 source_type=ai 会被后端拒绝）。</p>
            <div class="cw-form-actions">
              <button type="button" class="cw-btn cw-btn--ghost" :disabled="evidenceBusy" @click="showEvidenceForm = false">取消</button>
              <button type="submit" class="cw-btn cw-btn--primary" :disabled="evidenceBusy">{{ evidenceBusy ? '正在保存…' : '保存证据' }}</button>
            </div>
          </form>

          <div v-if="!evidence.length" class="cw-state cw-state--empty"><strong>暂无证据记录</strong><span>可点击「新增证据」登记用户资料、官方规则或检测报告。</span></div>
          <ul v-else class="cw-evidence-list">
            <li v-for="item in evidence" :key="item.evidence_id" class="cw-evidence">
              <div class="cw-evidence-head">
                <span class="cw-badge" data-tone="info">{{ evidenceTypeLabel(item.evidence_type) }}</span>
                <span class="cw-badge" :data-tone="item.source_type === 'ai' ? 'warn' : item.source_type === 'external' ? 'accent' : 'muted'">{{ sourceTypeLabel(item.source_type) }}</span>
                <strong>{{ item.evidence_name || '未命名证据' }}</strong>
                <span v-if="item.source_type === 'ai'" class="cw-badge cw-badge--sm" data-tone="warn">AI 推断 · 非官方证据</span>
              </div>
              <p v-if="item.evidence_content" class="cw-evidence-content">{{ item.evidence_content }}</p>
              <dl class="cw-evidence-meta">
                <div v-if="item.source_url"><dt>来源 URL</dt><dd><a :href="item.source_url" target="_blank" rel="noopener noreferrer">{{ item.source_url }}</a></dd></div>
                <div v-if="item.source_agent"><dt>关联 Agent</dt><dd>{{ item.source_agent }}</dd></div>
                <div><dt>采集时间</dt><dd>{{ formatDateTime(item.captured_at) }}</dd></div>
                <div><dt>版本</dt><dd>{{ item.source_version || '—' }}</dd></div>
                <div><dt>核验状态</dt><dd>{{ verificationLabel(item.verification_status) }}</dd></div>
              </dl>
            </li>
          </ul>
        </template>

        <!-- Tab 3 整改记录 -->
        <template v-else-if="activeTab === 'remediation'">
          <AiSuggestionCard :key="`${taskId}/${detail.risk_id}`" :task-id="taskId" :risk-id="detail.risk_id" @apply="applySuggestion" />

          <div class="cw-subhead">
            <h4>整改记录 <small>{{ remediations.length }} 条 · 历史不覆盖</small></h4>
            <button type="button" class="cw-btn cw-btn--ghost" @click="showRemForm = !showRemForm">{{ showRemForm ? '收起表单' : '创建整改' }}</button>
          </div>
          <form v-if="showRemForm" class="cw-form" @submit.prevent="submitRemediationCreate">
            <p v-if="remError" class="cw-inline-error" role="alert">{{ remError }}</p>
            <div class="cw-form-grid">
              <label class="cw-field">处理人 *
                <select v-if="isAdmin" v-model="remForm.handler_id" class="cw-input">
                  <option v-if="currentUserId" :value="currentUserId">{{ currentUsername || currentUserId }}</option>
                  <option v-for="user in handlerOptions" :key="user.id" :value="user.id">{{ user.username }}</option>
                </select>
                <input v-else :value="currentUsername || currentUserId" class="cw-input" readonly />
              </label>
              <label class="cw-field cw-wide">整改措施 *<textarea v-model="remForm.remediation_action" class="cw-input" rows="3" maxlength="2000" placeholder="说明本次整改做了什么（必填）…" /></label>
              <label class="cw-field cw-wide">整改说明<textarea v-model="remForm.remediation_notes" class="cw-input" rows="2" maxlength="8000" placeholder="补充处理过程、核验依据…" /></label>
              <label class="cw-field cw-wide">附件 ID（逗号分隔）<input v-model="remForm.attachments" class="cw-input" placeholder="关联已有文件 ID，例如 file-1,file-2" /></label>
            </div>
            <p class="cw-muted">提交整改前必须：整改措施不为空 + 至少一个有效附件 + 当前风险状态允许提交（processing → awaiting_review）。</p>
            <div class="cw-form-actions">
              <button type="button" class="cw-btn cw-btn--ghost" :disabled="remBusy" @click="showRemForm = false">取消</button>
              <button type="submit" class="cw-btn cw-btn--primary" :disabled="remBusy">{{ remBusy ? '正在创建…' : '创建整改任务' }}</button>
            </div>
          </form>

          <div v-if="!remediations.length" class="cw-state cw-state--empty"><strong>暂无整改记录</strong><span>可先使用 AI 整改助手生成建议，再创建整改任务。</span></div>
          <ul v-else class="cw-rem-list">
            <li v-for="rem in remediations" :key="rem.remediation_id" class="cw-rem">
              <header class="cw-rem-head">
                <strong>整改 #{{ shortId(rem.remediation_id, 10) }}</strong>
                <span class="cw-badge" :data-tone="remTone(rem.remediation_status)">{{ REMEDIATION_STATUS_LABELS[rem.remediation_status] || rem.remediation_status }}</span>
                <span class="cw-muted">处理人 {{ rem.handler_id }}</span>
                <span class="cw-muted">创建 {{ formatDateTime(rem.created_at) }}</span>
                <span v-if="rem.submitted_at" class="cw-muted">提交 {{ formatDateTime(rem.submitted_at) }}</span>
              </header>
              <p class="cw-rem-action"><span>整改措施：</span>{{ rem.remediation_action || '未填写' }}</p>
              <p v-if="rem.remediation_notes" class="cw-muted">整改说明：{{ rem.remediation_notes }}</p>
              <p class="cw-muted">附件：{{ rem.attachment_ids?.length ? rem.attachment_ids.join('、') : '未关联附件' }}</p>

              <template v-if="rem.remediation_status === 'draft'">
                <div v-if="editingRem === rem.remediation_id" class="cw-subform">
                  <p v-if="editError" class="cw-inline-error" role="alert">{{ editError }}</p>
                  <label class="cw-field">整改措施 *<textarea v-model="editForm.remediation_action" class="cw-input" rows="2" maxlength="2000" /></label>
                  <label class="cw-field">整改说明<textarea v-model="editForm.remediation_notes" class="cw-input" rows="2" maxlength="8000" /></label>
                  <label class="cw-field">附件 ID（逗号分隔，至少一个）<input v-model="editForm.attachments" class="cw-input" placeholder="file-1,file-2" /></label>
                  <div class="cw-form-actions">
                    <button type="button" class="cw-btn cw-btn--ghost" :disabled="editBusy" @click="editingRem = null">取消</button>
                    <button type="button" class="cw-btn cw-btn--primary" :disabled="editBusy" @click="doSubmit(rem)">{{ editBusy ? '正在提交…' : '确认提交整改' }}</button>
                  </div>
                </div>
                <button v-else type="button" class="cw-btn cw-btn--primary cw-btn--sm" @click="openSubmit(rem)">提交整改</button>
              </template>
              <p v-else-if="rem.remediation_status === 'submitted'" class="cw-muted">已提交，等待管理员人工复核。</p>
            </li>
          </ul>
        </template>

        <!-- Tab 4 人工复核 -->
        <template v-else-if="activeTab === 'review'">
          <div class="cw-subhead">
            <h4>人工复核 <small>{{ reviews.length }} 条</small></h4>
          </div>
          <div v-if="!reviews.length" class="cw-state cw-state--empty"><strong>暂无复核记录</strong><span>整改提交后，由管理员执行人工复核。</span></div>
          <ul v-else class="cw-review-list">
            <li v-for="item in reviews" :key="item.review_id" class="cw-review">
              <header>
                <span class="cw-badge" :data-tone="REVIEW_TONE[item.review_result] || 'muted'">{{ reviewLabel(item.review_result) }}</span>
                <strong>复核人 {{ item.reviewer_id || '—' }}</strong>
                <span class="cw-muted">{{ formatDateTime(item.reviewed_at) }}</span>
              </header>
              <p v-if="item.review_comment"><span class="cw-muted">复核意见：</span>{{ item.review_comment }}</p>
              <p v-if="item.review_evidence_ids?.length" class="cw-muted">复核证据：{{ item.review_evidence_ids.join('、') }}</p>
              <p class="cw-muted">关联整改：{{ shortId(item.remediation_id, 12) }}</p>
            </li>
          </ul>

          <section v-if="isAdmin" class="cw-subsection" aria-label="执行人工复核">
            <h4>执行人工复核</h4>
            <p v-if="!canReview" class="cw-muted">
              当前状态：{{ state.label }}。仅当风险处于「已整改待复核」且存在已提交的整改记录时可复核。
            </p>
            <form v-else class="cw-form" @submit.prevent="doReview">
              <p v-if="reviewError" class="cw-inline-error" role="alert">{{ reviewError }}</p>
              <div class="cw-form-grid">
                <label class="cw-field">待复核整改
                  <select v-model="reviewForm.remediation_id" class="cw-input">
                    <option v-for="rem in submittedRemediations" :key="rem.remediation_id" :value="rem.remediation_id">整改 #{{ shortId(rem.remediation_id, 10) }} · {{ rem.remediation_action?.slice(0, 24) || '未填写措施' }}</option>
                  </select>
                </label>
                <label class="cw-field">复核结果 *
                  <select v-model="reviewForm.review_result" class="cw-input">
                    <option v-for="item in REVIEW_RESULTS" :key="item.value" :value="item.value">{{ item.label }}</option>
                  </select>
                </label>
                <label class="cw-field cw-wide">复核意见<textarea v-model="reviewForm.review_comment" class="cw-input" rows="3" maxlength="1000" :placeholder="reviewForm.review_result === 'rejected' ? '复核不通过必须填写原因（必填）' : '复核意见（选填）…'" /></label>
              </div>
              <fieldset v-if="evidence.length" class="cw-fieldset">
                <legend>复核证据（选填）</legend>
                <label v-for="item in evidence" :key="item.evidence_id" class="cw-check">
                  <input type="checkbox" :checked="reviewForm.evidence_ids.includes(item.evidence_id)" @change="toggleReviewEvidence(item.evidence_id)" />
                  {{ item.evidence_name || shortId(item.evidence_id, 10) }}
                </label>
              </fieldset>
              <p class="cw-muted">仅管理员可复核；整改处理人不能复核自己的整改（后端返回 SELF_REVIEW_FORBIDDEN）。复核结果将通过/不通过/需补充材料写回七状态。</p>
              <div class="cw-form-actions">
                <button type="submit" class="cw-btn cw-btn--primary" :disabled="reviewBusy">{{ reviewBusy ? '正在提交复核…' : '提交复核' }}</button>
              </div>
            </form>
          </section>
          <p v-else class="cw-muted">仅管理员可执行人工复核；普通用户可查看复核记录。</p>
        </template>

        <!-- Tab 5 操作历史 -->
        <template v-else>
          <div class="cw-subhead">
            <h4>操作历史 <small>最新优先 · 只读（append-only）</small></h4>
          </div>
          <div v-if="!timeline.length" class="cw-state cw-state--empty"><strong>暂无操作记录</strong><span>分配处理人、新增证据、创建/提交整改、人工复核都会记录在此。</span></div>
          <ol v-else class="cw-timeline">
            <li v-for="item in timeline" :key="item.log_id" class="cw-tl-item" :data-type="item.operator_type">
              <span class="cw-tl-dot" :data-tone="operatorMeta(item.operator_type).tone" />
              <div class="cw-tl-body">
                <div class="cw-tl-head">
                  <span class="cw-badge cw-badge--sm" :data-tone="operatorMeta(item.operator_type).tone">{{ operatorMeta(item.operator_type).label }}</span>
                  <strong>{{ actionLabel(item.action_type) }}</strong>
                  <span class="cw-muted">{{ formatDateTime(item.created_at) }}</span>
                </div>
                <p class="cw-tl-desc">{{ item.description || '—' }}</p>
                <p class="cw-tl-meta cw-muted">
                  操作人：{{ item.operator_id || '—' }}
                  <template v-if="oldNew(item)"> · 状态：{{ oldNew(item) }}</template>
                </p>
              </div>
            </li>
          </ol>
        </template>
      </div>

      <footer class="cw-drawer-foot">
        <span class="cw-muted">状态：{{ state.label }} · 共 {{ remediations.length }} 条整改 / {{ reviews.length }} 条复核 / {{ timeline.length }} 条历史</span>
        <div class="cw-head-actions">
          <button type="button" class="cw-btn cw-btn--ghost" :disabled="loading" @click="loadAll()">刷新</button>
          <button type="button" class="cw-btn cw-btn--primary" @click="emit('close')">关闭</button>
        </div>
      </footer>
    </aside>
  </div>
</template>
