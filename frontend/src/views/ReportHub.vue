<template>
  <section class="hub">
    <header class="hero">
      <div class="hero-copy">
        <span class="hero-icon"><AppIcon :name="page.icon" /></span>
        <div><h1>{{ page.title }}</h1><p>{{ page.description }}</p></div>
      </div>
      <RouterLink class="button primary" :to="{ name: 'Workbench', query: section === 'product' ? undefined : { section } }"><AppIcon name="plus" /> {{ page.action }}</RouterLink>
    </header>

    <template v-if="section === 'product'">
      <dl class="product-metrics" aria-label="近期报告数据">
        <div v-for="metric in metrics" :key="metric.label" class="panel">
          <span class="metric-emblem"><AppIcon :name="metric.icon" /></span>
          <div><dt>{{ metric.label }}</dt><dd>{{ taskData ? metric.value : '—' }}</dd></div>
        </div>
      </dl>
      <div class="insight-grid">
        <section class="panel" aria-labelledby="product-trends">
          <h2 id="product-trends"><AppIcon name="bars" /> 近 7 天报告创建趋势</h2>
          <p v-if="!tasks.length" class="empty">{{ tasksLoading ? '正在读取报告…' : tasksError ? '暂时无法读取报告。' : '生成报告后即可查看创建趋势。' }}</p>
          <template v-else>
            <p>按最近 {{ tasks.length }} 份报告中的创建日期统计。</p>
            <ol class="week-bars">
              <li v-for="day in reportWeek" :key="day.date">
                <span class="bar-track"><span :style="{ height: day.height + '%' }"></span><strong>{{ day.count }}</strong></span>
                <time :datetime="day.date">{{ day.label }}</time>
              </li>
            </ol>
          </template>
        </section>
        <section class="panel product-status" aria-labelledby="product-status-title">
          <h2 id="product-status-title"><AppIcon name="report" /> 报告完成情况</h2>
          <div v-if="tasks.length" class="completion" :style="{ '--completion': completion + '%' }">
            <span><strong>{{ completion }}%</strong><small>已完成</small></span>
          </div>
          <p>{{ tasks.length ? `${completed} / ${tasks.length} 份近期报告已完成` : '暂无可统计的报告。' }}</p>
        </section>
      </div>
    </template>

    <div v-if="section === 'insight'" class="insight-grid">
      <section class="panel" aria-labelledby="hub-trends">
        <header class="panel-head">
          <h2 id="hub-trends"><AppIcon name="bars" /> 市场趋势</h2>
          <div class="filters" role="group" aria-label="市场趋势时间范围">
            <button v-for="days in ranges" :key="days" type="button" :aria-pressed="period === days" @click="period = days">近{{ days }}天</button>
          </div>
        </header>
        <p v-if="overview?.demo" class="tag">示例数据</p>
        <TrendChart v-if="overview?.trend?.points?.length" v-bind="overview.trend" />
        <p v-else class="empty" role="status">{{ trendLoading ? '正在读取市场趋势…' : trendError ? '暂时无法读取市场趋势。' : '该时段暂无趋势数据。' }}</p>
        <button v-if="trendError" class="button" type="button" @click="loadOverview">重试趋势</button>
      </section>
      <section class="panel categories" aria-labelledby="hub-categories">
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
      <section class="panel task-panel" aria-labelledby="hub-reports">
        <header class="panel-head">
          <h2 id="hub-reports"><AppIcon :name="page.icon" /> {{ page.list }}</h2>
          <div v-if="section === 'compliance'" class="filters" role="group" aria-label="按报告状态筛选">
            <button v-for="item in statusFilters" :key="item.value" type="button" :aria-pressed="filter === item.value" @click="filter = item.value">{{ item.label }}</button>
          </div>
        </header>
        <p v-if="tasksLoading" role="status">正在读取报告…</p>
        <div v-else-if="tasksError" class="empty-state" role="status">
          <p>暂时无法读取报告。</p><button class="button" type="button" @click="loadTasks">重试</button>
        </div>
        <div v-else-if="!visibleTasks.length" class="empty-state">
          <p>{{ tasks.length ? '这个筛选条件下暂无报告。' : '生成一份出海报告，即可在这里查看。' }}</p>
        </div>
        <ul v-else class="task-list">
          <li v-for="item in visibleTasks" :key="item.id">
            <RouterLink v-if="section === 'insight' || section === 'product'" class="task-row" :to="reportTarget(item.id)">
              <span class="task-title"><strong>{{ item.info.product || '未命名报告' }}</strong><small>{{ taskMeta(item) }}</small></span>
              <span class="tag" :data-state="item.status">{{ statusLabel(item.status) }}</span><AppIcon name="chevron" />
            </RouterLink>
            <button v-else class="task-row" type="button" :aria-pressed="activeId === item.id" @click="selectedId = item.id">
              <span class="task-title"><strong>{{ item.info.product || '未命名报告' }}</strong><small>{{ taskMeta(item) }}</small></span>
              <span class="tag" :data-state="item.status">{{ statusLabel(item.status) }}</span><AppIcon name="chevron" />
            </button>
          </li>
        </ul>
      </section>

      <section v-if="section === 'listing'" class="panel listing-preview" aria-labelledby="hub-preview">
        <header class="panel-head"><h2 id="hub-preview"><AppIcon name="edit" /> 上架文案预览</h2><span v-if="detail?.demo" class="tag">演示报告</span></header>
        <p v-if="detailLoading" role="status">正在读取文案…</p>
        <p v-else-if="detailError" role="status">暂时无法预览。可打开报告重试。</p>
        <div v-else-if="detail?.sections.listing?.trim()" class="copy-content"><MarkdownView :content="detail.sections.listing" /></div>
        <p v-else class="empty">{{ activeTask ? '这份报告尚无可预览的上架文案。' : '选择一份报告预览上架文案。' }}</p>
      </section>

      <aside v-if="section === 'listing' || section === 'compliance'" class="panel hub-aside" :aria-label="section === 'listing' ? '文案状态' : '合规概况'">
        <div class="status-icon"><AppIcon :name="section === 'listing' ? 'report' : 'shield'" /></div>
        <h2>{{ section === 'listing' ? '文案状态' : '合规概况' }}</h2>
        <p v-if="activeTask" class="selected-product">{{ activeTask.info.product || '未命名报告' }}</p>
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
          <RouterLink to="/settings/compliance-rules">合规规则库</RouterLink>
          <RouterLink to="/certificates">证书核验</RouterLink>
        </div>
      </aside>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getOverview, type TrendDays } from '@/api/endpoints/dashboard'
