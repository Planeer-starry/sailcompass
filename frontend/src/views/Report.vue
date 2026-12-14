<template>
  <section class="report">
    <header class="workspace-header report-head" :class="{ 'report-head--arrival': animateHeading }">
      <a class="action-button return-link" href="#/report">
        <AppIcon name="chevron" /> 报告工作台
      </a>
      <div class="report-heading">
        <h1 class="title">{{ reportTitle }}</h1>
        <ReportActions v-if="task" :key="task.id" :task="task"
          :busy="store.loading || recheckingCompliance || rechecking || revising || Boolean(complianceUpdating)"
          @deleted="onReportDeleted" />
      </div>
      <p v-if="task" class="report-meta">{{ reportMeta }}</p>
      <p v-if="task?.status === 'done'" class="report-opportunity">
        <AppIcon name="bars" /> 市场机会评分
        <strong>{{ task.opportunity_score == null ? '未评分' : `${task.opportunity_score} / 5` }}</strong>
      </p>
      <p v-if="task?.demo" class="demo-notice">{{ task.demo_notice || '当前为演示数据，仅供预览。' }}</p>
    </header>

    <p v-if="showLoading" class="report-state bento-card" role="status">正在载入任务…</p>
    <p v-else-if="loadError" class="report-state report-state--error bento-card" role="alert">{{ loadError }}</p>

    <ReportStatusSummary v-else-if="task" :task="task" :rows="complianceRows" :ready="store.ready"
      :pending="store.pendingCount" :verdict="verdict" :release-text="releaseText"
      :stale="task.compliance_review?.state === 'stale'" @locate="onLocatePending" />

    <div v-if="reportVisible" class="report-layout" :class="{ 'report-layout--review': store.ready }">
      <div class="report-content">
        <StageProgress v-if="!serial || task?.status === 'failed'" :task="task" @retry="onRetry" />
        <ExecutionDetails v-if="task && serial" ref="executionPanel" :key="task.id" :task="task"
          :data="execution" :loading="executionLoading" :error="executionError"
          :busy="store.loading || recheckingCompliance || revising" @retry="reloadExecution"
          @recover="onRetry()" @recheck="recheckFromSummary" @edit="openAuditEdit" />
        <p v-if="retryError" class="report-state report-state--error bento-card" role="alert">{{ retryError }}</p>
        <p v-if="task && !serial" class="legacy-workflow-note">此报告使用旧版流程。</p>

        <ProductSummary v-if="store.ready && task?.info" :info="task.info" />
        <SectionTabs
          :sections="sections"
          :active-section="activeSection"
          :needs-review="reviewSections"
          :workflow-version="task?.workflow_version"
          :section-states="serial ? sectionStates : undefined"
          @change="onSectionChange"
        />

        <div ref="sectionContent" class="section-content">
          <ComplianceReview v-if="serial && activeSection === 'compliance'" :review="task?.compliance_review"
            :running="sectionStates.compliance === 'running' || recheckingCompliance" />

          <section v-if="preview || streamText || activeSection !== 'compliance' || !complianceRows.length"
            class="section-body bento-card" :aria-label="sectionTitle">
            <div v-if="preview" class="preview-banner" role="status">
              <span>预览第 {{ preview.version }} 版</span>
              <button type="button" class="action-button" @click="store.clearPreview()"><AppIcon name="close" /> 退出预览</button>
            </div>
            <div v-if="streamText && !preview" class="stream-preview">
              <p role="status">{{ streamLabel }}</p>
              <StreamText :key="activeSection" :content="streamText" />
            </div>
            <MarkdownView v-else-if="displayContent" :key="taskId ?? undefined" :content="displayContent" :cache-size="4" />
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
                :disabled="recheckingCompliance"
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
              :rows="complianceRows"
              :pending="store.pendingCount"
              :updating-key="complianceUpdating"
              :platform="task?.info?.platform"
              :findings="releaseReview?.findings"
              :sources="releaseReview?.evidence"
              @change-status="onComplianceChange"
            />
          </div>
        </div>
        <GlossaryPanel v-if="store.ready" title="关键术语" :entries="keyTerms" :groups="termGroups" class="glossary-strip" />
      </div>

      <aside v-if="store.ready" id="report-review-panel" class="review-panel" :class="{ 'is-expanded': reviewExpanded }"
        aria-labelledby="review-panel-title">
        <header class="review-head bento-card">
          <span class="review-icon"><AppIcon name="shield" /></span>
          <div>
            <h2 id="review-panel-title">审阅与导出</h2>
            <p>{{ releaseText }}</p>
            <button v-if="store.pendingCount" type="button" class="risk-quick" @click="onLocatePending">
              {{ store.pendingCount }} 项红黄风险待处理 <AppIcon name="arrow" />
            </button>
            <p v-if="redYellowCount">已处理 {{ Math.max(0, redYellowCount - store.pendingCount) }} / {{ redYellowCount }} 项红黄风险</p>
            <p v-else-if="releaseReview && !store.pendingCount">当前无待处理的红黄风险。</p>
          </div>
          <button type="button" class="action-button review-toggle" :aria-expanded="reviewExpanded"
            aria-controls="report-review-tools" @click="reviewExpanded = !reviewExpanded">
            {{ reviewExpanded ? '收起操作' : '展开操作' }} <AppIcon name="chevron" />
          </button>
        </header>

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
            <p v-if="actionError" class="action-error" role="alert">{{ actionError }}</p>
            <p v-if="limitReached" class="limit-hint" role="status">
              已达 {{ revisionLimit }} 版上限，请先删除历史
            </p>

            <form v-if="rewriteOpen && !preview" id="report-rewrite-form" class="rewrite-form" @submit.prevent="onRevise">
              <label class="rewrite-label" for="rewrite-instruction">{{ directEdit ? '编辑本段正文' : '改写要求' }}</label>
              <textarea
                id="rewrite-instruction"
                v-model="instruction"
                class="rewrite-input"
                :rows="directEdit ? 8 : 3"
                :placeholder="directEdit ? '输入修改后的完整正文' : '例如：更简洁，突出 12 小时保温'"
                :disabled="revising"
              ></textarea>
              <div class="rewrite-actions">
                <button
                  type="submit"
                  class="btn btn--primary"
                  :disabled="revising || !instruction.trim() || limitReached || (directEdit && instruction.trim() === activeContent.trim())"
                >
                  {{ revising ? (directEdit ? '保存中…' : '改写中…') : directEdit ? '保存正文' : '提交改写' }}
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

        <footer id="export-region" class="region-slot export-region" data-slot="export">
          <ExportDialog
            v-if="task"
            :key="task.id"
            ref="exportDialog"
            :task-id="task.id"
            :sections="sections"
            :workflow-version="task.workflow_version"
            :compliance-block="complianceBlock"
            :release-block="releaseBlock"
            :locate-pending="store.pendingCount > 0"
            :preset-contents="presetContents"
            :preset-section="presetSection"
            @close="onExportClose"
            @locate-pending="onLocatePending"
          />
        </footer>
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
        <button class="action-button" type="button" :disabled="recheckingCompliance" @click="recheckFromSummary">
          {{ recheckingCompliance ? '正在重新审查…' : '重新审查' }}
        </button>
        <button v-if="verdict === 'NEEDS_REVIEW' || verdict === 'BLOCKED' || complianceRows.some(row => row.need_verify === '是')"
          class="action-button" type="button" @click="openHumanReview">查看人工复核项</button>
        <button class="action-button next-export" type="button" @click="openReportExport"><AppIcon name="download" /> 导出当前报告</button>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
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
import StreamText from '@/components/common/StreamText.vue'
import RevisionHistory from '@/components/report/RevisionHistory.vue'
import ChatPanel from '@/components/report/ChatPanel.vue'
import GlossaryPanel from '@/components/report/GlossaryPanel.vue'
import { findGlossaryTerm, REPORT_KEY_TERMS } from '@/data/glossary'
import ComplianceTable from '@/components/compliance/ComplianceTable.vue'
import ComplianceReview from '@/components/compliance/ComplianceReview.vue'
import ExecutionDetails from '@/components/report/ExecutionDetails.vue'
import ExportDialog from '@/components/report/ExportDialog.vue'
import ReportEvidence from '@/components/report/ReportEvidence.vue'
import ReportStatusSummary from '@/components/report/ReportStatusSummary.vue'
import type { ComplianceRow } from '@/api/endpoints/tasks'
import type { ComplianceStatus } from '@/api/endpoints/compliance'
import { useTaskStore } from '@/stores/task'
import { deriveSectionStates, useTaskStream } from '@/composables/useTaskStream'
import { isSerialWorkflow, reportSection, reportStages, reviewBlockReason, STAGE_LABELS } from '@/data/reportWorkflow'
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
const releaseBlock = computed(() => {
  if (verdict.value === 'BLOCKED') return '合规审查已阻断发布。请处理风险并重新审查。'
  if (verdict.value === 'NEEDS_REVIEW') return '仍有需要人工复核的结论，请核实证据后重新审查。'
  if (serial.value && executionLoading.value) return '正在读取发布判断。'
  return ''
})
const releaseText = computed(() => {
  if (!store.ready) return '尚未生成'
  if (verdict.value === 'BLOCKED') return '发布已阻断'
  if (store.pendingCount) return '等待处理风险'
  if (complianceBlock.value) return '等待合规核验'
  if (verdict.value === 'NEEDS_REVIEW') return '等待人工复核'
  if (verdict.value === 'PASS' || verdict.value === 'WARNING') {
    return task.value?.demo ? '可导出演示稿' : '可申请导出'
  }
  return '发布状态未知'
})
const complianceBlock = computed(() => reviewBlockReason(task.value))
const reviewSections = computed(() => task.value?.compliance_review?.state === 'stale'
  ? [...new Set([...store.needsReview, 'compliance'])] : store.needsReview)
