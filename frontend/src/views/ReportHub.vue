<template>
  <section class="hub" :class="{ 'product-hub': section === 'product' }">
    <header class="workspace-header">
      <WorkspaceHeading :feature="page.feature" :title="page.title"><p>{{ page.description }}</p></WorkspaceHeading>
      <RouterLink class="button primary" :to="workbenchTarget"><AppIcon name="plus" /> {{ page.action }}</RouterLink>
    </header>

    <FileDrop :accept="intakeTypes" :prominent="section === 'product'"
      :title="section === 'product' ? '上传产品资料' : '拖入资料开始分析'"
      :hint="section === 'product' ? '拖放或选择表格、文档、JPG 或 PNG，单个文件最大 8 MB。' : '支持表格、文档和 JPG / PNG 商品资料图。'"
      :button-label="section === 'product' ? '上传文件' : undefined" :read="importReportFile" />

    <section v-if="showRating" class="panel bento-card" aria-labelledby="hub-rating">
      <h2 id="hub-rating"><AppIcon name="star" /> 平均机会评分</h2>
      <p v-if="trendLoading">正在读取评分…</p>
      <p v-else-if="trendError">暂时无法读取评分。</p>
      <template v-else-if="overview?.metrics.rating?.value != null">
        <strong class="result-number">{{ overview.metrics.rating.value.toFixed(1) }} / 5</strong>
        <span v-if="overview.demo" class="tag">示例数据</span>
      </template>
      <p v-else>暂无评分数据。</p>
    </section>

    <template v-if="section === 'product'">
      <ul class="product-metrics" aria-label="近期报告数据">
        <li v-for="metric in metrics" :key="metric.label" class="panel bento-card">
          <span class="metric-emblem"><AppIcon :name="metric.icon" /></span>
          <dl><dt>{{ metric.label }}</dt><dd><Skeleton v-if="tasksLoading" width="52px" height="25px" />{{ tasksLoading ? '' : taskData ? metric.value : '—' }}</dd></dl>
        </li>
      </ul>
      <div class="insight-grid product-insights">
        <ReportCreationTrend :reports="allTasks" :loading="tasksLoading" :error="tasksError" :retry="loadTasks" />
        <section class="panel product-status bento-card" aria-labelledby="product-status-title">
          <h2 id="product-status-title">报告完成情况</h2>
          <Skeleton v-if="tasksLoading" class="completion-placeholder" width="136px" height="136px" rounded="50%" />
          <div v-else class="completion" :style="{ '--completion': completion + '%' }">
            <span><strong>{{ tasks.length ? completion + '%' : '—' }}</strong><small>完成率</small></span>
          </div>
          <dl v-if="taskData" class="completion-counts"><div><dt>已完成</dt><dd>{{ completed }}</dd></div><div><dt>近期报告</dt><dd>{{ tasks.length }}</dd></div></dl>
          <p v-else-if="tasksError" role="status">暂时无法读取报告。</p>
        </section>
      </div>
    </template>

    <div v-if="section === 'insight'" class="insight-grid">
      <section class="panel bento-card" aria-labelledby="hub-trends">
        <header class="panel-head">
          <h2 id="hub-trends"><AppIcon name="bars" /> 市场机会指数</h2>
          <div class="filters" role="group" aria-label="市场趋势时间范围">
            <button v-for="days in ranges" :key="days" class="nav-underlined trend-period" type="button"
              :aria-pressed="period === days" @click="selectPeriod(days)">
              <span class="nav-underline">近{{ days }}天</span>
            </button>
          </div>
        </header>
        <p v-if="overview?.demo" class="tag">示例数据</p>
        <TrendChart v-bind="overview?.trend" :status="trendStatus"
          :empty-message="trendLoading ? '正在读取市场趋势…' : trendError ? '暂时无法读取市场趋势。再次选择周期可重试。' : '该时段暂无趋势数据。'">
          <template v-if="overview && !overview.demo && !trendLoading && !trendError" #empty>
            <GenerationPrompt message="市场机会指数来自已完成并评分的报告。" action="去分析市场" :to="workbenchTarget" />
          </template>
        </TrendChart>
      </section>
      <section class="panel categories bento-card" aria-labelledby="hub-categories">
        <h2 id="hub-categories"><AppIcon name="box" /> 最近分析的类目</h2>
        <p>按当前账号最近报告中的类目统计。</p>
        <ol v-if="categories.length">
          <li v-for="item in categories" :key="item.name">
            <span>{{ item.name }}</span>
            <span class="bar" aria-hidden="true"><span :style="{ width: item.width + '%' }"></span></span>
            <strong>{{ item.count }}</strong>
          </li>
        </ol>
        <p v-else>{{ tasksLoading ? '正在读取类目…' : tasksError ? '暂时无法读取类目。' : '生成报告后可查看类目分布。' }}</p>
      </section>
    </div>

    <div class="records" :class="'records--' + section">
      <section class="panel task-panel bento-card" aria-labelledby="hub-reports">
        <header class="panel-head">
          <h2 id="hub-reports"><AppIcon :name="workspaceIcons[page.feature]" /> {{ page.list }}</h2>
          <div v-if="section === 'compliance' || section === 'product'" class="filters" role="group" aria-label="按报告状态筛选">
            <button v-for="item in availableFilters" :key="item.value" type="button" :aria-pressed="filter === item.value" @click="filter = item.value">{{ item.label }}</button>
          </div>
        </header>
        <template v-if="tasksLoading">
          <div class="task-skeleton" role="status" aria-label="正在读取报告">
            <Skeleton v-for="index in 4" :key="index" width="100%" height="52px" rounded="11px" />
          </div>
        </template>
        <ErrorBanner v-else-if="tasksError" message="暂时无法读取报告。" :retry="loadTasks" />
        <GenerationPrompt v-else-if="taskData && !tasks.length" message="还没有报告，生成后可在这里查看。"
          :action="page.action" :to="workbenchTarget" />
        <div v-else-if="!visibleTasks.length" class="empty-state">
          <p>这个筛选条件下暂无报告。</p>
        </div>
        <ul v-else class="task-list">
          <li v-for="item in visibleTasks" :key="item.id" :class="{ 'task-with-preview': section === 'listing' }">
            <RouterLink class="task-row" :to="reportTarget(item.id)"
              :data-route-report="item.id" :data-route-report-title="item.info.product || '未命名报告'">
              <span v-if="section === 'product'" class="row-icon"><AppIcon name="box" /></span>
              <span class="task-title"><strong data-route-title-source>{{ item.info.product || '未命名报告' }}</strong><small>{{ taskMeta(item) }}</small></span>
              <span class="tag" :data-state="item.status">{{ statusLabel(item.status) }}</span>
              <span class="row-open"><span v-if="section === 'product'">查看报告</span><AppIcon name="chevron" /></span>
            </RouterLink>
            <button v-if="section === 'listing'" class="task-preview" type="button"
              :aria-label="`预览${item.info.product || '未命名报告'}的上架文案`"
              :aria-pressed="activeId === item.id" @click="selectedId = item.id">
              预览
            </button>
          </li>
        </ul>
        <button v-if="section === 'product' && matchingTasks.length > listPageSize" type="button" class="button list-toggle"
          :aria-expanded="showAll" @click="showAll = !showAll">{{ showAll ? '收起列表' : '查看全部（' + matchingTasks.length + '）' }}</button>
      </section>

      <section v-if="section === 'listing'" class="panel listing-preview bento-card" aria-labelledby="hub-preview">
        <header class="panel-head"><h2 id="hub-preview"><AppIcon name="edit" /> 上架文案预览</h2><span v-if="detail?.demo" class="tag">演示报告</span></header>
        <template v-if="detailLoading">
          <div class="preview-skeleton" role="status" aria-label="正在读取文案">
            <Skeleton width="38%" height="17px" />
            <Skeleton :count="3" width="100%" height="14px" />
            <Skeleton width="70%" height="14px" />
          </div>
        </template>
        <ErrorBanner v-else-if="detailError" message="暂时无法预览文案，可打开报告重试。" />
        <div v-else-if="detail?.sections.listing?.trim()" class="copy-content"><MarkdownView :content="detail.sections.listing" /></div>
        <p v-else class="empty bento-inset">{{ activeTask ? '这份报告尚无可预览的上架文案。' : '选择一份报告预览上架文案。' }}</p>
      </section>

      <aside v-if="section === 'listing' || section === 'compliance'" class="panel hub-aside bento-card" :aria-label="section === 'listing' ? '文案状态' : '合规概况'">
        <div class="status-icon"><AppIcon :name="section === 'listing' ? 'report' : 'shield'" /></div>
        <h2>{{ section === 'listing' ? '文案状态' : '合规概况' }}</h2>
        <p v-if="activeTask" class="selected-product">{{ section === 'compliance' ? '列表首份 · ' : '' }}{{ activeTask.info.product || '未命名报告' }}</p>
        <template v-if="section === 'compliance' && activeTask">
          <template v-if="activeTask.status !== 'done' && activeTask.status !== 'failed'">
            <progress :value="progress" max="100" aria-label="报告生成进度"></progress>
            <p>报告生成进度 {{ progress }}%</p>
          </template>
          <template v-else-if="detail?.compliance_rows?.length">
            <strong class="result-number">{{ detail.compliance_rows.length }}</strong>
            <p>报告中的合规条目</p>
          </template>
          <p v-else>{{ detailLoading ? '正在读取合规报告…' : detailError ? '暂时无法读取合规条目。' : '打开报告查看合规检测内容。' }}</p>
        </template>
        <p v-else-if="section === 'listing' && activeTask">{{ detail?.sections.listing?.trim() ? '可在报告中改写和审阅文案。' : '打开报告查看生成状态。' }}</p>
        <p v-else>选择报告查看详情。</p>
        <RouterLink v-if="activeTask" class="button primary" :to="reportTarget(activeTask.id)">打开{{ section === 'listing' ? '上架文案' : '合规报告' }} <AppIcon name="arrow" /></RouterLink>
        <div v-if="section === 'compliance'" class="aside-links">
          <RouterLink class="action-button" to="/settings/compliance-rules"><AppIcon name="book" /> 合规规则库</RouterLink>
          <RouterLink class="action-button" to="/certificates"><AppIcon :name="workspaceIcons.certificates" /> 证书核验</RouterLink>
          <RouterLink class="action-button" :to="{ name: 'ComplianceWatch' }"><AppIcon name="refresh" /> 合规变化 Agent</RouterLink>
        </div>
      </aside>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import type { TrendDays } from '@/api/endpoints/dashboard'