import { getTask, listTasks, type TaskLite } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import TrendChart from '@/components/dashboard/TrendChart.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { displayTime } from '@/data/dashboard'

const props = defineProps<{ section: 'product' | 'insight' | 'listing' | 'compliance' }>()
const pages = {
  product: { title: '产品分析', description: '追踪产品报告进度，或从新产品资料开始分析。', action: '新建产品分析', list: '近期产品报告', icon: 'box' },
  insight: { title: '市场洞察', description: '查看市场趋势与已分析的产品类目。', action: '新建市场分析', list: '近期市场报告', icon: 'insight' },
  listing: { title: 'Listing 优化', description: '查阅已有报告中的上架文案，继续改写与审阅。', action: '生成上架文案', list: '产品报告', icon: 'edit' },
  compliance: { title: '合规检测', description: '查看报告中的合规条目、生成进度和证书核验。', action: '新建合规检测', list: '检测报告', icon: 'shield' },
} as const
const page = computed(() => pages[props.section])
const ranges: TrendDays[] = [7, 30, 90]
const period = ref<TrendDays>(30)
const statusFilters = [{ value: 'all', label: '全部' }, { value: 'running', label: '进行中' }, { value: 'done', label: '已完成' }] as const
const filter = ref<(typeof statusFilters)[number]['value']>('all')
const selectedId = ref('')
const { data: taskData, loading: tasksLoading, error: tasksError, load: loadTasks } = useDashboardResource(() => listTasks(12))
const { data: overview, loading: trendLoading, error: trendError, load: loadOverview } = useDashboardResource((signal) => getOverview(period.value, signal))
const { data: taskDetail, loading: detailLoading, error: detailError, load: loadDetail } = useDashboardResource((signal) => getTask(activeId.value, signal))

