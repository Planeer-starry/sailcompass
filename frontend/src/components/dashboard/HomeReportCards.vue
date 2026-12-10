<template>
  <section class="report-card bento-card" aria-labelledby="home-reports-title" data-home-reveal="scroll">
    <header class="card-head">
      <h2 id="home-reports-title"><span class="section-emblem"><AppIcon name="report" /></span> 近期报告</h2>
      <RouterLink class="report-all" :to="{ name: 'ProductOverview' }">查看全部 <AppIcon name="arrow" /></RouterLink>
    </header>
    <template v-if="recentLoading">
      <span class="visually-hidden" role="status">正在读取报告…</span>
      <div class="report-list" aria-hidden="true">
        <div v-for="index in 2" :key="index" class="report-row bento-inset">
          <Skeleton width="18px" height="18px" rounded="6px" /><Skeleton width="72%" />
          <Skeleton width="40px" height="17px" rounded="999px" />
        </div>
      </div>
    </template>
    <ul v-else-if="recent.length" class="report-list" data-home-ready>
      <li v-for="item in recent" :key="item.key">
        <RouterLink class="report-row bento-inset action-card" :to="item.to"
          :data-route-report="item.reportId" :data-route-report-title="item.title">
          <AppIcon name="report" />
          <strong data-route-title-source>{{ item.title }}</strong>
          <small :data-status="item.status">{{ statusLabels[item.status] }}</small>
        </RouterLink>
      </li>
    </ul>
    <p v-else-if="checking" role="status">正在确认账号…</p>
    <p v-else-if="!reportsError">生成报告或保存草稿后会显示在这里。</p>
    <p v-if="reportsError" role="status">暂时无法读取报告。 <button type="button" class="action-button" @click="loadReports">重试</button></p>
  </section>

  <section class="report-card risk-card bento-card" aria-labelledby="home-risk-title" data-home-reveal="scroll">
    <h2 id="home-risk-title"><span class="section-emblem"><AppIcon name="shield" /></span> 合规风险分布</h2>
    <template v-if="reportsLoading || riskLoading">
      <span class="visually-hidden" role="status">正在读取合规结果…</span>
      <div class="risk-breakdown" aria-hidden="true">
        <Skeleton class="risk-skeleton-ring" width="84px" height="84px" rounded="50%" />
        <Skeleton class="risk-legend" width="80%" height="12px" :count="3" />
      </div>
    </template>
    <p v-else-if="checking" role="status">正在确认账号…</p>
    <p v-else-if="reportsError || riskError" role="status">暂时无法读取合规结果。
      <button v-if="riskError && !reportsError" type="button" class="action-button" @click="loadRisk">重试</button>
    </p>
    <p v-else-if="!report">生成报告后可查看风险分布。</p>
    <template v-else>
      <p>{{ report.demo ? '演示报告' : '最近完成' }} · {{ report.info.product || '未命名报告' }}</p>
      <div v-if="total" class="risk-breakdown" data-home-ready>
        <div class="risk-ring" :style="ringStyle" aria-hidden="true"><span>{{ total }}<small>合规项</small></span></div>
        <ul class="risk-legend" aria-label="合规行分级占比">
          <li v-for="item in distribution" :key="item.level" :data-level="item.level">
            <span class="legend-dot" aria-hidden="true"></span>
            <span>{{ item.level }} {{ item.count }} 项</span>
            <strong>{{ percent.format(item.count / total) }}</strong>
          </li>
        </ul>
      </div>
      <p v-else>这份报告暂无红、黄或绿级风险项。</p>
      <RouterLink v-if="pending" class="risk-pending bento-inset action-card"
        :to="{ name: 'ReportSection', params: { taskId: report.id, section: 'compliance' }, query: { pending: '1' } }">
        <span>待处理红黄风险 <strong>{{ pending }} 项</strong></span><AppIcon name="arrow" />
      </RouterLink>
      <p v-else-if="total">待处理红黄风险 0 项</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import { RouterLink, type RouteLocationRaw } from 'vue-router'
import { getTask, listTasks } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { useReportDraftScope } from '@/composables/useReportDraftScope'
import { isPendingComplianceRisk } from '@/data/complianceRisk'
import { listReportDrafts, type ReportDraft } from '@/data/reportDrafts'

type ReportStatus = 'done' | 'failed' | 'running' | 'draft'
interface RecentItem { key: string; title: string; status: ReportStatus; to: RouteLocationRaw; reportId?: string }

