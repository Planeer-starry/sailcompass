<template>
  <section class="creation-trend bento-card" aria-labelledby="product-trends">
    <header class="trend-head">
      <div><h2 id="product-trends">报告创建趋势</h2><p>按日期统计最近 {{ reports.length }} 份报告</p></div>
      <div class="ranges" role="group" aria-label="报告趋势时间范围">
        <button v-for="range in ranges" :key="range" type="button" :aria-label="`近 ${range} 天`"
          :aria-pressed="days === range" @click="days = range">{{ range }}D</button>
      </div>
    </header>
    <div v-if="loading" class="chart-placeholder" role="status" aria-label="正在读取创建趋势">
      <Skeleton height="140px" /><Skeleton width="58%" />
    </div>
    <ErrorBanner v-else-if="error" message="暂时无法读取创建趋势。" :retry="retry" />
    <div v-else-if="!points.some(point => point.count)" class="chart-placeholder chart-empty">
      <AppIcon name="bars" />
      <strong>近 {{ days }} 天暂无报告</strong>
      <span>创建报告后，趋势会在这里更新。</span>
    </div>
    <div v-else class="chart" :data-dense="days !== 7" :style="{ '--day-count': days }">
      <div class="plot">
        <div class="axis" aria-hidden="true"><span v-for="tick in ticks" :key="tick">{{ tick }}</span></div>
        <div class="graph" @pointerleave="hovering = false">
          <div class="grid-lines" aria-hidden="true"><span v-for="tick in ticks" :key="tick"></span></div>
          <div class="columns">
            <button v-for="(point, index) in points" :key="point.date" type="button" tabindex="-1"
              :aria-label="describe(point)" :data-selected="selected === index" :data-today="index === days - 1"
              @pointerenter="inspect(index)" @click="inspect(index)">
              <span v-if="point.count" :style="{ height: point.count / ticks[0] * 100 + '%' }"></span>
            </button>
          </div>
          <div v-if="hovering" class="chart-tip" aria-hidden="true"
            :style="{ '--tip-position': ((selected + .5) / days) * 100 + '%' }">{{ selectedLabel }}</div>
        </div>
      </div>
      <div class="dates" aria-hidden="true">
        <time v-for="(point, index) in points" :key="point.date" :datetime="point.date"
          :data-anchor="index === 0 || index === days - 1" :data-today="index === days - 1">
          {{ showDate(index) ? point.label : '' }}
        </time>
      </div>
      <TrendDateSlider v-model="selected" :max="days - 1" :value-text="selectedLabel" />
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { TaskLite } from '@/api/endpoints/tasks'
import type { TrendDays } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import ErrorBanner from '@/components/common/ErrorBanner.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import TrendDateSlider from './TrendDateSlider.vue'

const props = defineProps<{ reports: TaskLite[]; loading: boolean; error: boolean; retry: () => void }>()
const ranges: TrendDays[] = [7, 30, 90]
const days = ref<TrendDays>(7)
const selected = ref(6)
const hovering = ref(false)
const dateKey = (date: Date) => date.toLocaleDateString('sv-SE')
const points = computed(() => {
  const counts = new Map<string, number>()
  for (const report of props.reports) {
    const time = new Date(report.created < 1e12 ? report.created * 1000 : report.created)
    if (!Number.isFinite(time.getTime())) continue
    const key = dateKey(time)
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }
  const today = new Date()
  return Array.from({ length: days.value }, (_, index) => {
    const date = new Date(today.getFullYear(), today.getMonth(), today.getDate() - days.value + index + 1)
    const key = dateKey(date)
    return { date: key, label: (date.getMonth() + 1) + '/' + date.getDate(), count: counts.get(key) ?? 0 }
  })
})
const ticks = computed(() => {
  const step = Math.max(1, Math.ceil(Math.max(...points.value.map(point => point.count)) / 3))
  return [step * 3, step * 2, step, 0]
})
const selectedLabel = computed(() => {
  const point = points.value[selected.value]
  return point ? describe(point) : ''
})
watch(days, value => { selected.value = value - 1; hovering.value = false })