import { getTask, listTasks, type TaskLite } from '@/api/endpoints/tasks'
import { documentFileTypes, imageFileTypes } from '@/api/endpoints/fileIntake'
import AppIcon from '@/components/common/AppIcon.vue'
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import { workspaceIcons } from '@/data/workspaceIcons'
import FileDrop from '@/components/common/FileDrop.vue'
import ErrorBanner from '@/components/common/ErrorBanner.vue'
import GenerationPrompt from '@/components/common/GenerationPrompt.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import TrendChart from '@/components/dashboard/TrendChart.vue'
import ReportCreationTrend from '@/components/dashboard/ReportCreationTrend.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { useMarketTrend } from '@/composables/useMarketTrend'
import { displayTime } from '@/data/dashboard'
import { readProductAttachment } from '@/data/productAttachment'
import { emptyReportInfo } from '@/data/reportDrafts'
import { usePrefillStore } from '@/stores/prefill'
import { useToast } from '@/composables/useToast'

const props = defineProps<{ section: 'product' | 'insight' | 'listing' | 'compliance' }>()
const route = useRoute()
const router = useRouter()
const prefill = usePrefillStore()
const toast = useToast()
const intakeTypes = documentFileTypes + ',' + imageFileTypes
const showRating = computed(() => props.section === 'insight' && route.query.metric === 'rating')
const pages = {
  product: { title: '产品分析', description: '追踪产品报告进度，发现产品机会。', action: '新建产品分析', list: '近期产品报告', feature: 'product' },
  insight: { title: '市场洞察', description: '查看市场趋势与已分析的产品类目。', action: '新建市场分析', list: '近期市场报告', feature: 'insights' },
  listing: { title: 'Listing 优化', description: '查阅已有报告中的上架文案，继续改写与审阅。', action: '生成上架文案', list: '产品报告', feature: 'listing' },
  compliance: { title: '合规检测', description: '生成报告后核验产品分析、市场洞察与 Listing 优化，并跟进风险项。', action: '新建报告并检测', list: '检测报告', feature: 'compliance' },
} as const
const page = computed(() => pages[props.section])
const workbenchTarget = computed(() => ({ name: 'Workbench', query: { section: props.section } }))

