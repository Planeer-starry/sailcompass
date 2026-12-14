<template>
  <section class="report">
    <header class="workspace-header report-head" :class="{ 'report-head--arrival': animateHeading }">
      <div class="report-context">
        <a class="return-link" href="#/report"><AppIcon name="chevron" /> 报告工作台</a>
        <span v-if="task" class="report-meta">{{ reportMeta }}</span>
        <details v-if="task?.demo" class="demo-notice">
          <summary><AppIcon name="info" /> 演示数据 · 非模型生成</summary>
          <p>{{ task.demo_notice || '当前为演示数据，仅供预览。' }}</p>
        </details>
      </div>
      <div class="report-heading">
        <h1 class="title">{{ reportTitle }}</h1>
        <p v-if="task?.status === 'done'" class="report-opportunity">
          <AppIcon name="bars" /> 市场机会评分
          <strong>{{ task.opportunity_score == null ? '未评分' : `${task.opportunity_score} / 5` }}</strong>
        </p>
        <div v-if="task" class="heading-actions">
          <button v-if="serial && reportVisible" class="action-button open-trace" type="button" aria-haspopup="dialog"
            @click="traceOpen = true"><AppIcon name="compass" /> 智能体证据</button>
          <ReportActions :key="task.id" :task="task" :busy="store.loading || busy" @deleted="onReportDeleted" />
          <button v-if="store.ready && reportVisible" class="action-button next-export" type="button"
            :class="{ 'next-export--ready': release.state === 'ready' }" @click="openReportExport">
            <template v-if="release.state === 'ready'"><AppIcon name="download" /> 导出当前报告</template>
            <template v-else><AppIcon name="shield" /> 查看导出条件<span class="visually-hidden">，导出当前报告前需核验</span></template>
          </button>
        </div>
      </div>
    </header>

    <p v-if="showLoading" class="report-state bento-card" role="status">正在载入任务…</p>
    <p v-else-if="loadError" class="report-state report-state--error bento-card" role="alert">{{ loadError }}</p>

    <ReportStatusSummary v-else-if="task" :task="task" :rows="complianceRows" :ready="store.ready"
      :pending="store.pendingCount" :verdict="verdict" :release-text="releaseText"
      :stale="task.compliance_review?.state === 'stale'" :loading="executionLoading" :error="Boolean(executionError)"
      @locate="onLocatePending" @trace="openExecution()" @review="showReview" />

    <AgentTracePanel v-if="traceOpen && task && serial && reportVisible" :key="task.id" :task="task"
      :data="execution" :release="release" :pending="store.pendingCount" :error="executionError" :loading="executionLoading"
      @close="traceOpen = false" @records="jumpTrace($event ? 'decision' : 'records')" @locate="jumpTrace('locate')"
      @inspect="jumpTrace($event)" />

    <SectionEditor v-if="editor && task && serial" :task-id="task.id" :section="activeSection"
      :original="editor.original" :version="editor.version" :busy="revising" :error="actionError"
      :conflict="editor.conflict || (!revising && editor.original !== activeContent)"
      @save="saveDirect" @close="closeDirect" />

    <div v-if="reportVisible" class="report-layout" :class="{ 'report-layout--review': store.ready }">
      <div class="report-content">
        <StageProgress v-if="!serial || task?.status === 'failed'" :task="task" @retry="onRetry" />
        <p v-if="retryError" class="report-state report-state--error bento-card" role="alert">{{ retryError }}</p>
        <p v-if="task && !serial" class="legacy-workflow-note">此报告使用旧版流程。</p>

        <ProductSummary v-if="store.ready && task?.info && !serial" :info="task.info" />
        <SectionTabs
          :panel-id="panelId"
          :sections="sections"
          :active-section="activeSection"
          :needs-review="reviewSections"
          :workflow-version="task?.workflow_version"
          :section-states="serial ? sectionStates : undefined"
          @change="onSectionChange"
        />

        <div :id="panelId" ref="sectionContent" class="section-content" role="tabpanel" :aria-label="sectionTitle" tabindex="0">
          <ProductSummary v-if="serial && store.ready && task?.info" :key="task.id" :info="task.info" compact />
          <ComplianceReview v-if="serial && activeSection === 'compliance'" tabindex="-1" :review="task?.compliance_review"
            :running="sectionStates.compliance === 'running' || recheckingCompliance" @inspect="inspectSource" />

          <section v-if="preview || streamText || activeSection !== 'compliance' || !complianceRows.length"
            class="section-body bento-card" :aria-label="sectionTitle">
            <div v-if="serial && canRevise && store.ready && displayContent && !preview" class="document-tools">
              <span><AppIcon :name="STAGE_ICONS[activeSection]" /> {{ sectionTitle }}
                <small v-if="verifiedVersion">已核验 v{{ verifiedVersion }}</small>
              </span>
              <button class="text-action" type="button" :disabled="busy || limitReached" @click="openRewrite(true)">
                <AppIcon name="edit" /> 编辑正文
              </button>
            </div>
            <ListingClaims v-if="serial && task && activeSection === 'listing' && store.ready && displayContent && !preview && !streamText"
              :key="task.id" :task-id="task.id" :content="displayContent"
              :version="revisionState?.current === displayContent ? revisionState.current_version : undefined" />
            <div v-if="preview" class="preview-banner" role="status">
              <span>预览第 {{ preview.version }} 版</span>
              <button type="button" class="action-button" @click="store.clearPreview()"><AppIcon name="close" /> 退出预览</button>
            </div>
            <div v-if="streamText && !preview" class="stream-preview">
              <p role="status">{{ streamLabel }}</p>
              <StreamText :key="activeSection" :content="streamText" />
            </div>
            <MarkdownView v-else-if="displayContent" :key="taskId ?? undefined" :content="displayContent" :cache-size="4" report-document />
            <p v-else class="section-empty">{{ stateHint }}</p>
          </section>
          <ListingKeywords v-if="activeSection === 'listing' && displayContent && !streamText" :content="displayContent" />
          <details v-if="activeSection === 'compliance' && complianceRows.length && displayContent && !preview && !streamText"
            class="market-evidence bento-card">
            <summary>合规审查正文</summary>
            <MarkdownView :content="displayContent" :cache-size="4" />
          </details>
          <details v-if="serial && activeSection === 'insight' && !preview && store.ready" class="market-evidence bento-card">
            <summary>市场结论与来源</summary>
            <p v-if="executionLoading">正在读取来源记录…</p>
            <ReportEvidence v-else :findings="marketFindings" show-missing-source />
          </details>

          <div v-if="complianceVisible || (task && mountedComplianceTask === task.id)" v-show="complianceVisible"
            id="compliance-region" class="region-slot compliance-region" data-slot="compliance">
            <div v-if="store.ready" class="compliance-actions">
              <button
                type="button"
                class="btn recheck-btn"
                :disabled="busy"
                @click="onRecheckCompliance"
              >
                <AppIcon name="refresh" />
                {{ serial ? recheckingCompliance ? '核验中…' : '重新核验前三步' : recheckingCompliance ? '体检中…' : '重新体检' }}
              </button>
              <a class="compliance-link" href="#/settings/compliance-rules"><AppIcon name="book" /> 合规规则库</a>
              <a v-if="task" class="compliance-link" :href="'#/certificates?report=' + encodeURIComponent(task.id)">
                <AppIcon :name="workspaceIcons.certificates" /> 证书核验
              </a>
              <p v-if="complianceNotice" class="recheck-notice" role="status">{{ complianceNotice }}</p>
            </div>
            <p v-if="complianceError" class="compliance-error" role="alert">{{ complianceError }}</p>
            <ComplianceTable
              v-if="complianceRows.length"
              ref="complianceTable"
              :task-id="task?.id"
              :rows="complianceRows"
              :pending="store.pendingCount"
              :updating-key="complianceUpdating || (busy ? 'locked' : null)"
              :platform="task?.info?.platform"
              :findings="releaseReview?.findings"
              :sources="releaseReview?.evidence"
              @change-status="onComplianceChange"
            />
          </div>
        </div>
        <ExecutionDetails v-if="task && serial" ref="executionPanel" :key="task.id" :task="task"
          :data="execution" :loading="executionLoading" :error="executionError" :busy="store.loading || busy"
          @retry="reloadExecution" @refresh="refreshTask" @recover="onRetry()" @recheck="recheckFromSummary" @edit="openAuditEdit" />
        <GlossaryPanel v-if="store.ready" title="关键术语" :entries="keyTerms" :groups="termGroups" class="glossary-strip" />
      </div>

      <aside v-if="store.ready" id="report-review-panel" class="review-panel" :class="{ 'is-expanded': reviewExpanded }"
        aria-labelledby="review-panel-title">
        <ReportReleasePanel :release="release" :serial="serial" :expanded="reviewExpanded" :verdict="verdict"
          :compliance-block="complianceBlock" :pending="store.pendingCount" :red-yellow-count="redYellowCount"
          :loading="executionLoading" :pending-mismatch="pendingMismatch" :busy="busy"
          @toggle="reviewExpanded = !reviewExpanded" @review="showReview" @locate="onLocatePending"
          @decision="openExecution(true)" @recheck="recheckFromSummary" @refresh="refreshTask" @retry="reloadExecution">
          <footer id="export-region" class="region-slot export-region" data-slot="export">
            <ExportDialog v-if="task" :key="task.id" ref="exportDialog" :task-id="task.id"
              :sections="sections" :workflow-version="task.workflow_version" :demo="task.demo"
              :compliance-block="complianceBlock" :release-block="release.reason"
              :locate-pending="store.pendingCount > 0 && !complianceBlock" :preset-contents="presetContents"
              :preset-section="presetSection" @close="onExportClose" @locate-pending="onLocatePending" />
          </footer>
        </ReportReleasePanel>

        <div id="report-review-tools" class="review-tools">
        <ChatPanel v-if="task" :key="task.id" :task-id="task.id" :section="activeSection" :blocked-reason="chatBlockedReason">
          <template v-if="canRevise" #header-actions>
            <div class="section-actions">
              <button
                type="button"
                class="btn"
                :aria-expanded="rewriteOpen"
                :aria-controls="rewriteOpen && !preview ? 'report-rewrite-form' : undefined"
                :disabled="revising || limitReached || Boolean(preview)"
                @click="toggleRewrite"
              >
                {{ rewriteOpen ? '收起改写' : '改写本段' }}
              </button>
              <button
                v-if="activeSection === 'quality'"
                type="button"
                class="btn"
                :disabled="rechecking"
                @click="onRecheckQuality"
              >
                {{ rechecking ? '质检中…' : '重新质检' }}
              </button>
            </div>
          </template>

          <template v-if="canRevise" #before-chat>
            <p v-if="actionError && !editor" class="action-error" role="alert">{{ actionError }}</p>
            <p v-if="limitReached" class="limit-hint" role="status">
              已达 {{ revisionLimit }} 版上限，请先删除历史
            </p>

            <form v-if="rewriteOpen && !preview" id="report-rewrite-form" class="rewrite-form" @submit.prevent="onRevise">
              <label class="rewrite-label" for="rewrite-instruction">改写要求</label>
              <textarea
                id="rewrite-instruction"
                v-model="instruction"
                class="rewrite-input"
                rows="3"
                placeholder="例如：更简洁，突出已确认的容量和材质"
                :disabled="revising"
              ></textarea>
              <div class="rewrite-actions">
                <button
                  type="submit"
                  class="btn btn--primary"
                  :disabled="revising || !instruction.trim() || limitReached"
                >
                  {{ revising ? '改写中…' : '提交改写' }}
                </button>
                <button type="button" class="btn" :disabled="revising" @click="rewriteOpen = false">
                  取消
                </button>
              </div>
            </form>
          </template>
        </ChatPanel>

        <RevisionHistory
          v-if="canRevise && store.ready && task"
          :task-id="task.id"
          :section="activeSection"
          @export-version="onExportVersion"
        />

        <TaskUsagePanel v-if="task" :key="task.id" :task-id="task.id" :task-status="task.status"
          :workflow-version="task.workflow_version" />
        </div>
      </aside>
    </div>
    <section v-if="reportVisible && store.ready && task" class="report-next bento-card" aria-labelledby="report-next-title">
      <h2 id="report-next-title">下一步操作</h2>
      <div class="next-actions">
        <button v-if="store.pendingCount" class="action-button" type="button" @click="onLocatePending">处理风险</button>
        <button class="action-button" type="button" :disabled="revising" @click="openRewrite()">修改内容</button>
        <button class="action-button" type="button" :disabled="busy" @click="recheckFromSummary">
          {{ recheckingCompliance ? '正在重新审查…' : '重新审查' }}
        </button>
        <button v-if="verdict === 'NEEDS_REVIEW' || verdict === 'BLOCKED' || complianceRows.some(row => row.need_verify === '是')"
          class="action-button" type="button" @click="openHumanReview">查看人工复核项</button>
        <button v-if="serial" class="action-button" type="button" @click="openExecution()"><AppIcon name="report" /> 查看执行记录</button>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { reportHeadingPreview, routeTransitionActive } from '@/router/routeTransitions'