function describe(point: { date: string; count: number }): string { return `${point.date} · ${point.count} 份报告` }
function inspect(index: number): void { selected.value = index; hovering.value = true }
function showDate(index: number): boolean {
  const interval = days.value === 7 ? 1 : days.value === 30 ? 6 : 18
  return index === days.value - 1 || index % interval === 0
}
</script>

<style scoped>
.creation-trend { display: grid; gap: 14px; min-width: 0; padding: var(--bento-padding); }
.trend-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; }
h2, p { margin: 0; }
h2 { color: var(--glacier-ink); font-size: 17px; line-height: 25px; }
p, .chart-empty span { color: var(--glacier-readable); font-size: 13px; }
.ranges { display: flex; gap: 2px; padding: 3px; border: 1px solid var(--glacier-line); border-radius: 9px; background: var(--glacier-page); }
.ranges button { min-width: 35px; min-height: 32px; padding: 0 7px; border: 1px solid transparent; border-radius: 6px; background: transparent; color: var(--glacier-ink); font: inherit; font-size: 12px; cursor: pointer; }
.ranges button:hover { background: var(--glacier-wash); }
.ranges button[aria-pressed=true] { border-color: var(--glacier-line); background: var(--glacier-card); font-weight: 700; }
.ranges button:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.chart { display: grid; gap: 8px; min-width: 0; --axis-width: 3ch; }
.plot { display: grid; grid-template-columns: var(--axis-width) minmax(0, 1fr); gap: 8px; height: 169px; }
.axis, .grid-lines { display: flex; flex-direction: column; justify-content: space-between; }
.axis { text-align: end; font-size: 11px; line-height: 1; color: var(--glacier-readable); }
.graph { position: relative; min-width: 0; }
.grid-lines, .columns { position: absolute; inset: 0; }
.grid-lines span { border-top: 1px solid var(--glacier-line); }
.columns, .dates { display: grid; grid-template-columns: repeat(var(--day-count), minmax(0, 1fr)); }
.columns button { display: flex; min-width: 0; align-items: flex-end; justify-content: center; border: 0; border-radius: 5px 5px 0 0; padding: 0; background: transparent; cursor: crosshair; }
.columns button[data-today=true], .columns button[data-selected=true] { background: rgb(105 189 224 / 14%); }
.columns button span { width: min(56%, 34px); border-radius: 4px 4px 0 0; background: linear-gradient(var(--glacier-deep), var(--glacier-primary)); }
.columns button[data-selected=true] span { background: var(--glacier-deep); }
.dates { padding-inline-start: calc(var(--axis-width) + 8px); color: var(--glacier-readable); font-size: 11px; text-align: center; }
.dates time { white-space: nowrap; display: grid; justify-content: center; }
.dates time[data-anchor=true]:first-child { justify-content: start; }
.dates time[data-anchor=true]:last-child { justify-content: end; }
.dates time[data-today=true] { color: var(--glacier-ink); font-weight: 750; }
.chart-tip { position: absolute; z-index: 1; inset-inline-start: clamp(69px, var(--tip-position), calc(100% - 69px)); inset-block-start: 8px; translate: -50% 0; padding: 5px 8px; border-radius: 6px; color: white; background: var(--glacier-ink); font-size: 11px; white-space: nowrap; pointer-events: none; }
.chart-placeholder { min-height: 222px; display: grid; align-content: center; gap: 10px; }
.chart-empty { justify-items: center; text-align: center; background: var(--glacier-page); border: 1px solid var(--glacier-line); border-radius: 10px; padding: 16px; }
.chart-empty .app-icon { width: 23px; height: 23px; color: var(--glacier-deep); }
@media (max-width: 500px) {
  [data-dense=true] .dates time[data-anchor=false] { visibility: hidden; }
}
@media (prefers-reduced-motion: no-preference) {
  .ranges button, .columns button { transition: background-color var(--glacier-interaction); }
}
</style>