async function importReportFile(file: File, signal: AbortSignal) {
  const fields = await readProductAttachment(file, signal)
  if (signal.aborted) return
  if (!fields.product?.trim()) throw new Error('请在资料中注明商品名称。')
  prefill.set({ ...emptyReportInfo(), ...fields }, false)
  if (await router.push(workbenchTarget.value)) {
    prefill.clear()
    throw new Error('未能打开报告工作台，请重试。')
  }
  if (props.section === 'product') toast.success('产品资料已导入，可在工作台核对。')
}
const ranges: TrendDays[] = [7, 30, 90]
const period = ref<TrendDays>(30)
const statusFilters = [
  { value: 'all', label: '全部' }, { value: 'running', label: '进行中' }, { value: 'done', label: '已完成' },
  { value: 'failed', label: '生成失败' }, { value: 'pending', label: '待处理' },
] as const
const availableFilters = computed(() => props.section === 'product' ? statusFilters : statusFilters.slice(0, 3))
const filter = ref<(typeof statusFilters)[number]['value']>('all')
const showAll = ref(false)
const listPageSize = 6
const selectedId = ref('')
const { data: taskData, loading: tasksLoading, error: tasksError, load: loadTasks } = useDashboardResource(
  (signal) => listTasks(props.section === 'product' ? 100 : 12, signal),
)
const { overview, status: trendStatus, loading: trendLoading, error: trendError, load: loadOverview } = useMarketTrend(period)
const { data: taskDetail, loading: detailLoading, error: detailError, load: loadDetail } = useDashboardResource((signal) => getTask(activeId.value, signal))