const tasks = computed(() => taskData.value?.tasks ?? [])
const visibleTasks = computed(() => {
  if (props.section !== 'compliance' || filter.value === 'all') return tasks.value
  return tasks.value.filter(({ status }) => filter.value === 'done' ? status === 'done' : status !== 'done' && status !== 'failed')
})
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
const dateKey = (date: Date) => date.toLocaleDateString('sv-SE')
const reportWeek = computed(() => {
  const totals = new Map<string, number>()
  for (const task of tasks.value) {
    const date = dateKey(taskDate(task))
    totals.set(date, (totals.get(date) ?? 0) + 1)
  }
  const points = Array.from({ length: 7 }, (_, index) => {
    const date = new Date()
    date.setDate(date.getDate() - 6 + index)
    const key = dateKey(date)
    return { date: key, label: (date.getMonth() + 1) + '/' + date.getDate(), count: totals.get(key) ?? 0 }
  })
  const max = Math.max(1, ...points.map(({ count }) => count))
  return points.map((point) => ({ ...point, height: point.count / max * 76 }))
})

onMounted(loadTasks)
watch([() => props.section, period], ([section]) => {
  if (section === 'insight') void loadOverview()
}, { immediate: true })
watch([() => props.section, activeId], ([section, id]) => {
  if ((section === 'listing' || section === 'compliance') && id) void loadDetail()
}, { immediate: true })

function reportTarget(id: string) {
  return props.section === 'product' ? { name: 'Report', params: { taskId: id } }
    : { name: 'ReportSection', params: { taskId: id, section: props.section } }
}

