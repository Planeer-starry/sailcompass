<template>
  <section class="overview" aria-label="运营概览">
    <div class="overview-grid">
      <slot name="report-cards" />
      <section class="panel ask-panel bento-card" aria-labelledby="overview-ask-title" data-home-reveal>
        <h2 id="overview-ask-title"><AppIcon name="compass" /> 小罗盘</h2>
        <RouterLink class="question action-card bento-inset"
          :to="{ name: 'Ask', query: { q: '第一份出海报告需要从哪一步开始？' } }">
          <AppIcon name="chat" /> <span>需要从哪一步开始？</span> <AppIcon name="arrow" />
        </RouterLink>
        <RouterLink to="/ask" class="action-button ask-link">打开问答 <AppIcon name="arrow" /></RouterLink>
        <details class="ask-more">
          <summary>更多问题</summary>
          <div class="ask-more-content">
            <RouterLink v-for="question in questions" :key="question" class="question action-card bento-inset"
              :to="{ name: 'Ask', query: { q: question } }">
              <AppIcon name="chat" /> <span>{{ question }}</span> <AppIcon name="arrow" />
            </RouterLink>
            <form class="ask-form" @submit.prevent="goToAsk">
              <input v-model.trim="questionInput" aria-label="你的出海问题" :maxlength="ASK_QUESTION_LIMIT" placeholder="输入你的问题…" />
              <button type="submit" aria-label="前往小罗盘问答" :disabled="!questionInput"><AppIcon name="arrow" /></button>
            </form>
          </div>
        </details>
      </section>
    </div>
    <header class="overview-heading">
      <button class="action-button action-button--primary overview-refresh" type="button"
        :aria-disabled="loading || refreshing || undefined" @click="refresh">
        <AppIcon name="refresh" />
        <span>{{ refreshing ? '正在刷新…' : '刷新实际数据' }}</span>
      </button>
      <button v-if="canShowExample" class="action-button" type="button" @click="example = true">
        <AppIcon name="book" />
        <span>查看示例</span>
      </button>
      <span v-if="view?.demo" class="tag">示例数据</span>
    </header>
    <ul class="metrics" :aria-busy="dataLoading || undefined">
      <template v-if="dataLoading">
        <li v-for="index in 4" :key="'metric-skeleton-' + index">
          <div class="metric-card bento-card metric-skeleton">
            <Skeleton class="metric-icon-skeleton" width="44px" height="44px" rounded="50%" />
            <div class="metric-skeleton-lines">
              <Skeleton width="52%" height="13px" />
              <Skeleton width="34%" height="26px" rounded="6px" />
            </div>
          </div>
        </li>
      </template>
      <template v-else>
        <li v-for="item in cards" :key="item.key" :data-metric="item.key" data-home-reveal>
          <RouterLink class="metric-card bento-card action-card" :to="item.to">
            <span class="metric-icon"><AppIcon :name="item.icon" /></span>
            <div><span>{{ item.label }}</span><strong>{{ metricLabel(view?.metrics?.[item.key]?.value, item.key) }}</strong>
              <small v-if="view?.metrics?.[item.key]?.change != null" :data-tone="changeTone(view.metrics[item.key].change!, item.key)">{{ metricChange(view.metrics[item.key].change!, item.key) }}</small>
            </div>
            <AppIcon class="metric-arrow" name="chevron" />
          </RouterLink>
        </li>
      </template>
    </ul>
    <section class="panel trend-panel bento-card" aria-labelledby="trend-title" data-home-reveal>
      <header class="panel-head">
        <h2 id="trend-title"><AppIcon name="bars" /> 市场机会指数</h2>
        <div class="periods" role="group" aria-label="趋势时间范围">
          <button v-for="range in ranges" :key="range" class="nav-underlined trend-period" type="button"
            :aria-pressed="days === range" @click="selectRange(range)">
            <span class="nav-underline">近{{ range }}天</span>
          </button>
        </div>
      </header>
      <Skeleton v-if="dataLoading" class="trend-skeleton" height="176px" rounded="12px" />
      <TrendChart v-else v-bind="view?.trend" :status="example ? '' : status"
        :empty-message="loading ? '正在读取趋势…' : error ? '暂时无法读取市场趋势。再次选择周期可重试。' : '该时段暂无趋势数据。'">
        <template v-if="view && !view.demo && !loading && !error" #empty>
          <GenerationPrompt message="市场机会指数来自已完成并评分的报告。" action="去分析市场"
            :to="{ name: 'Workbench', query: { section: 'insight' } }" />
        </template>
      </TrendChart>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import type { DashboardOverview, MetricKey, TrendDays } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import GenerationPrompt from '@/components/common/GenerationPrompt.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import { ASK_QUESTION_LIMIT } from '@/composables/useAskConversation'
