<template>
  <div class="trend-chart">
    <div class="series-head">
      <p class="series-name">百分制 · 0–100 {{ unit }}<span v-if="hasGaps"> · 虚线跨过未评分日期</span></p>
      <p v-if="latest" class="latest-index">
        <strong>{{ valueLabel(latest.value) }}</strong>
        <span>{{ latest.date }} · 最近有评分</span>
      </p>
    </div>
    <div ref="plot" class="plot">
      <canvas v-show="latest" ref="canvas" aria-hidden="true" @pointermove="hoverPoint" @pointerdown="pickPoint" />
      <div v-if="!latest" class="plot-empty">
        <slot name="empty">
          <p role="status">{{ points.length ? '该时段暂无已评分报告。' : emptyMessage }}</p>
        </slot>
      </div>
      <p class="plot-status" role="status">{{ points.length ? status : '' }}</p>
    </div>
    <div class="chart-controls" :class="{ 'chart-controls--empty': !points.length }" :aria-hidden="!points.length || undefined">
      <TrendDateSlider v-if="points.length" v-model="selected" :max="points.length - 1" :value-text="selectedLabel" />
      <details>
        <summary>查看数据表</summary>
        <div class="table-wrap">
          <table>
            <caption>{{ label }}</caption>
            <thead><tr><th scope="col">报告创建日</th><th scope="col">指数</th></tr></thead>
            <tbody><tr v-for="point in points" :key="point.date"><th scope="row">{{ point.date }}</th><td>{{ valueLabel(point.value) }}</td></tr></tbody>
          </table>
        </div>
      </details>
    </div>
    <details class="index-method bento-inset">
      <summary>评分口径</summary>
      <div class="index-method-body">
        <p>单份报告按需求（demand）、竞争（competition）、时机（timing）、差异化壁垒（moat）和单位经济（unit economics）评为 1–5 分。</p>
        <p>按报告创建日（UTC+8）归组，取当天创建且已完成的有评分报告，平均分 × 20 后取整。当天无有效评分时留空。</p>
        <RouterLink :to="{ name: 'Skills', query: { scope: 'market' } }" class="action-button">查看相关 Skill</RouterLink>
      </div>
    </details>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import TrendDateSlider from './TrendDateSlider.vue'

const props = withDefaults(defineProps<{
  label?: string
  unit?: string
  points?: { date: string; value: number | null }[]
  status?: string
  emptyMessage?: string
}>(), { label: '市场机会指数', unit: '点', points: () => [], status: '', emptyMessage: '该时段暂无趋势数据。' })
const plot = ref<HTMLElement>()
const canvas = ref<HTMLCanvasElement>()
const scored = computed(() => props.points.flatMap(({ value }, index) => hasScore(value) ? [index] : []))
const hasGaps = computed(() => scored.value.some((index, position, indices) =>
  position > 0 && index - indices[position - 1] > 1,
))
const latestIndex = computed(() => scored.value.at(-1) ?? -1)
const latest = computed(() => props.points[latestIndex.value])
const selected = ref(Math.max(0, latestIndex.value))
let resize: ResizeObserver | undefined
const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })
const bounds = { left: 48, right: 23, top: 39, bottom: 32 }
const selectedLabel = computed(() => {
  const point = props.points[selected.value]
  return point ? `${point.date} · ${valueLabel(point.value)}` : ''
})

function hasScore(value: number | null): value is number {
  return value !== null && Number.isFinite(value)
}

function valueLabel(value: number | null): string {
  return hasScore(value) ? `${number.format(value)}${props.unit ? ' ' + props.unit : ''}` : '未评分'
}

