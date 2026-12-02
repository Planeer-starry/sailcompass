<template>
  <section class="overview" aria-label="运营概览">
    <header v-if="view?.demo || error || (!loading && !data)" class="overview-heading">
      <span v-if="view?.demo" class="tag">示例数据</span>
      <button v-if="!loading && !data && !example" class="quiet" type="button" @click="example = true">查看示例</button>
      <button v-if="example || error" class="quiet" type="button" @click="refresh">刷新实际数据</button>
    </header>
    <ul class="metrics">
      <li v-for="item in cards" :key="item.key" :data-metric="item.key">
        <span class="metric-icon"><AppIcon :name="item.icon" /></span>
        <div><span>{{ item.label }}</span><strong>{{ metricLabel(view?.metrics?.[item.key]?.value, item.key) }}</strong>
          <small v-if="view?.metrics?.[item.key]?.change != null" :data-tone="changeTone(view.metrics[item.key].change!, item.key)">{{ metricChange(view.metrics[item.key].change!, item.key) }}</small>
        </div>
      </li>
    </ul>
    <div class="overview-grid">
      <section class="panel trend-panel" aria-labelledby="trend-title">
        <header class="panel-head">
          <h2 id="trend-title"><AppIcon name="bars" /> 市场趋势概览</h2>
          <div class="periods" role="group" aria-label="趋势时间范围">
            <button v-for="range in ranges" :key="range" type="button" :aria-pressed="days === range" @click="days = range">
              近{{ range }}天
            </button>
          </div>
        </header>
        <TrendChart v-if="view?.trend?.points?.length" v-bind="view.trend" />
        <p v-else class="empty" role="status">{{ loading ? '正在读取趋势…' : error ? '暂时无法读取市场趋势。' : '该时段暂无趋势数据。' }}</p>
      </section>
      <section class="panel ask-panel" aria-labelledby="overview-ask-title">
        <header class="panel-head"><h2 id="overview-ask-title"><AppIcon name="spark" /> 小罗盘追问</h2><RouterLink to="/ask" class="open-ask">打开问答</RouterLink></header>
        <p class="muted">有市场、产品或运营策略的问题？</p>
        <RouterLink v-for="question in questions" :key="question" class="question"
          :to="{ name: 'Ask', query: { q: question } }">
          <AppIcon name="chat" /> <span>{{ question }}</span> <AppIcon name="arrow" />
        </RouterLink>
        <form class="ask-form" @submit.prevent="goToAsk">
          <input v-model.trim="questionInput" aria-label="你的出海问题" :maxlength="ASK_QUESTION_LIMIT" placeholder="输入你的问题…" />
          <button type="submit" aria-label="前往小罗盘问答" :disabled="!questionInput"><AppIcon name="arrow" /></button>
        </form>
      </section>
      <ActivityFeed class="recent-panel" :limit="2" />
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { getOverview, type DashboardOverview, type MetricKey, type TrendDays } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import { ASK_QUESTION_LIMIT } from '@/composables/useAskConversation'
import { useDashboardResource } from '@/composables/useDashboardResource'
import ActivityFeed from './ActivityFeed.vue'
import TrendChart from './TrendChart.vue'