import { useMarketTrend } from '@/composables/useMarketTrend'
import TrendChart from './TrendChart.vue'

const ranges: TrendDays[] = [7, 30, 90]
const days = ref<TrendDays>(7)
const example = ref(false)
const refreshing = ref(false)
const questionInput = ref('')
const router = useRouter()
const cards = [
  { label: '今日分析产品', key: 'products', icon: 'box', to: '/products' },
  { label: '市场机会条目', key: 'opportunities', icon: 'bars', to: '/insights' },
  { label: '合规风险', key: 'risks', icon: 'shield', to: '/compliance' },
  { label: '平均机会评分', key: 'rating', icon: 'star', to: { path: '/insights', query: { metric: 'rating' } } },
] as const
const questions = [
  '当前类目的竞争情况如何？',
  '哪些商品关键词更有潜力？',
  '如何优化产品定价？',
]
const { overview, status, loading, error, load } = useMarketTrend(days)
const canShowExample = computed(() => !loading.value && !overview.value && !example.value)
// 首次无数据加载时显示骨架；已有数据时刷新不替换为骨架（避免闪烁）。
const dataLoading = computed(() => loading.value && !overview.value && !example.value)
watch(days, () => { if (!example.value) void load() }, { immediate: true })
const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 1 })
const exampleDates = new Intl.DateTimeFormat('sv-SE', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: 'Asia/Shanghai' })
const exampleIndex = [60, null, 80, 70, null, 80, 80]
const view = computed<DashboardOverview | null>(() => {
  if (!example.value) return overview.value
  const now = Date.now()
  return {
    demo: true,
    metrics: {
      products: { value: 27, change: 0.125 }, opportunities: { value: 12, change: .08 },
      risks: { value: 3, change: -.25 }, rating: { value: 4.6, change: .1 },
    },
    trend: { label: '市场机会指数示意', unit: '点', points: Array.from({ length: days.value }, (_, index) => ({
      date: exampleDates.format(now - (days.value - index - 1) * 86_400_000),
      value: exampleIndex[exampleIndex.length - days.value + index] ?? null,
    })) },
  }
})