const sections = computed<TaskSections>(() => store.sections)
const activeSection = computed<TaskSection>(() => store.section)
const sectionContent = ref<HTMLElement>()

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
  store.section = section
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

async function openHumanReview(): Promise<void> {
  if (serial.value) store.section = 'compliance'
  await nextTick()
  if (await complianceTable.value?.locateReview()) return
  const panel = executionPanel.value?.$el as HTMLDetailsElement | undefined
  if (panel) {
    panel.open = true
    const decision = panel.querySelector<HTMLDetailsElement>('.review-evidence')
    if (decision) decision.open = true
    const target = decision ?? panel
    target.scrollIntoView?.({ block: 'start' })
    target.querySelector('summary')?.focus({ preventScroll: true })
  }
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
  reviewExpanded.value = true
  await nextTick()
  if (limitReached.value) {
    document.getElementById('report-review-tools')?.scrollIntoView?.({ block: 'start' })
    return
  }
  actionError.value = ''
  directEdit.value = editText
  instruction.value = editText ? activeContent.value : ''
  rewriteOpen.value = true
  await nextTick()
  document.getElementById('rewrite-instruction')?.focus()
}

async function openReportExport(): Promise<void> {
  reviewExpanded.value = true
  await nextTick()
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

/** 重跑合规体检：按前后待处理数对比提示新增项，<=0 提示无新增。 */
async function onRecheckCompliance(): Promise<void> {
  if (recheckingCompliance.value) return
  complianceError.value = ''
  complianceNotice.value = ''
  recheckingCompliance.value = true
  const result = await store.recheckCompliance()
  recheckingCompliance.value = false
  if (result === null) {
    complianceError.value = store.error || '合规重新体检失败，请重试。'
    return
  }
  const added = Math.max(0, result.pendingDelta)
  if (serial.value) {
    complianceNotice.value = complianceBlock.value ? '尚未取得当前版本的核验结果。'
      : added > 0 ? `核验完成，新增 ${added} 项待处理风险。` : '核验完成，无新增待处理风险。'
    return
  }
  complianceNotice.value =
    added > 0 ? `合规重跑完成，新增 ${added} 项需处理` : '合规重跑完成，无新增待处理项'
}

/** 状态变更即落库并回填 pending；失败保留原值并提示。 */
async function onComplianceChange(rowKey: string, status: ComplianceStatus): Promise<void> {
  if (complianceUpdating.value) return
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
const directEdit = ref(false)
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
  if (!rewriteOpen.value && directEdit.value) {
    directEdit.value = false
    instruction.value = ''
  }
  rewriteOpen.value = !rewriteOpen.value
}

/** 改写当前段；响应带 quality 时 store 已同步第 4 段内容。 */
async function onRevise(): Promise<void> {
  const text = instruction.value.trim()
  if (!text || revising.value || (directEdit.value && text === activeContent.value.trim())) return
  actionError.value = ''
  revising.value = true
  const patch = directEdit.value ? { content: text } : { instruction: text }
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
  exportDialog.value?.openWithPreset(section, content, version)
}

function onExportClose(): void {
  exportPreset.value = null
}

watch(activeSection, () => {
  rewriteOpen.value = false
  directEdit.value = false
  instruction.value = ''
  actionError.value = ''
})
</script>

<style scoped>
.report :deep(:is(button, .action-button, .action-icon, .action-card)) { --action-hover-shadow: none; }

.report-layout {
  display: grid;
  min-width: 0;
  align-items: start;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--sp-6);
}