import { getTask, type Task, type TaskSection, type TaskSections } from '@/api/endpoints/tasks'
import { evidenceTime } from '@/api/endpoints/reportExecution'
import { useReportExecution } from '@/composables/useReportExecution'
import type { RevisionSection } from '@/api/endpoints/sections'
import AppIcon from '@/components/common/AppIcon.vue'
import StageProgress from '@/components/workbench/StageProgress.vue'
import ProductSummary from '@/components/report/ProductSummary.vue'
import ReportActions from '@/components/report/ReportActions.vue'
import TaskUsagePanel from '@/components/report/TaskUsagePanel.vue'
import SectionTabs from '@/components/report/SectionTabs.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import ListingKeywords from '@/components/report/ListingKeywords.vue'
import ListingClaims from '@/components/report/ListingClaims.vue'
import SectionEditor from '@/components/report/SectionEditor.vue'
import StreamText from '@/components/common/StreamText.vue'
import RevisionHistory from '@/components/report/RevisionHistory.vue'
import ChatPanel from '@/components/report/ChatPanel.vue'
import GlossaryPanel from '@/components/report/GlossaryPanel.vue'
import { findGlossaryTerm, REPORT_KEY_TERMS } from '@/data/glossary'
import ComplianceTable from '@/components/compliance/ComplianceTable.vue'
import ComplianceReview from '@/components/compliance/ComplianceReview.vue'
import ExecutionDetails from '@/components/report/ExecutionDetails.vue'
import AgentTracePanel from '@/components/report/AgentTracePanel.vue'
import ExportDialog from '@/components/report/ExportDialog.vue'
import ReportEvidence from '@/components/report/ReportEvidence.vue'
import ReportStatusSummary from '@/components/report/ReportStatusSummary.vue'
import type { ComplianceRow } from '@/api/endpoints/tasks'
import type { ComplianceStatus } from '@/api/endpoints/compliance'
import { useTaskStore } from '@/stores/task'
import { deriveSectionStates, useTaskStream } from '@/composables/useTaskStream'
import { isSerialWorkflow, reportSection, reportStages, reviewBlockReason, STAGE_ICONS, STAGE_LABELS } from '@/data/reportWorkflow'
import ReportReleasePanel from '@/components/report/ReportReleasePanel.vue'
import { reportRelease, recheckMessage } from '@/components/report/reportRelease'
import { workspaceIcons } from '@/data/workspaceIcons'