function metricLabel(value: number | null | undefined, key: MetricKey): string {
  if (value == null) return '—'
  if (key === 'rating') return `${value.toFixed(1)} / 5`
  return number.format(value) + (key === 'opportunities' ? ' 条' : '')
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

function selectRange(range: TrendDays): void {
  if (days.value !== range) days.value = range
  else if (error.value && !loading.value && !example.value) void load()
}

async function refresh(): Promise<void> {
  if (loading.value || refreshing.value) return
  refreshing.value = true
  example.value = false
  await load()
  refreshing.value = false
}
</script>

<style scoped>
.overview { display: grid; gap: var(--bento-gap); min-width: 0; }
.overview-heading, .panel-head, .periods { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.panel-head { justify-content: space-between; }
h2, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { display: flex; align-items: center; gap: var(--sp-2); color: var(--c-ink); font-size: var(--fs-section); line-height: var(--lh-section); }
:is(h2, .question) .app-icon { color: var(--c-primary); }
.metrics { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: var(--bento-gap); padding: 0; list-style: none; }
.metrics li {
  --metric-accent: #1d65c4;
  --metric-start: #e5f4ff;
  --metric-end: #bcdfff;
  min-width: 0;
}
.metric-card {
  display: flex;
  gap: var(--sp-3);
  align-items: center;
  min-width: 0;
  min-height: 104px;
  height: 100%;
  padding: var(--sp-4);
  text-decoration: none;
  --bento-surface: radial-gradient(ellipse 38% 28% at 91% 107%, var(--metric-end), transparent 99%),
    radial-gradient(ellipse 28% 21% at 67% 109%, var(--metric-end), transparent 99%), var(--surface-glass);
}
.metric-arrow { flex: none; margin-inline-start: auto; color: var(--metric-accent); }
.metrics [data-metric="opportunities"] { --metric-accent: #1c69b7; --metric-start: #def3ff; --metric-end: #b8e2ff; }
.metrics [data-metric="risks"] { --metric-accent: #6547bf; --metric-start: #f0eaff; --metric-end: #d7cbff; }
.metrics [data-metric="rating"] { --metric-accent: #94510c; --metric-start: #fff7e7; --metric-end: #ffe2bd; }
.metrics li div { display: grid; min-width: 0; }
.metrics span, .metrics small { color: var(--c-ink-2); }
.metrics small[data-tone="positive"] { color: var(--c-green); }
.metrics small[data-tone="negative"] { color: var(--c-red); }
.metrics strong { color: var(--c-ink); font-size: clamp(23px, 2.15vw, 34px); line-height: 1.14; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.metrics .metric-icon { display: grid; flex: none; place-items: center; width: clamp(39px, 4.1vw, 56px); aspect-ratio: 1; border: 1px solid #ffffffbd; border-radius: 50%; background: linear-gradient(140deg, var(--metric-start), var(--metric-end)); color: var(--metric-accent); font-size: clamp(15px, 1.85vw, 24px); }
.overview-grid { display: grid; grid-template-columns: minmax(0,1.16fr) minmax(0,1.08fr) minmax(0,.88fr); gap: var(--bento-gap); }
.ask-panel { align-content: start; }
.ask-link { justify-self: center; }
.ask-more summary { width: fit-content; color: var(--c-primary); cursor: pointer; }
.ask-more-content { display: grid; gap: var(--sp-2); padding-top: var(--sp-2); }
.panel { display: grid; min-width: 0; gap: var(--sp-3); padding: var(--sp-4); --bento-surface: var(--surface-glass); }
.periods button { min-height: 36px; padding: 0 var(--sp-3); border: 0; border-radius: 999px; background-color: transparent; color: var(--c-primary); font: inherit; font-weight: 650; cursor: pointer; }
.periods button[aria-pressed="true"] { background-color: #d4eaff; }
.overview-refresh { min-inline-size: 9.25rem; }
.overview-refresh[aria-disabled="true"] { cursor: progress; }
@media (prefers-reduced-motion: no-preference) {
  .overview-refresh[aria-disabled="true"] .app-icon { animation: refresh-spin 780ms linear infinite; }
}
@keyframes refresh-spin { to { rotate: 360deg; } }
.tag { padding: 0 var(--sp-2); border-radius: var(--r-control); background: var(--c-yellow-bg); color: var(--c-yellow); }
.question { display: grid; grid-template-columns: auto minmax(0,1fr) auto; gap: var(--sp-2); align-items: center; min-height: var(--h-control); padding: var(--sp-2) var(--sp-3); --bento-surface: var(--bento-tint); color: var(--c-ink); text-decoration: none; }
.question:hover { background: var(--c-selected); }
.ask-form { display: flex; min-width: 0; gap: var(--sp-2); }
.ask-form input { flex: 1; width: 100%; min-width: 0; min-height: var(--h-control); padding-inline: var(--sp-3); border: 1px solid var(--c-line); border-radius: 999px; background: #fafdff; font: inherit; color: var(--c-ink); }
.ask-form button { display: grid; flex: none; place-items: center; width: var(--h-control); height: var(--h-control); border: none; border-radius: 50%; background: var(--surface-action); color: var(--c-on-action); cursor: pointer; }
.ask-form button:hover:not(:disabled) { background: var(--c-action-hover); }
.ask-form button:disabled { background: #d2eaff; color: var(--c-primary); cursor: default; }
:is(button, a, input):focus-visible { outline: none; box-shadow: var(--focus-ring); }
.metrics li { --home-reveal-delay: 100ms; }
.metrics li:nth-child(2) { --home-reveal-delay: 142ms; }
.metrics li:nth-child(3) { --home-reveal-delay: 184ms; }
.metrics li:nth-child(4) { --home-reveal-delay: 226ms; }
.trend-panel { --home-reveal-delay: 235ms; }
.ask-panel { --home-reveal-delay: 272ms; }
@media (max-width: 767px) {
  .metrics { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .metric-card { min-height: 90px; gap: var(--sp-2); padding: var(--sp-3); }
  .overview-grid { grid-template-columns: minmax(0,1fr); }
  .periods button { min-height: var(--h-control); }
}
</style>