.report-content,
.section-content,
.review-panel {
  display: grid;
  min-width: 0;
  gap: var(--sp-4);
}

@media (min-width: 1180px) {
  .report-layout--review {
    grid-template-columns: minmax(0, 2.57fr) minmax(275px, 1fr);
  }

  .review-panel { align-self: stretch; align-content: start; }
  .review-head { position: sticky; top: 82px; z-index: 2; }

  .review-panel :deep(.export-summary) {
    align-items: stretch;
    flex-direction: column;
  }
}

.review-head {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
  padding: 16px;
  background: var(--c-card);
  color: var(--c-ink);
}

.review-head h2 {
  margin: 0;
  font-size: 16px;
  line-height: 23px;
}

.review-head p { margin: 2px 0 0; color: var(--c-ink-2); }

.review-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex: none;
  border-radius: 12px;
  background: var(--c-selected);
  color: var(--c-primary);
  font-size: 18px;
}

.report-head {
  flex-direction: column;
  align-items: stretch;
  gap: var(--sp-2);
}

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

.report-heading { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: var(--sp-2) var(--sp-4); }
.report-heading h1 { min-width: 0; overflow-wrap: anywhere; }
.report-opportunity { display: inline-flex; align-items: center; align-self: flex-start; gap: var(--sp-2); margin: 0; padding: var(--sp-1) var(--sp-2); border-radius: var(--r-control); background: var(--c-selected); color: var(--c-primary); }