const keyTerms = REPORT_KEY_TERMS.map(findGlossaryTerm).filter((term) => term !== undefined)
const termGroups = [
  { label: '商品刊登', entries: keyTerms.slice(0, 4) },
  { label: '合规审阅', entries: keyTerms.slice(4) },
]
const route = useRoute()
const router = useRouter()
const store = useTaskStore()
const animateHeading = !routeTransitionActive.value

const loaded = ref(false)
const loadError = ref('')
const retryError = ref('')
const streamTaskId = ref<string | null>(null)
const streamDrafts = ref<Partial<TaskSections>>({})
const streamInterrupted = ref(false)

const taskId = computed<string | null>(() => {
  const id = route.params.taskId
  return typeof id === 'string' && id ? id : null
})

const task = computed<Task | null>(() => store.current?.id === taskId.value ? store.current : null)
const reportTitle = computed(() => {
  const preview = reportHeadingPreview.value
  const loadingTitle = !loadError.value && preview?.id === taskId.value ? preview?.title : ''
  return task.value?.info.product || loadingTitle || '出海四项报告'
})
const serial = computed(() => isSerialWorkflow(task.value?.workflow_version))
const { data: execution, error: executionError, loading: executionLoading, reload: reloadExecution } = useReportExecution(task)
const releaseReview = computed(() => execution.value?.review)
const verdict = computed(() => releaseReview.value?.overall_status)
const marketFindings = computed(() => releaseReview.value?.findings.filter((finding) => finding.source === 'insight') ?? [])
const reportMeta = computed(() => {
  const current = task.value
  if (!current) return ''
  return [current.info?.platform, current.info?.market, current.created ? evidenceTime(current.created) : '']
    .filter(Boolean).join(' · ')
})
const busy = computed(() => recheckingCompliance.value || rechecking.value || revising.value || Boolean(complianceUpdating.value))
const pendingMismatch = computed(() => typeof releaseReview.value?.pending_count === 'number'
  && releaseReview.value.pending_count !== store.pendingCount)