const allTasks = computed(() => taskData.value?.tasks ?? [])
const tasks = computed(() => allTasks.value.slice(0, 12))
const matchingTasks = computed(() => {
  if (props.section === 'product') return allTasks.value.filter(({ status }) => filter.value === 'all' || reportState(status) === filter.value)
  if (props.section !== 'compliance' || filter.value === 'all') return tasks.value
  return tasks.value.filter(({ status }) => filter.value === 'done' ? status === 'done' : status !== 'done' && status !== 'failed')
})
const visibleTasks = computed(() => props.section === 'product' && !showAll.value ? matchingTasks.value.slice(0, listPageSize) : matchingTasks.value)
watch(filter, () => { showAll.value = false })
const activeTask = computed(() => visibleTasks.value.find(({ id }) => id === selectedId.value) ?? visibleTasks.value[0])
const activeId = computed(() => activeTask.value?.id ?? '')
const detail = computed(() => taskDetail.value?.task?.id === activeId.value ? taskDetail.value?.task : undefined)
const progress = computed(() => Math.round(Math.min(100, Math.max(0, detail.value?.progress ?? activeTask.value?.progress ?? 0))))
const categories = computed(() => {
  const counts = new Map<string, number>()
  for (const { info } of tasks.value) {
    const category = info.category?.trim()
    if (category) counts.set(category, (counts.get(category) ?? 0) + 1)
  }
  const ordered = [...counts].sort((left, right) => right[1] - left[1]).slice(0, 5)
  const max = ordered[0]?.[1] ?? 1
  return ordered.map(([name, count]) => ({ name, count, width: count / max * 100 }))
})
const completed = computed(() => tasks.value.filter(({ status }) => status === 'done').length)
const completion = computed(() => tasks.value.length ? Math.round(completed.value / tasks.value.length * 100) : 0)
const metrics = computed(() => [
  { label: '近期报告', value: tasks.value.length, icon: 'report' },
  { label: '已完成报告', value: completed.value, icon: 'check' },
  { label: '进行中', value: tasks.value.filter(({ status }) => status !== 'done' && status !== 'failed').length, icon: 'bars' },
  { label: '覆盖类目', value: new Set(tasks.value.map(({ info }) => info.category?.trim()).filter(Boolean)).size, icon: 'box' },
] as const)
onMounted(loadTasks)
watch(() => props.section, () => {
  filter.value = 'all'
  showAll.value = false
  void loadTasks()
})
watch([() => props.section, period], ([section]) => {
  if (section === 'insight') void loadOverview()
}, { immediate: true })
watch([() => props.section, activeId], ([section, id]) => {
  if ((section === 'listing' || section === 'compliance') && id) void loadDetail()
}, { immediate: true })