.stream-preview {
  min-width: 0;
  padding: var(--sp-4);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
}

.stream-preview p { margin: 0 0 var(--sp-3); color: var(--c-primary); font-weight: 700; }

.return-link {
  align-self: flex-start;
}

.return-link .app-icon {
  transform: rotate(180deg);
}

.title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-title);
  line-height: var(--lh-title);
  overflow-wrap: anywhere;
}

.demo-notice {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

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
.report { display: grid; gap: var(--sp-4); min-width: 0; }
.report-meta { margin: 0; color: var(--c-ink-2); overflow-wrap: anywhere; }
.report-head { padding-block-end: var(--sp-3); }
.review-tools { display: grid; gap: var(--sp-3); min-width: 0; }
.risk-quick { display: inline-flex; align-items: center; gap: 4px; padding: 4px 0; border: 0;
  background: none; color: var(--c-primary); font: inherit; font-weight: 650; cursor: pointer; text-align: start; }
.review-toggle { display: none; }
.review-toggle .app-icon { rotate: 90deg; }
.review-toggle[aria-expanded="true"] .app-icon { rotate: -90deg; }
.market-evidence, .report-next { padding: var(--bento-padding); background: var(--c-card); }
.market-evidence summary { cursor: pointer; font-weight: 650; }
.report-next h2 { margin: 0 0 10px; font-size: 17px; }
.next-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.next-export { color: var(--c-primary); font-weight: 700; }
:deep(.execution), :deep(.review-evidence), #report-review-tools { scroll-margin-block-start: 90px; }
@media (max-width: 1179px) {
  .review-toggle { display: inline-flex; margin-inline-start: auto; flex: none; }
  .review-panel:not(.is-expanded) .review-tools { display: none; }
}
@media (max-width: 480px) {
  .review-head { flex-wrap: wrap; gap: 8px; }
  .review-head > div { flex: 1 1 115px; }
  .report-head { display: grid; grid-template-columns: minmax(0, 1fr) auto; justify-content: stretch; }
  .report-heading { display: contents; }
  .report-head .return-link { grid-row: 1; grid-column: 1; justify-self: start; }
  .report-heading > :deep(.field-anchor) { grid-row: 1; grid-column: 2; }
  .report-heading .title, .report-meta, .report-opportunity, .demo-notice { grid-column: 1 / -1; }
  .report-opportunity { justify-self: start; }
}
</style>
