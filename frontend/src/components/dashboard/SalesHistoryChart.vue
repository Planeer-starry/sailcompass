<template>
  <figure v-if="points.length" class="sales-chart">
    <figcaption><strong>{{ title }}</strong><span>{{ unit }}</span></figcaption>
    <div v-if="points.length > 1" class="chart-grid" aria-hidden="true">
      <div class="chart-scale"><span v-for="(tick, index) in ticks" :key="tick" :style="{ top: index * 25 + '%' }">{{ tick }}</span></div>
      <svg viewBox="0 0 600 168" preserveAspectRatio="none">
        <line v-for="index in 5" :key="index" x1="0" x2="600" :y1="(index - 1) * 42" :y2="(index - 1) * 42" />
        <polygon v-if="!indexed" :points="`0,168 ${line} 600,168`" />
        <polyline :points="line" :stroke-dasharray="indexed ? '5 3' : undefined" />
        <template v-if="indexed"><circle v-for="point in coordinates" :key="point.day" :cx="point.x" :cy="point.y" r="1.8" /></template>
      </svg>
      <div class="chart-dates"><time v-for="point in dates" :key="point.day" :datetime="point.day">{{ point.day.slice(5) }}</time></div>
    </div>
    <p v-else>现有 {{ points[0].day }} 的单次观测，趋势待补充。</p>
    <details>
      <summary>{{ indexed ? '查看历史观测数据' : '查看历史成交数据' }}</summary>
      <table>
        <caption class="visually-hidden">{{ indexed ? '历史观测样本' : '历史成交样本' }}</caption>
        <thead><tr><th scope="col">日期</th><th scope="col">{{ indexed ? '指数' : '销量（件）' }}</th></tr></thead>
        <tbody><tr v-for="point in points" :key="point.day"><td>{{ point.day }}</td><td>{{ point.units }}</td></tr></tbody>
      </table>
    </details>
  </figure>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { DailySale } from '@/api/endpoints/warehouse'

const props = withDefaults(defineProps<{ sales: DailySale[]; indexed?: boolean; title?: string; unit?: string }>(), {
  title: '历史成交走势', unit: '单 SKU · 件 / 日',
})
const points = computed(() => [...props.sales].sort((a, b) => a.day.localeCompare(b.day)))
const step = computed(() => props.indexed ? 25 : Math.max(1, Math.ceil(Math.max(0, ...points.value.map(({ units }) => units)) / 4)))
const ticks = computed(() => [4, 3, 2, 1, 0].map((factor) => factor * step.value))
const coordinates = computed(() => points.value.map(({ day, units }, _, values) => {
  const start = Date.parse(values[0].day)
  const finish = Date.parse(values[values.length - 1].day)
  const x = (Date.parse(day) - start) * 600 / Math.max(1, finish - start)
  const y = 168 - units * 168 / ticks.value[0]
  return { day, x, y }
}))
const line = computed(() => coordinates.value.map(({ x, y }) => `${x},${y}`).join(' '))
const dates = computed(() => {
  const last = points.value.length - 1
  return points.value.filter((_, index) => index === 0 || index === last)
})
</script>

<style scoped>
.sales-chart { display: grid; gap: 8px; margin: 0; min-width: 0; }
figcaption { display: flex; align-items: baseline; flex-wrap: wrap; justify-content: space-between; gap: 8px; }
figcaption span, .chart-scale, .chart-dates { color: var(--c-ink-2); font-size: 12px; }
.chart-grid { display: grid; grid-template-columns: auto minmax(0, 1fr); grid-template-rows: clamp(118px, 18vw, 172px) auto; gap: 5px 9px; padding: 10px 12px 7px; border-radius: var(--r-control); background: var(--forecast-bg); }
.chart-scale { position: relative; display: grid; justify-items: end; }
.chart-scale span { grid-area: 1 / 1; position: relative; align-self: start; translate: 0 -50%; }
svg { width: 100%; height: 100%; }
line { stroke: #dceaf1; vector-effect: non-scaling-stroke; }
polygon { fill: #dceff9; }
polyline { fill: none; stroke: #277cad; stroke-width: 2; stroke-linejoin: round; vector-effect: non-scaling-stroke; }
circle { fill: #277cad; }
.chart-dates { grid-column: 2; display: flex; justify-content: space-between; }
summary { cursor: pointer; font-weight: 600; }
table { width: min(100%, 350px); margin-top: 8px; border-collapse: collapse; text-align: start; }
th, td { padding: 3px 8px; border-bottom: 1px solid var(--forecast-border); text-align: start; }
</style>
