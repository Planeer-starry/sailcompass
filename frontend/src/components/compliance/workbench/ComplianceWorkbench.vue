<script setup lang="ts">
/**
 * 合规检测工作台（放在报告页「合规检测」分区内）：
 * 页面头 → 商品信息 → 四 Agent 协作流程 → 风险总览 → 风险列表（抽屉） → 报告导出中心。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import type { Task } from '@/api/endpoints/tasks'
import {
  getRiskStatistics,
  getTaskAgents,
  getTaskAudit,
  type AgentsResponse,
  type AuditResponse,
  type RiskItem,
  type RiskStatistics,
} from '@/api/endpoints/complianceWorkflow'
import { useSessionStore } from '@/stores/session'
import { errorText, formatDateTime, shortId, taskStatusLabel } from '@/utils/complianceFormatter'
import RiskOverviewDashboard from './RiskOverviewDashboard.vue'
import ComplianceAgentWorkflow from './ComplianceAgentWorkflow.vue'
import ComplianceRiskTable from './ComplianceRiskTable.vue'
import ComplianceRiskDrawer from './ComplianceRiskDrawer.vue'
import ReportExportPanel from './ReportExportPanel.vue'
import './compliance-workbench.css'

const props = defineProps<{ task: Task }>()
const session = useSessionStore()

const isAdmin = computed(() => session.user?.role === 'admin')
const currentUserId = computed(() => session.user?.id || '')
const currentUsername = computed(() => session.user?.username || '')
const info = computed(() => props.task.info || ({} as Task['info']))

const stats = ref<RiskStatistics | null>(null)
const statsLoading = ref(false)
const statsError = ref('')
const agents = ref<AgentsResponse | null>(null)
const audit = ref<AuditResponse | null>(null)
const agentLoading = ref(false)
const agentError = ref('')
const refreshTick = ref(0)
const drawerRisk = ref<RiskItem | null>(null)
const agentRef = ref<InstanceType<typeof ComplianceAgentWorkflow> | null>(null)

let statsController: AbortController | undefined
let agentController: AbortController | undefined

async function loadStats(): Promise<void> {
  statsController?.abort()
  const request = statsController = new AbortController()
  statsLoading.value = true
  statsError.value = ''
  try {
    stats.value = await getRiskStatistics({ task_id: props.task.id }, request.signal)
  } catch (cause) {
    if (!request.signal.aborted) statsError.value = errorText(cause, '风险统计加载失败')
  } finally {
    if (statsController === request) statsLoading.value = false
  }
}

async function loadAgents(): Promise<void> {
  agentController?.abort()
  const request = agentController = new AbortController()
  agentLoading.value = true
  agentError.value = ''
  const [agentsResult, auditResult] = await Promise.allSettled([
    getTaskAgents(props.task.id, request.signal),
    getTaskAudit(props.task.id, request.signal),
  ])
  if (request.signal.aborted) return
  if (agentsResult.status === 'fulfilled') agents.value = agentsResult.value
  if (auditResult.status === 'fulfilled') audit.value = auditResult.value
  const failed = [agentsResult, auditResult].find((r) => r.status === 'rejected') as PromiseRejectedResult | undefined
  if (failed) agentError.value = errorText(failed.reason, 'Agent 审查记录加载失败')
  agentLoading.value = false
}

function reloadStats(): void { void loadStats(); refreshTick.value += 1 }
function onRechecked(): void { void loadAgents(); reloadStats() }
function onDrawerChanged(): void { reloadStats() }

function scrollTo(id: string): void {
  const el = document.getElementById(id)
  el?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
}

watch(() => props.task, () => {
  // 任务重新载入（重新审查 / 刷新报告）后，联动刷新统计、Agent 记录与风险列表
  drawerRisk.value = null
  void loadStats()
  void loadAgents()
  refreshTick.value += 1
}, { immediate: true })

defineExpose({
  locatePending: () => scrollTo('cw-risks'),
  focusRiskList: () => scrollTo('cw-risks'),
  recheck: () => agentRef.value?.runRecheck?.(),
})

onBeforeUnmount(() => {
  statsController?.abort()
  agentController?.abort()
})
</script>

<template>
  <div class="cw">
    <header class="cw-header">
      <div class="cw-header-title">
        <h2>合规检测</h2>
        <p>AI 智能审查 · 风险识别 · 人工整改 · 独立复核</p>
      </div>
      <div class="cw-header-actions">
        <button type="button" class="cw-btn cw-btn--ghost" @click="scrollTo('cw-agents')">查看审查流程</button>
        <a class="cw-btn cw-btn--ghost" href="#/settings/compliance-rules">合规规则库</a>
        <button type="button" class="cw-btn cw-btn--primary" @click="scrollTo('cw-reports')">导出报告</button>
      </div>
    </header>

    <section class="cw-card cw-product" aria-label="商品信息">
      <header class="cw-card-head">
        <div>
          <h3>商品信息</h3>
          <p>当前检测任务：{{ shortId(task.id, 12) }} · {{ taskStatusLabel(task.status) }}</p>
        </div>
        <span class="cw-badge" :data-tone="task.status === 'done' ? 'good' : task.status === 'failed' ? 'danger' : 'accent'">{{ taskStatusLabel(task.status) }}</span>
      </header>
      <dl class="cw-product-grid">
        <div><dt>商品名称</dt><dd>{{ info.product || '未提供' }}</dd></div>
        <div><dt>商品型号 / 规格参数</dt><dd>{{ info.params || '未提供' }}</dd></div>
        <div><dt>类目</dt><dd>{{ info.category || '未提供' }}</dd></div>
        <div><dt>目标市场</dt><dd>{{ info.market || '未提供' }}</dd></div>
        <div><dt>销售平台</dt><dd>{{ info.platform || '未提供' }}</dd></div>
        <div><dt>检测时间</dt><dd>{{ formatDateTime(task.created) }}</dd></div>
        <div><dt>当前检测任务</dt><dd :title="task.id">{{ shortId(task.id, 16) }}</dd></div>
        <div>
          <dt>检测状态</dt>
          <dd>
            <span class="cw-badge" :data-tone="task.status === 'done' ? 'good' : task.status === 'failed' ? 'danger' : 'accent'">{{ taskStatusLabel(task.status) }}</span>
            <small class="cw-muted"> · 工作流 v{{ task.workflow_version ?? 1 }}</small>
          </dd>
        </div>
      </dl>
    </section>

    <ComplianceAgentWorkflow
      ref="agentRef"
      :task-id="task.id" :task-status="task.status" :agents="agents" :audit="audit"
      :loading="agentLoading" :error="agentError" @rechecked="onRechecked" @retry="loadAgents"
    />

    <RiskOverviewDashboard :stats="stats" :loading="statsLoading" :error="statsError" @retry="loadStats" />

    <ComplianceRiskTable
      :task-id="task.id" :is-admin="isAdmin" :current-user-id="currentUserId" :current-username="currentUsername"
      :refresh-tick="refreshTick" @open="drawerRisk = $event" @changed="onDrawerChanged"
    />

    <ReportExportPanel :task-id="task.id" />

    <ComplianceRiskDrawer
      v-if="drawerRisk" :key="drawerRisk.risk_id" :task-id="task.id" :risk="drawerRisk"
      :is-admin="isAdmin" :current-user-id="currentUserId" :current-username="currentUsername"
      @close="drawerRisk = null" @changed="onDrawerChanged"
    />
  </div>
</template>
