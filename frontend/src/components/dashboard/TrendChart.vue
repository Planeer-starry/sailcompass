<template>
  <div class="trend-chart">
    <div ref="plot" class="plot">
      <canvas ref="canvas" aria-hidden="true" @pointermove="pickPoint" />
    </div>
    <div v-if="points.length" class="chart-selection">
      <label for="trend-day">查看日期</label>
      <input id="trend-day" v-model.number="selected" type="range" min="0" :max="points.length - 1" :aria-valuetext="selectedLabel" />
      <output for="trend-day">{{ selectedLabel }}</output>
    </div>
    <details v-if="points.length">
      <summary>查看数据表</summary>
      <div class="table-wrap">
        <table>
          <caption>{{ label }}</caption>
          <thead><tr><th scope="col">日期</th><th scope="col">数值</th></tr></thead>
          <tbody><tr v-for="point in points" :key="point.date"><th scope="row">{{ point.date }}</th><td>{{ valueLabel(point.value) }}</td></tr></tbody>
        </table>
      </div>
    </details>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{ label: string; unit: string; points: { date: string; value: number | null }[] }>()
const plot = ref<HTMLElement>()
const canvas = ref<HTMLCanvasElement>()
const selected = ref(Math.max(0, props.points.length - 1))
let resize: ResizeObserver | undefined
const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })
const bounds = { left: 46, right: 18, top: 18, bottom: 30 }
const selectedLabel = computed(() => {
  const point = props.points[selected.value]
  return point ? `${point.date} · ${valueLabel(point.value)}` : ''
})

function valueLabel(value: number | null): string {
  return value === null ? '暂无数据' : `${number.format(value)}${props.unit ? ' ' + props.unit : ''}`
}

function draw(): void {
  const element = canvas.value
  if (!element) return
  const width = element.clientWidth
  const height = element.clientHeight
  if (!width || !height) return
  const ratio = window.devicePixelRatio || 1
  element.width = width * ratio
  element.height = height * ratio
  const context = element.getContext('2d')
  if (!context) return
  context.scale(ratio, ratio)
  const { left, right, top, bottom } = bounds
  const baseline = height - bottom
  const graphWidth = width - left - right
  const max = Math.max(1, ...props.points.flatMap(({ value }) => value !== null && Number.isFinite(value) ? [value] : []))
  const limit = max * 1.1
  const x = (index: number) => left + graphWidth * (props.points.length > 1 ? index / (props.points.length - 1) : .5)
  const y = (value: number) => baseline - (baseline - top) * value / limit
  const theme = getComputedStyle(element)
  const labelColor = theme.getPropertyValue('--c-ink-2').trim()
  const gridColor = theme.getPropertyValue('--c-line').trim()
  const seriesColor = theme.getPropertyValue('--c-primary').trim()
  const markerColor = theme.getPropertyValue('--c-input-line').trim()
  context.font = '12px system-ui'
  context.fillStyle = labelColor
  for (let tick = 0; tick <= 4; tick += 1) {
    const value = max * tick / 4
    const at = y(value)
    context.beginPath()
    context.strokeStyle = gridColor
    context.moveTo(left, at)
    context.lineTo(width - right, at)
    context.stroke()
    context.fillText(new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 1 }).format(value), 0, at + 4)
  }
  const segments: { x: number; y: number }[][] = [[]]
  props.points.forEach(({ value }, index) => {
    if (value === null || !Number.isFinite(value)) {
      if (segments.at(-1)?.length) segments.push([])
    } else {
      segments.at(-1)?.push({ x: x(index), y: y(value) })
    }
  })
  const gradient = context.createLinearGradient(0, top, 0, baseline)
  gradient.addColorStop(0, `color-mix(in srgb, ${seriesColor} 20%, transparent)`)
  gradient.addColorStop(1, 'transparent')
  for (const segment of segments) {
    if (!segment.length) continue
    context.beginPath()
    context.moveTo(segment[0].x, segment[0].y)
    for (const point of segment.slice(1)) context.lineTo(point.x, point.y)
    context.strokeStyle = seriesColor
    context.lineWidth = 2.25
    context.stroke()
    context.lineTo(segment.at(-1)!.x, baseline)
    context.lineTo(segment[0].x, baseline)
    context.closePath()
    context.fillStyle = gradient
    context.fill()
  }
  const current = props.points[selected.value]
  if (current?.value !== null && current) {
    const at = x(selected.value)
    context.beginPath()
    context.moveTo(at, top)
    context.lineTo(at, baseline)
    context.strokeStyle = markerColor
    context.lineWidth = 1
    context.stroke()
    context.beginPath()
    context.arc(at, y(current.value), 4.5, 0, Math.PI * 2)
    context.fillStyle = seriesColor
    context.fill()
  }
  context.fillStyle = labelColor
  const indices = new Set([0, Math.floor((props.points.length - 1) / 2), props.points.length - 1])
  for (const index of indices) {
    const point = props.points[index]
    if (!point) continue
    const short = point.date.slice(5).replace('-', '/')
    context.fillText(short, Math.min(width - 33, x(index) - 14), height - 8)
  }
}

function pickPoint(event: PointerEvent): void {
  if (props.points.length < 2 || !canvas.value) return
  const width = canvas.value.clientWidth - bounds.left - bounds.right
  const raw = (event.offsetX - bounds.left) / width * (props.points.length - 1)
  selected.value = Math.min(props.points.length - 1, Math.max(0, Math.round(raw)))
}

watch(() => props.points, () => { selected.value = Math.max(0, props.points.length - 1); draw() }, { flush: 'post' })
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
.plot { min-width: 0; background: linear-gradient(var(--c-selected), var(--c-card)); border-radius: var(--r-control); }
canvas { display: block; width: 100%; height: clamp(160px, 20vw, 226px); }
.chart-selection { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.chart-selection input { flex: 1; min-width: 90px; min-height: var(--h-control); accent-color: var(--c-primary); }
output { color: var(--c-primary); font-weight: 650; }
summary { cursor: pointer; color: var(--c-primary); min-height: var(--h-control); line-height: var(--h-control); }
.table-wrap { max-height: 260px; overflow: auto; }
table { width: 100%; border-collapse: collapse; text-align: left; }
td, th { padding: var(--sp-1) var(--sp-2); border-bottom: 1px solid var(--c-line); }
caption { text-align: left; padding-bottom: var(--sp-2); }
</style>