const release = computed(() => reportRelease({
  task: task.value, pending: store.pendingCount, review: releaseReview.value,
  loading: executionLoading.value, error: Boolean(executionError.value), busy: busy.value,
}))
const releaseText = computed(() => release.value.label)
const complianceBlock = computed(() => reviewBlockReason(task.value))
const reviewSections = computed(() => task.value?.compliance_review?.state === 'stale'
  ? [...new Set([...store.needsReview, 'compliance'])] : store.needsReview)
const sections = computed<TaskSections>(() => store.sections)
const activeSection = computed<TaskSection>(() => store.section)
const panelId = useId()
const sectionContent = ref<HTMLElement>()
const verifiedVersion = computed(() => {
  const section = activeSection.value
  if (complianceBlock.value || section === 'quality' || section === 'compliance') return
  return task.value?.compliance_review?.checks[section]?.version
})

watch(activeSection, (_section, _previous, onCleanup) => {
  const panel = sectionContent.value
  if (!panel?.animate || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const animation = panel.animate([{ opacity: .65 }, { opacity: 1 }], {
    duration: 215, easing: 'cubic-bezier(.16, 1, .3, 1)',
  })
  onCleanup(() => animation.cancel())
}, { flush: 'post' })
const sectionTitle = computed(() => STAGE_LABELS[activeSection.value])
const sectionStates = computed(() => deriveSectionStates(task.value))
const activeContent = computed(() => serial.value && sectionStates.value[activeSection.value] !== 'done'
  ? '' : sections.value[activeSection.value] ?? '')
const showLoading = computed(() => !loaded.value || store.loading)
const reportVisible = computed(() => !showLoading.value && !loadError.value)
const streamText = computed(() => {
  if (task.value?.status === 'done') return ''
  const state = sectionStates.value[activeSection.value]
  if (state === 'done' || (serial.value && state === 'waiting')) return ''
  return streamDrafts.value[activeSection.value] ?? ''
})
const streamLabel = computed(() => {
  if (task.value?.status === 'failed') return '生成中断 · 以下为未完成片段'
  return streamInterrupted.value ? '连接中断 · 等待完整段落' : '正在生成 · 实时预览'
})

const stateHint = computed(() => {
  const state = sectionStates.value[activeSection.value]
  if (serial.value && activeSection.value === 'compliance' && state === 'waiting') return '前三步完成后开始合规检测。'
  if (state === 'running') return '该段落正在生成，完成后自动更新。'
  if (state === 'waiting') return '该段落尚未生成。'
  if (state === 'failed') return '该段落生成失败，可点击上方「重试」。'
  return '该段落暂无内容。'
})

watch(
  [() => route.params.section, () => task.value?.id, () => task.value?.workflow_version],
  ([value, id, version]) => {
    if (!id) return
    const requested = reportSection(value)
    const order = reportStages(version)
    store.section = requested && order.includes(requested) ? requested : order[0]
  },
  { immediate: true },
)

watch(
  taskId,
  async (id, previousId, onCleanup) => {
    const request = new AbortController()
    onCleanup(() => request.abort())
    streamTaskId.value = null
    streamDrafts.value = {}
    streamInterrupted.value = false
    loadError.value = ''
    retryError.value = ''
    loaded.value = false
    if (!id) return
    if (previousId !== id) {
      store.clearPreview()
    }
    try {
      const { task: current } = await getTask(id, request.signal)
      if (request.signal.aborted) return
      store.setTask(current)
      if (!['done', 'failed'].includes(current.status)) streamTaskId.value = id
    } catch (error) {
      if (!request.signal.aborted) loadError.value = error instanceof Error ? error.message : '报告读取失败。'
    } finally {
      if (!request.signal.aborted) loaded.value = true
    }
  },
  { immediate: true },
)

const stream = useTaskStream(streamTaskId, {
  onFallback: () => { streamInterrupted.value = true },
  onPreview: (section, offset, text) => {
    const current = streamDrafts.value[section] ?? ''
    if (offset === 0) streamDrafts.value[section] = text
    else if (offset === current.length) streamDrafts.value[section] = current + text
  },
  onUpdate: (updated) => {
    store.setTask(updated)
    if (updated.status === 'done') streamDrafts.value = {}
    loaded.value = true
  },
})

async function onRetry(fromStage?: string): Promise<void> {
  const id = taskId.value
  if (!id || store.loading) return
  retryError.value = ''
  const updated = await store.retry(fromStage)
  if (taskId.value !== id) return
  if (!updated) {
    retryError.value = store.error || '暂时无法重试，请稍后再试。'
    return
  }
  streamDrafts.value = {}
  streamInterrupted.value = false
  if (streamTaskId.value === id) stream.restart()
  else streamTaskId.value = id
}

function onSectionChange(section: TaskSection): void {
  const wasReading = sectionContent.value && sectionContent.value.getBoundingClientRect().top < 0
  store.section = section
  if (wasReading) void nextTick(() => sectionContent.value?.scrollIntoView?.({ block: 'start' }))
}

function onReportDeleted(id: string): void {
  if (taskId.value !== id) return
  const overview = {
    product: 'ProductOverview', insight: 'MarketInsights', listing: 'ListingOverview',
    compliance: 'ComplianceOverview', quality: 'ProductOverview',
  }[activeSection.value]
  streamTaskId.value = null
  store.$reset()
  void router.replace({ name: overview })
}

const complianceRows = computed<ComplianceRow[]>(() => task.value?.compliance_rows ?? [])
const redYellowCount = computed(() => complianceRows.value.filter((row) => ['红', '黄'].includes(row.risk_level)).length)
const complianceVisible = computed(() => !serial.value || activeSection.value === 'compliance')
const mountedComplianceTask = ref<string>()
watch([() => task.value?.id, complianceVisible], ([id, visible]) => {
  if (id && visible) mountedComplianceTask.value = id
})
const complianceTable = ref<InstanceType<typeof ComplianceTable> | null>(null)
const executionPanel = ref<InstanceType<typeof ExecutionDetails> | null>(null)
const traceOpen = ref(false)
watch([taskId, () => route.query?.evidence], ([, requested]) => {
  traceOpen.value = requested === '1' && route.query?.pending !== '1'
}, { immediate: true })

async function jumpTrace(target: TaskSection | 'locate' | 'records' | 'decision'): Promise<void> {
  traceOpen.value = false
  await nextTick()
  if (target === 'locate') return onLocatePending()
  if (target === 'records' || target === 'decision') return openExecution(target === 'decision')
  if (store.previewVersion?.section === target) store.clearPreview()
  return inspectSource(target)
}

const reviewExpanded = ref(false)
watch(taskId, () => { reviewExpanded.value = false })
const complianceUpdating = ref<string | null>(null)
const complianceError = ref('')
const recheckingCompliance = ref(false)
const complianceNotice = ref('')

async function onLocatePending(): Promise<void> {
  if (serial.value) store.section = 'compliance'
  await nextTick()
  await complianceTable.value?.locateFirst()
}

async function inspectSource(section: TaskSection): Promise<void> {
  store.section = section
  await nextTick()
  sectionContent.value?.focus({ preventScroll: true })
  sectionContent.value?.scrollIntoView?.({ block: 'start' })
}

async function showReview(): Promise<void> {
  if (serial.value) store.section = 'compliance'
  await nextTick()
  const review = sectionContent.value?.querySelector<HTMLElement>('.compliance-review') ?? sectionContent.value
  if (!review) return
  review.focus({ preventScroll: true })
  review.scrollIntoView?.({ block: 'start' })
}

async function openHumanReview(): Promise<void> {
  if (serial.value) store.section = 'compliance'
  await nextTick()
  if (await complianceTable.value?.locateReview()) return
  openExecution(true)
}

function openExecution(withDecision = false): void {
  const panel = executionPanel.value?.$el as HTMLDetailsElement | undefined
  if (!panel) return
  panel.open = true
  const decision = withDecision ? panel.querySelector<HTMLDetailsElement>('.review-evidence') : null
  if (decision) decision.open = true
  const target = decision ?? panel
  target.scrollIntoView?.({ block: 'start' })
  target.querySelector('summary')?.focus({ preventScroll: true })
}

async function refreshTask(): Promise<void> {
  const id = taskId.value
  if (!id || busy.value) return
  const updated = await store.loadTask(id)
  if (taskId.value !== id) return
  retryError.value = updated ? '' : store.error || '暂时无法刷新报告。'
}

async function recheckFromSummary(): Promise<void> {
  if (serial.value) store.section = 'compliance'
  await nextTick()
  document.querySelector<HTMLButtonElement>('#compliance-region .recheck-btn')?.scrollIntoView?.({ block: 'center' })
  await onRecheckCompliance()
}

function openAuditEdit(section: TaskSection): void {
  store.section = section
  void openRewrite(true)
}

async function openRewrite(editText = false): Promise<void> {
  if (!canRevise.value) store.section = 'listing'
  store.clearPreview()
  await nextTick()
  if (limitReached.value) {
    reviewExpanded.value = true
    await nextTick()
    document.getElementById('report-review-tools')?.scrollIntoView?.({ block: 'start' })
    return
  }
  actionError.value = ''
  if (editText && serial.value) {
    if (busy.value || !activeContent.value.trim()) return
    rewriteOpen.value = false
    const current = revisionState.value
    editor.value = {
      original: activeContent.value, version: current?.current === activeContent.value ? current.current_version : undefined,
      conflict: false,
    }
    return
  }
  reviewExpanded.value = true
  instruction.value = ''
  rewriteOpen.value = true
  await nextTick()
  document.getElementById('rewrite-instruction')?.focus()
}

async function openReportExport(): Promise<void> {
  exportDialog.value?.openDialog()
}

let locatedRiskReport: string | null = null
watch([() => route.query?.pending, taskId, complianceTable, routeTransitionActive], ([pending, id, table, transitioning]) => {
  if (pending !== '1') {
    locatedRiskReport = null
    return
  }
  if (!id || !table || task.value?.id !== id || transitioning || locatedRiskReport === id) return
  locatedRiskReport = id
  void onLocatePending()
}, { flush: 'post' })

async function onRecheckCompliance(): Promise<void> {
  const id = taskId.value
  if (!id || busy.value) return
  const before = complianceRows.value
  complianceError.value = ''
  complianceNotice.value = ''
  recheckingCompliance.value = true
  const result = await store.recheckCompliance()
  recheckingCompliance.value = false
  if (taskId.value !== id) return
  if (result === null) {
    complianceError.value = store.error || '合规重新体检失败，请重试。'
    return
  }
  complianceNotice.value = complianceBlock.value ? '尚未取得当前版本的核验结果。'
    : recheckMessage(before, complianceRows.value, result, serial.value)
}

/** 状态变更即落库并回填 pending；失败保留原值并提示。 */
async function onComplianceChange(rowKey: string, status: ComplianceStatus): Promise<void> {
  if (busy.value) return
  complianceNotice.value = ''
  complianceError.value = ''
  complianceUpdating.value = rowKey
  try {
    await store.setComplianceStatus(rowKey, status)
  } catch (err) {
    complianceError.value = err instanceof Error ? err.message : '状态更新失败，请重试。'
  } finally {
    complianceUpdating.value = null
  }
}

const canRevise = computed(() => activeSection.value !== 'compliance')

const preview = computed(() => {
  const current = store.previewVersion
  return current && current.section === activeSection.value ? current : null
})
const displayContent = computed(() => preview.value?.content ?? activeContent.value)
const chatBlockedReason = computed(() => {
  if (preview.value) return '退出历史版本预览后可追问当前段落。'
  if (activeContent.value.trim() || (activeSection.value === 'compliance' && task.value?.compliance_rows.length)) return ''
  return '该段生成后可继续追问。'
})

const revisionState = computed(() => store.revisions[activeSection.value])
const revisionLimit = computed(() => revisionState.value?.limit ?? 0)
const limitReached = computed(() => {
  const state = revisionState.value
  return state ? state.history.length >= state.limit : false
})

const actionError = ref('')
const rewriteOpen = ref(false)
const editor = ref<{ original: string; version?: number; conflict: boolean }>()
const instruction = ref('')
const revising = ref(false)
const rechecking = ref(false)

const exportDialog = ref<InstanceType<typeof ExportDialog> | null>(null)
const exportPreset = ref<{ section: TaskSection; content: string } | null>(null)
const presetContents = computed<Record<string, string>>(() =>
  exportPreset.value ? { [exportPreset.value.section]: exportPreset.value.content } : {},
)
const presetSection = computed(() => exportPreset.value?.section)

function toggleRewrite(): void {
  actionError.value = ''
  rewriteOpen.value = !rewriteOpen.value
}

function closeDirect(): void {
  if (revising.value) return
  editor.value = undefined
  actionError.value = ''
}

async function saveDirect(content: string): Promise<void> {
  const snapshot = editor.value
  const section = activeSection.value
  if (!snapshot || snapshot.conflict || busy.value || limitReached.value || section === 'quality' || section === 'compliance'
    || !content.trim() || content.trim() === snapshot.original.trim() || snapshot.original !== activeContent.value) return
  actionError.value = ''
  revising.value = true
  const result = await store.reviseSection(section, { content, original: snapshot.original })
  revising.value = false
  if (editor.value !== snapshot) return
  if (!result) {
    snapshot.conflict = store.revisionConflict
    actionError.value = store.error || '暂时无法保存正文，草稿已保留。'
    return
  }
  closeDirect()
  await nextTick()
  sectionContent.value?.querySelector<HTMLButtonElement>('.document-tools button')?.focus({ preventScroll: true })
}

/** 改写当前段；响应带 quality 时 store 已同步第 4 段内容。 */
async function onRevise(): Promise<void> {
  const text = instruction.value.trim()
  if (!text || revising.value) return
  actionError.value = ''
  revising.value = true
  const patch = { instruction: text }
  const result = await store.reviseSection(activeSection.value as RevisionSection, patch)
  revising.value = false
  if (result === null) {
    actionError.value = store.error || '改写失败，请重试。'
    return
  }
  store.clearPreview()
  rewriteOpen.value = false
  instruction.value = ''
}

/** 重新质检：store 完成替换并拉取任务详情，needs_review 徽标随之清除。 */
async function onRecheckQuality(): Promise<void> {
  if (rechecking.value) return
  actionError.value = ''
  rechecking.value = true
  const quality = await store.recheckQuality()
  rechecking.value = false
  if (quality === null) {
    actionError.value = store.error || '重新质检失败，请重试。'
    return
  }
  store.clearPreview()
}

/** 导出本版：用该历史版本内容预选导出对话框。 */
function onExportVersion(content: string, version: number): void {
  const section = activeSection.value
  exportPreset.value = { section, content }
  const historical = revisionState.value?.current_version !== version
  exportDialog.value?.openWithPreset(section, content, historical ? version : undefined)
}

function onExportClose(): void {
  exportPreset.value = null
}

watch([taskId, activeSection], () => {
  rewriteOpen.value = false
  editor.value = undefined
  instruction.value = ''
  actionError.value = ''
})
</script>

<style scoped>
.report :deep(:is(button, .action-button, .action-icon, .action-card)) { --action-hover-shadow: none; }

.report {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
  min-width: 0;
  --report-toolbar-offset: 85px;
}
.report-layout, .report-content, .section-content, .review-panel, .review-tools {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 12px;
  min-width: 0;
}
.report-layout { align-items: start; gap: 16px; }
.report-content :deep(.section-tabs) {
  position: sticky;
  top: calc(var(--topbar-h) + 6px);
  z-index: 3;
}
.section-content:focus-visible, .section-content :deep(.compliance-review:focus-visible) {
  outline: 2px solid var(--c-primary);
  outline-offset: 3px;
  border-radius: var(--r-card);
}
@media (min-width: 1180px) {
  .report-layout--review { grid-template-columns: minmax(0, 1fr) clamp(276px, 23vw, 345px); }
}

.report-head { display: grid; gap: 6px; grid-template-columns: minmax(0, 1fr); padding: 14px 22px 17px; }
.report-context, .report-heading, .heading-actions, .document-tools, .document-tools > span {
  display: flex;
  align-items: center;
  gap: 6px 12px;
  flex-wrap: wrap;
  min-width: 0;
}
.report-context { color: var(--c-ink-2); font-size: 13px; }
.report-heading h1 { min-width: 0; margin: 0; color: var(--c-ink); font-size: var(--fs-title); line-height: 1.35; overflow-wrap: anywhere; }
.heading-actions { margin-inline-start: auto; gap: 8px; }
.heading-actions :deep(.action-button) { min-block-size: 40px; border-radius: 10px; }
.heading-actions .open-trace { color: var(--c-primary); background: var(--c-selected); border-color: var(--c-selected-line); }
.heading-actions .open-trace:hover { border-color: var(--c-primary); }
.heading-actions .next-export--ready { background: var(--c-rail); color: var(--c-white); border-color: transparent; }
.heading-actions .next-export--ready:hover { background: var(--c-primary-hover); }
.report-opportunity {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin: 0;
  padding: 4px 9px;
  font-size: 12px;
  border-radius: 7px;
  background: var(--c-selected);
  color: var(--c-primary);
}
.report-opportunity strong { font-variant-numeric: tabular-nums; }
.report-meta { overflow-wrap: anywhere; }
.return-link, .demo-notice summary, .text-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 0;
  border-radius: 6px;
  color: var(--c-primary);
  font: inherit;
  font-weight: 650;
  cursor: pointer;
  text-decoration: none;
}
.return-link { margin-inline-start: -4px; padding-block: 4px; }
.return-link:hover, .text-action:hover { text-decoration: underline; }
.return-link .app-icon { transform: rotate(180deg); }
.return-link:focus-visible, .demo-notice summary:focus-visible, .text-action:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.demo-notice { margin-inline-start: auto; color: var(--c-yellow); }
.demo-notice summary { display: flex; width: fit-content; min-height: 28px; padding-inline: 9px; background: var(--c-yellow-bg); color: inherit; font-size: 12px; }
.demo-notice summary::-webkit-details-marker { display: none; }
.demo-notice p { margin: 5px 0 0; }
.demo-notice[open] { flex-basis: 100%; }
.document-tools { justify-content: space-between; padding-bottom: 9px; border-bottom: 1px solid var(--c-line); }
.document-tools > span { font-weight: 700; gap: 7px; font-size: 15px; }
.document-tools .app-icon { color: var(--c-primary); }
.document-tools small { color: var(--c-ink-2); font-size: 12px; font-weight: 500; }
.text-action { color: var(--c-primary); background: transparent; padding: 6px 0; font-size: 13px; }
.text-action:disabled { color: var(--c-ink-2); cursor: not-allowed; }