const statusLabels: Record<ReportStatus, string> = { done: '已完成', failed: '生成失败', running: '进行中', draft: '草稿' }
const { scope, checking } = useReportDraftScope()
const drafts = shallowRef<ReportDraft[]>([])
const { data: reports, loading: reportsLoading, error: reportsError, load: loadReports } = useDashboardResource(async (signal) => {
  const response = await listTasks(20, signal)
  if (!Array.isArray(response?.tasks)) throw new Error('Invalid task list')
  return response.tasks
})
const recent = computed<RecentItem[]>(() => {
  const entries = (reports.value ?? []).slice(0, drafts.value.length ? 1 : 2).map((task): RecentItem => ({
    key: `report:${task.id}`, reportId: task.id, title: task.info.product || '未命名报告',
    status: task.status === 'done' || task.status === 'failed' ? task.status : 'running',
    to: { name: 'Report', params: { taskId: task.id } },
  }))
  for (const draft of drafts.value.slice(0, 2 - entries.length)) entries.push({
    key: `draft:${draft.id}`, title: draft.info.product.trim() || '未命名草稿', status: 'draft',
    to: { name: 'Workbench', query: { draft: draft.id } },
  })
  return entries
})
const recentLoading = computed(() => reportsLoading.value && !recent.value.length)
const completedId = computed(() => reports.value?.find(({ status }) => status === 'done')?.id)
const { data: detail, loading: riskLoading, error: riskError, load: loadRisk } = useDashboardResource(async (signal) => {
  const id = completedId.value
  if (!id) return null
  const { task } = await getTask(id, signal)
  if (!Array.isArray(task?.compliance_rows)) throw new Error('Invalid compliance rows')
  return task
})
const report = computed(() => completedId.value === detail.value?.id ? detail.value : null)
const rows = computed(() => report.value?.compliance_rows ?? [])
const distribution = computed(() => ['红', '黄', '绿'].map(level => ({
  level, count: rows.value.filter(row => row.risk_level === level).length,
})))
const total = computed(() => distribution.value.reduce((sum, item) => sum + item.count, 0))
const pending = computed(() => rows.value.filter(isPendingComplianceRisk).length)
const percent = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 })
const ringStyle = computed(() => {
  const [red, yellow] = distribution.value
  return {
    '--risk-red-end': `${red.count / total.value * 100}%`,
    '--risk-yellow-end': `${(red.count + yellow.count) / total.value * 100}%`,
  }
})

watch(scope, (owner) => {
  if (!owner) return
  try { drafts.value = listReportDrafts(owner).slice(0, 2) } catch { drafts.value = [] }
  void loadReports()
}, { immediate: true })
watch(completedId, (id) => { if (id) void loadRisk() })
</script>

<style scoped>
.report-card { display: grid; align-content: start; gap: var(--sp-3); min-width: 0; padding: var(--bento-padding); --bento-surface: var(--surface-feature-card); }
.risk-card { --home-reveal-delay: 55ms; }
.card-head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-2); }
.report-all { display: inline-flex; align-items: center; gap: var(--sp-1); min-height: var(--h-control); color: var(--c-primary); text-decoration: none; font-weight: 650; }
.report-all:hover { text-decoration: underline; text-underline-offset: 4px; }
h2, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { display: flex; align-items: center; gap: var(--sp-2); font-size: var(--fs-section); line-height: var(--lh-section); }
h2 .app-icon, a .app-icon { color: var(--c-primary); }
p { color: var(--c-ink-2); }
.report-list, .risk-legend { display: grid; gap: var(--sp-1); padding: 0; list-style: none; }
.report-row, .risk-pending { display: grid; align-items: center; gap: var(--sp-2); min-height: var(--h-control); padding: var(--sp-2); color: var(--c-ink); text-decoration: none; --bento-surface: var(--bento-tint); }
.report-row { grid-template-columns: auto minmax(0,1fr) auto; }
a.report-row:hover, .risk-pending:hover { background: var(--c-selected); }
.report-row small { padding-inline: var(--sp-2); border-radius: 999px; background: var(--c-disabled); color: var(--c-ink-2); }
.report-row small[data-status="done"] { background: var(--c-green-bg); color: var(--c-green); }
.report-row small[data-status="failed"] { background: var(--c-red-bg); color: var(--c-red); }
.risk-breakdown { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-3); }
.risk-skeleton-ring { position: relative; flex: none; }
.risk-skeleton-ring::after { position: absolute; inset: 15%; border-radius: 50%; background: var(--c-card); content: ''; }
.risk-ring { display: grid; flex: none; place-items: center; width: 84px; aspect-ratio: 1; border-radius: 50%; background: conic-gradient(var(--c-red) 0 var(--risk-red-end), var(--c-yellow) var(--risk-red-end) var(--risk-yellow-end), var(--c-green) var(--risk-yellow-end) 100%); }
.risk-ring > span { display: grid; place-content: center; width: 70%; aspect-ratio: 1; border-radius: 50%; background: var(--c-card); font-size: 20px; font-weight: 750; line-height: 1.1; text-align: center; }
.risk-ring small { font-size: 11px; font-weight: 600; }
.risk-legend { flex: 1 1 96px; }
.risk-legend li { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: var(--sp-2); }
.legend-dot { width: 8px; aspect-ratio: 1; border-radius: 50%; background: var(--risk-tone); }
[data-level="红"] { --risk-tone: var(--c-red); }
[data-level="黄"] { --risk-tone: var(--c-yellow); }
[data-level="绿"] { --risk-tone: var(--c-green); }
.risk-pending { grid-template-columns: 1fr auto; --bento-surface: var(--c-yellow-bg); color: var(--c-yellow); }
.risk-pending:hover { background: var(--c-yellow-bg); border-color: var(--c-yellow); }
.risk-pending .app-icon { color: currentColor; }
:is(.report-all, .report-row, .risk-pending):focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
