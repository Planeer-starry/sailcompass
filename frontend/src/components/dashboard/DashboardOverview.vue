<template>
  <section class="overview" aria-label="运营概览">
    <header class="overview-heading">
      <h2>运营概览</h2>
      <span v-if="view?.demo" class="tag">示例数据</span>
      <button v-if="!loading && !data && !example" class="quiet" type="button" @click="example = true">查看示例</button>
      <button v-if="example || error" class="quiet" type="button" @click="refresh">刷新实际数据</button>
    </header>
    <ul class="metrics">
      <li v-for="item in cards" :key="item.key">
        <AppIcon class="metric-icon" :name="item.icon" />
        <div><span>{{ item.label }}</span><strong>{{ metricLabel(view?.metrics?.[item.key]?.value, item.key) }}</strong>
          <small v-if="view?.metrics?.[item.key]?.change != null">{{ metricChange(view.metrics[item.key].change!, item.key) }}</small>
        </div>
      </li>
    </ul>
    <div class="overview-grid">
      <section class="panel" aria-labelledby="trend-title">
        <header class="panel-head">
          <h2 id="trend-title"><AppIcon name="cost" /> 市场趋势概览</h2>
          <div class="periods" role="group" aria-label="趋势时间范围">
            <button v-for="range in ranges" :key="range" type="button" :aria-pressed="days === range" @click="days = range">
              近{{ range }}天
            </button>
          </div>
        </header>
        <TrendChart v-if="view?.trend?.points?.length" v-bind="view.trend" />
        <p v-if="view?.trend?.points?.length" class="muted">{{ view.trend.label }}{{ view.trend.unit ? ' · ' + view.trend.unit : '' }}</p>
        <p v-else class="empty" role="status">{{ loading ? '正在读取趋势…' : error ? '暂时无法读取市场趋势。' : '该时段暂无趋势数据。' }}</p>
      </section>
      <section class="panel ask-panel" aria-labelledby="overview-ask-title">
        <header class="panel-head"><h2 id="overview-ask-title"><AppIcon name="spark" /> 小罗盘追问</h2><RouterLink to="/ask">打开问答</RouterLink></header>
        <RouterLink v-for="question in questions" :key="question" class="question"
          :to="{ name: 'Ask', query: { q: question } }">
          <AppIcon name="chat" /> <span>{{ question }}</span> <AppIcon name="arrow" />
        </RouterLink>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getOverview, type DashboardOverview, type MetricKey, type TrendDays } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import TrendChart from './TrendChart.vue'

const ranges: TrendDays[] = [7, 30, 90]
const days = ref<TrendDays>(7)
const example = ref(false)
const cards = [
  { label: '今日分析产品', key: 'products', icon: 'report' },
  { label: '市场机会', key: 'opportunities', icon: 'insight' },
  { label: '合规风险', key: 'risks', icon: 'shield' },
  { label: '平均评分', key: 'rating', icon: 'quality' },
] as const
const questions = [
  '初次出海，怎么评估一个产品的市场机会？',
  '如何判断目标类目的竞争情况？',
  '怎样筛选更有潜力的商品关键词？',
]
const { data, loading, error, load } = useDashboardResource((signal) => getOverview(days.value, signal))
watch(days, () => { if (!example.value) void load() }, { immediate: true })
const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 1 })
const view = computed<DashboardOverview | null>(() => {
  if (!example.value) return data.value
  const now = Date.now()
  return {
    demo: true,
    metrics: {
      products: { value: 27, change: 0.125 }, opportunities: { value: 12, change: .08 },
      risks: { value: 3, change: -.25 }, rating: { value: 4.6, change: .1 },
    },
    trend: { label: '市场机会指数示意', unit: '点', points: Array.from({ length: days.value }, (_, index) => ({
      date: new Date(now - (days.value - index - 1) * 86_400_000).toISOString().slice(0, 10),
      value: Math.round(57 + index / Math.max(1, days.value - 1) * 24 + Math.sin(index * .83) * 7 + Math.cos(index * 1.4) * 4),
    })) },
  }
})

function metricLabel(value: number | null | undefined, key: MetricKey): string {
  return value == null ? '—' : key === 'rating' ? value.toFixed(1) : number.format(value)
}

function metricChange(value: number, key: MetricKey): string {
  const amount = key === 'rating' ? `${number.format(Math.abs(value))} 分` : `${number.format(Math.abs(value * 100))}%`
  return `${value > 0 ? '↑ ' : value < 0 ? '↓ ' : ''}${amount}`
}

function refresh(): void {
  example.value = false
  void load()
}
</script>

<style scoped>
.overview { display: grid; gap: var(--sp-3); min-width: 0; }
.overview-heading, .panel-head, .periods { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.panel-head { justify-content: space-between; }
h2, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { display: flex; align-items: center; gap: var(--sp-2); font-size: var(--fs-section); line-height: var(--lh-section); }
:is(h2, .question) .app-icon { color: var(--c-primary); }
.metrics { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: var(--sp-3); padding: 0; list-style: none; }
.metrics li { display: flex; gap: var(--sp-3); align-items: center; min-width: 0; padding: var(--sp-4); border: 1px solid var(--c-line); border-radius: var(--r-card); background: var(--c-card); }
.metrics li div { display: grid; min-width: 0; }
.metrics span, .metrics small, .muted { color: var(--c-ink-2); }
.metrics strong { font-size: clamp(21px, 3vw, 33px); line-height: 1.2; overflow-wrap: anywhere; }
.metric-icon { box-sizing: content-box; padding: var(--sp-2); border-radius: 50%; background: var(--c-selected); color: var(--c-primary); }
.overview-grid { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr); align-items: start; gap: var(--sp-3); }
.panel { display: grid; min-width: 0; gap: var(--sp-3); padding: var(--sp-4); border: 1px solid var(--c-line); border-radius: var(--r-card); background: var(--c-card); }
.periods button, .quiet { min-height: var(--h-control); padding: 0 var(--sp-2); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); font: inherit; cursor: pointer; }
.periods button[aria-pressed="true"] { background: var(--c-selected); border-color: var(--c-primary); font-weight: 650; }
.tag { padding: 0 var(--sp-2); border-radius: var(--r-control); background: var(--c-yellow-bg); color: var(--c-yellow); }
a { color: var(--c-primary); }
.question { display: grid; grid-template-columns: auto minmax(0,1fr) auto; gap: var(--sp-2); align-items: center; min-height: var(--h-control); padding: var(--sp-2) var(--sp-3); border-radius: var(--r-control); background: var(--c-bg); color: var(--c-ink); text-decoration: none; }
.question:hover { background: var(--c-selected); }
.empty { display: grid; place-content: center; min-height: 198px; padding: var(--sp-4); border-radius: var(--r-control); background: var(--c-bg); color: var(--c-ink-2); }
button:focus-visible, a:focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 770px) {
  .metrics { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .metrics li { gap: var(--sp-2); padding: var(--sp-3); }
  .overview-grid { grid-template-columns: minmax(0,1fr); }
}
</style>