@media (prefers-reduced-motion: no-preference) {
  .report-head--arrival {
    animation: report-head-arrival var(--motion-fast);
  }
}

@keyframes report-head-arrival {
  from { opacity: .65; transform: translateY(4px); }
  to { opacity: 1; transform: none; }
}

.legacy-workflow-note { margin: 0; color: var(--c-ink-2); font-size: 13px; }

.stream-preview {
  min-width: 0;
  padding: var(--sp-4);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
}

.stream-preview p { margin: 0 0 var(--sp-3); color: var(--c-primary); font-weight: 700; }

.report-state {
  margin: 0;
  padding: var(--sp-3) var(--sp-4);

  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.report-state--error {
  background: var(--c-red-bg);
  border-color: var(--c-red);
  color: var(--c-red);
}

.section-body {
  min-width: 0;
  padding: clamp(15px, 1.7vw, 26px);
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.section-empty {
  margin: 0;
  padding: var(--sp-4);
  background: var(--c-card);
  border: 1px dashed var(--c-line);
  border-radius: var(--r-card);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.preview-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--sp-2);
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-primary);
  border-radius: var(--r-control);
  background: var(--c-selected);
  color: var(--c-primary);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.section-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.btn {
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-size: var(--fs-body);
  cursor: pointer;
}

.btn:hover {
  background: var(--c-selected);
}

.btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.btn:disabled {
  border-color: var(--c-disabled);
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.btn--primary {
  border-color: var(--c-primary);
  background: var(--c-primary);
  color: var(--c-card);
}

.btn--primary:hover {
  background: var(--c-primary-hover);
}

.btn--primary:disabled {
  border-color: var(--c-disabled);
  background: var(--c-disabled);
  color: var(--c-ink-2);
}

.action-error {
  margin: 0;
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.limit-hint {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.rewrite-form {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding-block-end: var(--sp-3);
  border-block-end: 1px solid var(--c-line);
}

.rewrite-label {
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.rewrite-input {
  width: 100%;
  box-sizing: border-box;
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  resize: vertical;
}

.rewrite-input:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.rewrite-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: var(--sp-2);
}

.region-slot:empty {
  display: none;
}

/* 手机端键盘聚焦追问时折叠导出区，避免输入被推挤。 */
@media (max-width: 767px) {
  .report,
  .report-layout {
    gap: var(--sp-4);
  }

  .export-region {
    padding-bottom: env(safe-area-inset-bottom);
  }

  :global(body.chat-input-active .export-region) {
    display: none;
  }
}

.compliance-error {
  margin: 0 0 var(--sp-2);
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.compliance-region { display: grid; min-width: 0; gap: 12px; grid-template-columns: minmax(0, 1fr); }
.compliance-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--sp-1) var(--sp-2);
}

.recheck-btn, .compliance-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  padding-inline: var(--sp-2);
}
.recheck-btn .app-icon, .compliance-link .app-icon { color: var(--c-primary); }
.compliance-link { border-radius: var(--r-control); color: var(--c-primary); text-decoration: none; }
.compliance-link:hover { background: var(--c-selected); }
.compliance-link:focus-visible { outline: none; box-shadow: var(--focus-ring); }

.recheck-notice {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-selected);
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}
.market-evidence, .report-next { padding: var(--bento-padding); background: var(--c-card); }
.market-evidence summary { cursor: pointer; font-weight: 650; }
.report-next h2 { margin: 0 0 10px; font-size: 17px; }
.next-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.section-content, :deep(.execution), :deep(.review-evidence), :deep(.compliance-review),
:deep(.md-body :is(h2, h3)), #report-review-tools { scroll-margin-block-start: var(--report-toolbar-offset); }
@media (max-width: 1179px) {
  .review-panel:not(.is-expanded) .review-tools { display: none; }
}
@media (max-width: 767px) {
  .report { --report-toolbar-offset: 109px; gap: 11px; }
  .report-layout, .report-content, .section-content { gap: 11px; }
  .report-head { padding: 12px 14px; gap: 8px; }
  .report-context { font-size: 12px; gap: 3px 8px; }
  .report-meta { order: 3; flex: 1 0 100%; }
  .report-heading { gap: 8px; }
  .heading-actions { margin-inline-start: 0; }
  .heading-actions :deep(.action-button) { min-block-size: 44px; font-size: 13px; padding-inline: 10px; }
  .document-tools > span { font-size: 14px; }
  .recheck-btn, .compliance-link { min-height: 44px; }
}
@media (max-width: 480px) {
  .heading-actions { width: 100%; gap: 5px; }
  .heading-actions :deep(.action-button) { padding-inline: 7px; }
  .heading-actions :deep(.action-button .app-icon) { display: none; }
  .heading-actions .next-export { flex: 1; }
  .report-opportunity { padding: 2px 5px; }
  .demo-notice summary { padding-inline: 5px; font-size: 11px; }
  .report-heading h1 { font-size: 21px; }
  .report-head { padding: 10px 12px 12px; }
  .report-opportunity .app-icon { display: none; }
}
</style>