function reportTarget(id: string) {
  return { name: 'ReportSection', params: { taskId: id, section: props.section } }
}

function selectPeriod(days: TrendDays): void {
  if (period.value !== days) period.value = days
  else if (trendError.value && !trendLoading.value) void loadOverview()
}

function statusLabel(status: string): string {
  if (props.section !== 'product' && reportState(status) === 'pending') return '进行中'
  return statusFilters.find(item => item.value === reportState(status))?.label ?? status
}

function reportState(status: string): 'done' | 'failed' | 'pending' | 'running' {
  if (status === 'done' || status === 'failed') return status
  return ['queued', 'pending', 'created'].includes(status) ? 'pending' : 'running'
}

function taskMeta(task: TaskLite): string {
  const date = taskDate(task)
  const time = Number.isFinite(date.getTime()) ? displayTime(date.toISOString()) : ''
  return [task.info.market, task.info.platform, time, task.demo ? '演示' : ''].filter(Boolean).join(' · ')
}

function taskDate(task: TaskLite): Date {
  return new Date(task.created < 1e12 ? task.created * 1000 : task.created)
}
</script>

<style scoped>
.panel-head, .filters { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-3); }
.status-icon { display: grid; place-items: center; flex: none; width: 51px; height: 51px; border-radius: 15px; background: linear-gradient(146deg, #e7f4ff, #bdddff); color: var(--c-primary); font-size: 24px; }
.panel-head { justify-content: space-between; }
h1, h2, p, ul, ol, dl, dd { margin: 0; overflow-wrap: anywhere; }
h2 { display: inline-flex; align-items: center; gap: var(--sp-2); font-size: var(--fs-section); line-height: var(--lh-section); }
h2 .app-icon, .task-row > .app-icon { color: var(--c-primary); }
p, small { color: var(--c-ink-2); }
.insight-grid, .records { display: grid; align-items: start; gap: var(--bento-gap); min-width: 0; }
.insight-grid { grid-template-columns: minmax(0, 1.8fr) minmax(245px, 1fr); }
.records--listing { grid-template-columns: minmax(185px, .95fr) minmax(0, 1.7fr) minmax(165px, .86fr); }
.records--compliance { grid-template-columns: minmax(0, 2.35fr) minmax(220px, 1fr); }
.panel { display: grid; min-width: 0; gap: var(--sp-3); padding: var(--sp-4); --bento-surface: var(--surface-glass); }
.product-metrics { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: var(--bento-gap); padding: 0; list-style: none; }
.product-metrics .panel { display: flex; align-items: center; }
.product-metrics dt { color: var(--c-ink-2); }
.product-metrics dd { font-size: 25px; font-weight: 750; }
.metric-emblem { display: grid; flex: none; place-items: center; width: 37px; height: 37px; border-radius: 50%; background: linear-gradient(140deg,#e2f3ff,#c4dfff); color: var(--c-primary); }
.product-hub > .workspace-header { border: 0; padding: 1px 0 4px; background: transparent; box-shadow: none; }
.product-hub > .workspace-header :deep(.workspace-emblem) { display: none; }
.product-hub > .workspace-header :deep(h1) { font-size: clamp(27px, 2.5vw, 36px); line-height: 1.15; }
.product-hub > .workspace-header .button { border-radius: 9px; }
.product-hub :deep(.file-intake--prominent) { border-color: #9bc2d2; background: var(--glacier-card); }
.product-hub :deep(.file-intake--active) { background: var(--glacier-wash); border-color: var(--glacier-deep); }
.product-hub :deep(.file-intake--prominent .file-intake-row > .app-icon) { border: 0; background: var(--glacier-wash); }
.product-hub :deep(.file-intake--prominent .action-button) { border-radius: 9px; }
.product-hub .product-metrics .panel { min-height: 90px; padding: var(--bento-padding); }
.product-metrics dd { min-height: 36px; font-size: 30px; line-height: 1.2; font-variant-numeric: tabular-nums; }
.product-metrics dd :deep(.skeleton) { padding-top: 5px; }
.metric-emblem, .row-icon { border-radius: 10px; background: var(--glacier-wash); }
.product-insights { grid-template-columns: minmax(0, 2.4fr) minmax(220px, 1fr); align-items: stretch; }
.product-status { justify-items: center; align-content: space-between; text-align: center; padding: var(--bento-padding); }
.product-status h2 { justify-self: start; font-size: 17px; }
.completion { display: grid; place-items: center; width: min(144px,100%); aspect-ratio: 1; border-radius: 50%; background: conic-gradient(var(--glacier-deep) 0 var(--completion), var(--glacier-wash) var(--completion) 100%); }
.completion > span { display: grid; align-content: center; width: 85%; aspect-ratio: 1; border-radius: 50%; background: var(--glacier-card); }
.completion strong { color: var(--glacier-ink); font-size: 32px; line-height: 1.15; font-variant-numeric: tabular-nums; }
.completion-counts { display: grid; grid-template-columns: 1fr 1fr; width: 100%; padding-top: 12px; border-top: 1px solid var(--glacier-line); }
.completion-counts div + div { border-inline-start: 1px solid var(--glacier-line); }
.completion-counts dt { color: var(--c-ink-2); font-size: 12px; }
.completion-counts dd { font-size: 19px; font-weight: 750; }
.row-icon { display: grid; width: 36px; height: 36px; place-items: center; color: var(--c-primary); }
.row-open { display: inline-flex; align-items: center; gap: 4px; color: var(--c-primary); font-size: 12px; }
.records--product .task-list { gap: 0; }
.records--product .task-list > li + li { border-top: 1px solid var(--glacier-line); }
.records--product .task-row { grid-template-columns: auto minmax(0, 1fr) auto auto; border: 0; padding: 10px 6px; background: var(--glacier-card); }
.records--product .task-row:hover { background: var(--glacier-page); }
.records--product .list-toggle { min-height: 38px; border-radius: 9px; }
.button, .filters button { display: inline-flex; align-items: center; justify-content: center; justify-self: start; gap: var(--sp-2); min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-line); border-radius: 999px; background: var(--c-card); color: var(--c-primary); font: inherit; font-weight: 650; text-decoration: none; cursor: pointer; }
.button:hover, .filters button:hover { background: var(--c-selected); }
.button.primary { border-color: transparent; background: var(--surface-action); color: var(--c-on-action); }
.button.primary:hover { background: var(--c-action-hover); }
.filters { gap: var(--sp-1); }
.filters button { min-height: 38px; padding-inline: var(--sp-2); border-color: transparent; background: transparent; }
.filters button[aria-pressed="true"] { background: #d5eaff; }
.empty { display: grid; place-content: center; min-height: 160px; padding: var(--sp-4); --bento-surface: var(--bento-tint); text-align: center; }
.empty-state { display: grid; justify-items: start; gap: var(--sp-2); padding: var(--sp-3); }
.categories ol, .task-list { display: grid; gap: var(--sp-2); padding: 0; list-style: none; }
.categories li { display: grid; grid-template-columns: minmax(72px, 1.12fr) minmax(40px, 1fr) auto; align-items: center; gap: var(--sp-2); min-height: 34px; }
.bar { display: block; overflow: hidden; min-height: 7px; border-radius: 999px; background: #dbeafb; }
.bar span { display: block; height: 7px; border-radius: 999px; background: linear-gradient(90deg,#387fd8,#76b7fa); }
.task-row { display: grid; width: 100%; grid-template-columns: minmax(0, 1fr) auto auto; align-items: center; gap: var(--sp-2); padding: var(--sp-3); border: 1px solid #dbebfb; border-radius: var(--r-control); background: #f5faff; color: var(--c-ink); font: inherit; text-align: start; text-decoration: none; cursor: pointer; }
.task-row:hover { border-color: #94bceb; background: #e5f1ff; }
.task-with-preview { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: var(--sp-2); }
.task-preview { min-height: var(--h-control); padding: 0 var(--sp-2); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); cursor: pointer; }
.task-preview:hover, .task-preview[aria-pressed="true"] { background: var(--c-selected); }
.task-title { display: grid; min-width: 0; gap: 2px; overflow-wrap: anywhere; }
.tag { justify-self: start; padding: 1px var(--sp-2); border-radius: 999px; background: var(--c-selected); color: var(--c-primary); font-size: 12px; font-weight: 700; white-space: nowrap; }
.tag[data-state="done"] { background: var(--c-green-bg); color: var(--c-green); }
.tag[data-state="failed"] { background: var(--c-red-bg); color: var(--c-red); }
.copy-content { min-width: 0; max-height: 380px; overflow: auto; border-radius: var(--r-control); }
.hub-aside { justify-items: center; padding-block: var(--sp-6); background: linear-gradient(145deg,#e9f3ff,#e5eaff 85%); text-align: center; }
.status-icon { width: 64px; height: 64px; border-radius: 22px; font-size: 32px; }
.hub-aside .button { justify-self: center; }
.hub-aside progress { width: min(174px, 100%); accent-color: var(--c-primary); }
.selected-product { color: var(--c-ink); font-weight: 650; }
.result-number { color: var(--c-primary); font-size: 33px; font-variant-numeric: tabular-nums; }
.aside-links { display: flex; flex-wrap: wrap; justify-content: center; gap: var(--sp-3); }
:is(button, a):focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 1130px) {
  .records--listing { grid-template-columns: minmax(200px, 1fr) minmax(0, 1.6fr); }
}
@media (max-width: 767px) {
  .insight-grid, .records { grid-template-columns: minmax(0, 1fr); }
  .product-metrics { grid-template-columns: repeat(2, minmax(0,1fr)); }
  .filters button { min-height: var(--h-control); }
  .product-status { gap: 18px; }
}
@media (max-width: 450px) {
  .product-hub .product-metrics .panel { padding: 12px; gap: 8px; }
  .metric-emblem, .row-icon { width: 29px; height: 29px; }
  .records--product .row-open > span { display: none; }
  .records--product .filters button { min-height: 36px; }
}
@media (min-width: 768px) {
  .product-hub :deep(.file-intake--prominent) { min-height: 104px; }
  .product-hub :deep(.file-intake--prominent .file-intake-row) {
    grid-template-columns: auto minmax(0, 1fr) auto;
    justify-items: start;
    gap: 16px;
    text-align: start;
  }
}
@media (prefers-reduced-motion: no-preference) {
  .product-hub :is(.button, .task-row, .product-metrics .bento-card) {
    transition: background-color var(--glacier-interaction), border-color var(--glacier-interaction), box-shadow var(--glacier-interaction);
  }
  .product-metrics .bento-card:hover { border-color: #afcfdd; box-shadow: 0 5px 15px rgb(23 54 74 / 7%); }
}
</style>