function draw(): void {
  const element = canvas.value
  if (!element) return
  const width = element.clientWidth
  const height = element.clientHeight
  if (width <= bounds.left + bounds.right || !height) return
  const ratio = window.devicePixelRatio || 1
  element.width = width * ratio
  element.height = height * ratio
  const context = element.getContext('2d')
  if (!context) return
  context.scale(ratio, ratio)
  const { left, right, top, bottom } = bounds
  const baseline = height - bottom
  const graphWidth = width - left - right
  const x = (index: number) => left + graphWidth * (props.points.length > 1 ? index / (props.points.length - 1) : .5)
  const y = (value: number) => baseline - (baseline - top) * value / 100
  const theme = getComputedStyle(element)
  const labelColor = theme.getPropertyValue('--c-ink-2').trim()
  const gridColor = theme.getPropertyValue('--c-line').trim()
  const seriesColor = theme.getPropertyValue('--c-chart-line').trim()
  const tooltipColor = theme.getPropertyValue('--c-primary').trim()
  context.font = '12px system-ui'
  context.fillStyle = labelColor
  for (let tick = 0; tick <= 4; tick += 1) {
    const value = 25 * tick
    const at = y(value)
    context.beginPath()
    context.strokeStyle = gridColor
    context.moveTo(left, at)
    context.lineTo(width - right, at)
    context.stroke()
    context.fillText(String(value), 9, at + 4)
  }
  const segments: { x: number; y: number }[][] = [[]]
  props.points.forEach(({ value }, index) => {
    if (!hasScore(value)) {
      if (segments.at(-1)?.length) segments.push([])
    } else {
      segments.at(-1)?.push({ x: x(index), y: y(value) })
    }
  })
  const gradient = context.createLinearGradient(0, top, 0, baseline)
  gradient.addColorStop(0, 'rgb(109 177 255 / 52%)')
  gradient.addColorStop(1, 'rgb(109 177 255 / 0%)')
  let previous: { x: number; y: number } | undefined
  for (const segment of segments) {
    if (!segment.length) continue
    if (previous) {
      context.save()
      context.beginPath()
      context.moveTo(previous.x, previous.y)
      context.lineTo(segment[0].x, segment[0].y)
      context.strokeStyle = seriesColor
      context.lineWidth = 2.1
      context.setLineDash([5, 4])
      context.stroke()
      context.restore()
    }
    previous = segment.at(-1)
    context.beginPath()
    context.moveTo(segment[0].x, segment[0].y)
    for (const point of segment.slice(1)) context.lineTo(point.x, point.y)
    context.lineTo(segment.at(-1)!.x, baseline)
    context.lineTo(segment[0].x, baseline)
    context.closePath()
    context.fillStyle = gradient
    context.fill()
    context.beginPath()
    context.moveTo(segment[0].x, segment[0].y)
    for (const point of segment.slice(1)) context.lineTo(point.x, point.y)
    context.strokeStyle = seriesColor
    context.lineWidth = 2.1
    context.lineJoin = 'round'
    context.stroke()
    if (segment.length === 1 || props.points.length <= 14) {
      context.fillStyle = seriesColor
      for (const point of segment) {
        context.beginPath()
        context.arc(point.x, point.y, 2.75, 0, Math.PI * 2)
        context.fill()
      }
    }
  }
  const current = props.points[selected.value]
  if (current) {
    const at = x(selected.value)
    context.beginPath()
    context.moveTo(at, top)
    context.lineTo(at, baseline)
    context.strokeStyle = `color-mix(in srgb, ${seriesColor} 50%, transparent)`
    context.lineWidth = 1
    context.setLineDash([3,3])
    context.stroke()
    context.setLineDash([])
    if (hasScore(current.value)) {
      const markerY = y(current.value)
      context.beginPath()
      context.arc(at, markerY, 10, 0, Math.PI * 2)
      context.fillStyle = 'rgb(52 126 223 / 15%)'
      context.fill()
      context.beginPath()
      context.arc(at, markerY, 5, 0, Math.PI * 2)
      context.fillStyle = seriesColor
      context.fill()
      context.strokeStyle = '#fff'
      context.lineWidth = 1.5
      context.stroke()
    }

    const badge = current.date.slice(5).replace('-', '/') + ' · ' + valueLabel(current.value)
    context.font = '600 12px system-ui'
    const badgeWidth = context.measureText(badge).width + 16
    const badgeX = Math.max(7, Math.min(width - badgeWidth - 7, at - badgeWidth / 2))
    const badgeY = 7
    context.beginPath()
    context.roundRect(badgeX, badgeY, badgeWidth, 23, 7)
    context.fillStyle = tooltipColor
    context.fill()
    context.fillStyle = '#fff'
    context.fillText(badge, badgeX + 8, badgeY + 15.5)
  }
  context.fillStyle = labelColor
  context.font = '12px system-ui'
  const axisSteps = width > 510 ? 6 : 3
  const indices = new Set(Array.from({ length: axisSteps + 1 }, (_, index) => Math.round((props.points.length - 1) * index / axisSteps)))
  for (const index of indices) {
    const point = props.points[index]
    if (!point) continue
    const short = point.date.slice(5).replace('-', '/')
    context.fillText(short, Math.min(width - 33, x(index) - 14), height - 8)
  }
}