function statusLabel(status: string): string {
  if (status === 'done') return '已完成'
  return status === 'failed' ? '生成失败' : '进行中'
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
.hub { display: grid; max-width: 1260px; gap: var(--sp-4); min-width: 0; }
.hero, .hero-copy, .panel-head, .filters { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-3); }
.hero { justify-content: space-between; padding: clamp(16px, 2.4vw, 25px); border: 1px solid #f9fcff; border-radius: var(--r-card); background: linear-gradient(110deg, #fafcff, #dceeff); box-shadow: var(--shadow-card); }
.hero-icon, .status-icon { display: grid; place-items: center; flex: none; width: 51px; height: 51px; border-radius: 15px; background: linear-gradient(146deg, #e7f4ff, #bdddff); color: var(--c-primary); font-size: 24px; }
.panel-head { justify-content: space-between; }
h1, h2, p, ul, ol, dl, dd { margin: 0; overflow-wrap: anywhere; }
h1 { font-size: var(--fs-title); line-height: var(--lh-title); }
h2 { display: inline-flex; align-items: center; gap: var(--sp-2); font-size: var(--fs-section); line-height: var(--lh-section); }
h2 .app-icon, .task-row > .app-icon { color: var(--c-primary); }
p, small { color: var(--c-ink-2); }
.insight-grid, .records { display: grid; align-items: start; gap: var(--sp-4); min-width: 0; }
.insight-grid { grid-template-columns: minmax(0, 1.8fr) minmax(245px, 1fr); }
.records--listing { grid-template-columns: minmax(185px, .95fr) minmax(0, 1.7fr) minmax(165px, .86fr); }
.records--compliance { grid-template-columns: minmax(0, 2.35fr) minmax(220px, 1fr); }
.panel { display: grid; min-width: 0; gap: var(--sp-3); padding: var(--sp-4); border: 1px solid #fafdff; border-radius: var(--r-card); background: var(--surface-glass); box-shadow: var(--shadow-card); }
.product-metrics { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: var(--sp-3); }
.product-metrics .panel { display: flex; align-items: center; }
.product-metrics dt { color: var(--c-ink-2); }
.product-metrics dd { font-size: 25px; font-weight: 750; }
.metric-emblem { display: grid; flex: none; place-items: center; width: 37px; height: 37px; border-radius: 50%; background: linear-gradient(140deg,#e2f3ff,#c4dfff); color: var(--c-primary); }
.week-bars { display: grid; grid-template-columns: repeat(7, minmax(0,1fr)); gap: var(--sp-2); padding: var(--sp-3) 2px 0; list-style: none; }
.week-bars li { display: grid; justify-items: center; min-width: 0; gap: var(--sp-1); }
.week-bars time { color: var(--c-ink-2); font-size: 12px; white-space: nowrap; }
.bar-track { position: relative; display: flex; align-items: end; justify-content: center; width: min(100%,28px); height: 135px; border-bottom: 1px solid #c5ddf5; }
.bar-track span { position: absolute; inset-inline: 0; bottom: 0; border-radius: 5px 5px 0 0; background: linear-gradient(#408fee,#b4ddfc); }
.bar-track strong { z-index: 1; align-self: start; color: var(--c-primary); font-size: 12px; }
.product-status { justify-items: center; text-align: center; }
.completion { display: grid; place-items: center; width: min(136px,100%); aspect-ratio: 1; border-radius: 50%; background: conic-gradient(#4b92e8 0 var(--completion), #d8e9fb var(--completion) 100%); }
.completion > span { display: grid; align-content: center; width: 77%; aspect-ratio: 1; border-radius: 50%; background: var(--c-card); }
.completion strong { color: var(--c-primary); font-size: 28px; line-height: 1.15; }
.button, .filters button { display: inline-flex; align-items: center; justify-content: center; justify-self: start; gap: var(--sp-2); min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-line); border-radius: 999px; background: var(--c-card); color: var(--c-primary); font: inherit; font-weight: 650; text-decoration: none; cursor: pointer; }
.button:hover, .filters button:hover { background: var(--c-selected); }
.button.primary { border-color: transparent; background: var(--surface-action); color: #fff; }
.button.primary:hover { background: var(--c-primary-hover); }
.filters { gap: var(--sp-1); }
.filters button { min-height: 38px; padding-inline: var(--sp-2); border-color: transparent; background: transparent; }
.filters button[aria-pressed="true"] { background: #d5eaff; }
.empty { display: grid; place-content: center; min-height: 160px; padding: var(--sp-4); border-radius: var(--r-control); background: #eaf4ff; text-align: center; }
.empty-state { display: grid; justify-items: start; gap: var(--sp-2); padding: var(--sp-3); }
.categories ol, .task-list { display: grid; gap: var(--sp-2); padding: 0; list-style: none; }
.categories li { display: grid; grid-template-columns: minmax(72px, 1.12fr) minmax(40px, 1fr) auto; align-items: center; gap: var(--sp-2); min-height: 34px; }
.bar { display: block; overflow: hidden; min-height: 7px; border-radius: 999px; background: #dbeafb; }
.bar span { display: block; height: 7px; border-radius: 999px; background: linear-gradient(90deg,#387fd8,#76b7fa); }
.task-row { display: grid; width: 100%; grid-template-columns: minmax(0, 1fr) auto auto; align-items: center; gap: var(--sp-2); padding: var(--sp-3); border: 1px solid #dbebfb; border-radius: var(--r-control); background: #f5faff; color: var(--c-ink); font: inherit; text-align: start; text-decoration: none; cursor: pointer; }
.task-row:hover, .task-row[aria-pressed="true"] { border-color: #94bceb; background: #e5f1ff; }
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
.aside-links a { color: var(--c-primary); }
:is(button, a):focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 1130px) {
  .records--listing { grid-template-columns: minmax(200px, 1fr) minmax(0, 1.6fr); }
}
@media (max-width: 760px) {
  .insight-grid, .records { grid-template-columns: minmax(0, 1fr); }
  .product-metrics { grid-template-columns: repeat(2, minmax(0,1fr)); }
  .filters button { min-height: var(--h-control); }
}
</style>