const ranges: TrendDays[] = [7, 30, 90]
const days = ref<TrendDays>(7)
const example = ref(false)
const questionInput = ref('')
const router = useRouter()
const cards = [
  { label: '今日分析产品', key: 'products', icon: 'box' },
  { label: '市场机会', key: 'opportunities', icon: 'bars' },
  { label: '合规风险', key: 'risks', icon: 'shield' },
  { label: '平均评分', key: 'rating', icon: 'star' },
] as const
const questions = [
  '当前类目的竞争情况如何？',
  '哪些商品关键词更有潜力？',
  '如何优化产品定价？',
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

function changeTone(value: number, key: MetricKey) {
  const direction = key === 'risks' ? -value : value
  return direction > 0 ? 'positive' : direction < 0 ? 'negative' : undefined
}

function goToAsk(): void {
  if (questionInput.value) void router.push({ name: 'Ask', query: { q: questionInput.value.slice(0, ASK_QUESTION_LIMIT) } })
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
h2 { display: flex; align-items: center; gap: var(--sp-2); color: var(--c-ink); font-size: var(--fs-section); line-height: var(--lh-section); }
:is(h2, .question) .app-icon { color: var(--c-primary); }
.metrics { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: var(--sp-3); padding: 0; list-style: none; }
.metrics li {
  --metric-accent: #1d65c4;
  --metric-start: #e5f4ff;
  --metric-end: #bcdfff;
  display: flex;
  gap: var(--sp-3);
  align-items: center;
  min-width: 0;
  min-height: 104px;
  padding: var(--sp-4);
  border: 1px solid #fcfdff;
  border-radius: var(--r-card);
  background: radial-gradient(ellipse 38% 28% at 91% 107%, var(--metric-end), transparent 99%),
    radial-gradient(ellipse 28% 21% at 67% 109%, var(--metric-end), transparent 99%), var(--surface-glass);
  box-shadow: var(--shadow-card);
}
.metrics [data-metric="opportunities"] { --metric-accent: #1c69b7; --metric-start: #def3ff; --metric-end: #b8e2ff; }
.metrics [data-metric="risks"] { --metric-accent: #6547bf; --metric-start: #f0eaff; --metric-end: #d7cbff; }
.metrics [data-metric="rating"] { --metric-accent: #94510c; --metric-start: #fff7e7; --metric-end: #ffe2bd; }
.metrics li div { display: grid; min-width: 0; }
.metrics span, .metrics small, .muted { color: var(--c-ink-2); }
.metrics small[data-tone="positive"] { color: var(--c-green); }
.metrics small[data-tone="negative"] { color: var(--c-red); }
.metrics strong { color: var(--c-ink); font-size: clamp(23px, 2.15vw, 34px); line-height: 1.14; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.metrics .metric-icon { display: grid; flex: none; place-items: center; width: clamp(39px, 4.1vw, 56px); aspect-ratio: 1; border: 1px solid #ffffffbd; border-radius: 50%; background: linear-gradient(140deg, var(--metric-start), var(--metric-end)); color: var(--metric-accent); font-size: clamp(15px, 1.85vw, 24px); }
.overview-grid { display: grid; grid-template-columns: minmax(0,1.77fr) minmax(0,1fr); grid-template-areas: "trend ask" "recent ask"; align-items: start; gap: var(--sp-3); }
.trend-panel { grid-area: trend; }
.ask-panel { grid-area: ask; }
.recent-panel { grid-area: recent; }
.panel { display: grid; min-width: 0; gap: var(--sp-3); padding: var(--sp-4); border: 1px solid #f8fcff; border-radius: var(--r-card); background: var(--surface-glass); box-shadow: var(--shadow-card); }
.periods button, .quiet { min-height: 36px; padding: 0 var(--sp-3); border: 0; border-radius: 999px; background: transparent; color: var(--c-primary); font: inherit; cursor: pointer; }
.periods button[aria-pressed="true"], .quiet:hover { background: #d4eaff; font-weight: 650; }
.quiet { text-decoration: underline; }
.tag { padding: 0 var(--sp-2); border-radius: var(--r-control); background: var(--c-yellow-bg); color: var(--c-yellow); }
a { color: var(--c-primary); }
.open-ask { display: inline-flex; align-items: center; min-height: var(--h-control); }
.question { display: grid; grid-template-columns: auto minmax(0,1fr) auto; gap: var(--sp-2); align-items: center; min-height: var(--h-control); padding: var(--sp-2) var(--sp-3); border-radius: var(--r-control); background: #e5effecc; color: var(--c-ink); text-decoration: none; }
.question:hover { background: var(--c-selected); }
.ask-form { display: flex; min-width: 0; gap: var(--sp-2); }
.ask-form input { flex: 1; width: 100%; min-width: 0; min-height: var(--h-control); padding-inline: var(--sp-3); border: 1px solid var(--c-line); border-radius: 999px; background: #fafdff; font: inherit; color: var(--c-ink); }
.ask-form button { display: grid; flex: none; place-items: center; width: var(--h-control); height: var(--h-control); border: none; border-radius: 50%; background: var(--surface-action); color: #fff; cursor: pointer; }
.ask-form button:disabled { background: #d2eaff; color: var(--c-primary); cursor: default; }
.empty { display: grid; place-content: center; min-height: 224px; padding: var(--sp-4); border-radius: var(--r-control); background: #e8f3ff90; color: var(--c-ink-2); }
:is(button, a, input):focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (prefers-reduced-motion: no-preference) {
  .metrics li, .trend-panel, .ask-panel, .recent-panel {
    animation: panel-arrival var(--motion-enter) var(--entrance-delay, 0ms) backwards;
  }
  .metrics li:nth-child(2) { --entrance-delay: 40ms; }
  .metrics li:nth-child(3) { --entrance-delay: 80ms; }
  .metrics li:nth-child(4) { --entrance-delay: 120ms; }
  .trend-panel { --entrance-delay: 95ms; }
  .ask-panel { --entrance-delay: 135ms; }
  .recent-panel { --entrance-delay: 165ms; }
}
@media (min-width: 1260px) {
  .metrics { width: 91%; }
  .overview-grid { width: 87%; }
}
@media (max-width: 770px) {
  .metrics { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .metrics li { min-height: 90px; gap: var(--sp-2); padding: var(--sp-3); }
  .overview-grid { grid-template-columns: minmax(0,1fr); grid-template-areas: "trend" "ask" "recent"; }
  .periods button, .quiet { min-height: var(--h-control); }
}
</style>