function hoverPoint(event: PointerEvent): void {
  if (event.pointerType !== 'touch') pickPoint(event)
}

function pickPoint(event: PointerEvent): void {
  const element = canvas.value
  const [first] = scored.value
  if (!element || first === undefined) return
  const rect = element.getBoundingClientRect()
  const width = element.clientWidth - bounds.left - bounds.right
  if (!rect.width || width <= 0) return
  const offset = (event.clientX - rect.left) * element.clientWidth / rect.width
  const position = (offset - bounds.left) / width * (props.points.length - 1)
  selected.value = scored.value.reduce((closest, index) =>
    Math.abs(index - position) < Math.abs(closest - position) ? index : closest, first)
}

watch(() => props.points, () => {
  const next = Math.max(0, latestIndex.value)
  if (selected.value === next) draw()
  else selected.value = next
}, { flush: 'post' })
watch(selected, draw, { flush: 'post' })
onMounted(() => {
  if (plot.value && typeof ResizeObserver !== 'undefined') {
    resize = new ResizeObserver(draw)
    resize.observe(plot.value)
  }
  draw()
})
onBeforeUnmount(() => resize?.disconnect())
</script>

<style scoped>
.trend-chart { display: grid; gap: var(--sp-2); min-width: 0; }
.series-head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-1) var(--sp-2); min-height: 29px; }
.series-name { margin: 0; color: var(--c-ink-2); font-size: 13px; }
.latest-index { display: flex; align-items: baseline; flex-wrap: wrap; gap: var(--sp-2); margin: 0; color: var(--c-ink-2); font-size: 12px; }
.latest-index strong { font-size: 18px; color: var(--c-primary); font-variant-numeric: tabular-nums; }
.plot { position: relative; min-width: 0; height: clamp(172px, 19vw, 216px); background: linear-gradient(160deg, #e8f3ffb0, #f3f9ffd0); border-radius: var(--r-control); }
canvas { display: block; width: 100%; height: 100%; cursor: crosshair; touch-action: pan-y; }
.plot-empty { display: grid; place-items: center; height: 100%; margin: 0; padding: var(--sp-3); color: var(--c-ink-2); text-align: center; }
.plot-empty > p { margin: 0; }
.plot-empty > :slotted(.generation-prompt) { max-width: 440px; }
.plot-status { position: absolute; inset: var(--sp-1) auto auto var(--sp-2); max-width: calc(100% - 2 * var(--sp-2)); margin: 0; pointer-events: none; }
.plot-status:not(:empty) { padding: 0 var(--sp-2); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); font-size: 12px; }
.chart-controls { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: start; gap: var(--sp-1) var(--sp-3); }
.chart-controls--empty { visibility: hidden; min-height: 32px; }
.chart-controls--empty .table-wrap { display: none; }
.chart-controls details[open] { grid-column: 1 / -1; }
summary { cursor: pointer; color: var(--c-primary); min-height: 32px; line-height: 32px; font-size: 13px; }
.table-wrap { max-height: 260px; overflow: auto; }
table { width: 100%; border-collapse: collapse; text-align: left; }
td, th { padding: var(--sp-1) var(--sp-2); border-bottom: 1px solid var(--c-line); }
caption { text-align: left; padding-bottom: var(--sp-2); }
.index-method { --bento-surface: var(--bento-tint); padding-inline: var(--sp-3); }
.index-method-body { display: grid; gap: var(--sp-2); justify-items: start; padding-bottom: var(--sp-3); }
.index-method-body p { margin: 0; color: var(--c-ink-2); }
@media (max-width: 640px) {
  .chart-controls { grid-template-columns: minmax(0, 1fr); }
  summary { min-height: var(--h-control); }
}
</style>
