<template>
  <div v-if="points.length && points.some(point => point.value !== null)" class="daily-series">
    <div class="daily-axis" aria-hidden="true"><span>{{ format(top) }}</span><span>{{ format(top / 2) }}</span><span>{{ format(0) }}</span></div>
    <div class="daily-plot">
      <div class="daily-bars" :style="{ '--columns': points.length }" @pointerleave="hovering = false">
        <button v-for="(point, index) in points" :key="point.date" type="button" tabindex="-1"
          :data-selected="selected === index" :aria-label="describe(point)" @pointerenter="inspect(index)" @click="inspect(index)">
          <span v-if="point.value !== null && point.value > 0" :style="{ height: point.value / top * 100 + '%' }"></span>
        </button>
        <span v-if="hovering" class="daily-tooltip" :style="{ '--position': (selected + .5) / points.length * 100 + '%' }" aria-hidden="true">{{ label }}</span>
      </div>
      <div class="daily-dates" aria-hidden="true"><span>{{ points[0].date }}</span><span v-if="points.length > 1">{{ points.at(-1)?.date }}</span></div>
    </div>
    <TrendDateSlider v-if="points.length > 1" v-model="selected" :max="points.length - 1" :value-text="label" />
    <p v-else class="daily-single">{{ label }}</p>
  </div>
  <EmptyState v-else :title="empty" />
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import EmptyState from '@/components/common/EmptyState.vue'
import TrendDateSlider from '@/components/dashboard/TrendDateSlider.vue'

type Point = { date: string; value: number | null }
const props = defineProps<{ points: Point[]; format: (value: number) => string; empty: string; wholeNumbers?: boolean }>()
const selected = ref(0)
const hovering = ref(false)
const top = computed(() => {
  const peak = Math.max(0, ...props.points.map(point => point.value ?? 0)) || 1
  return props.wholeNumbers ? Math.ceil(peak / 2) * 2 : peak
})
function describe(point: Point): string { return point.date + ' · ' + (point.value === null ? '未上报' : props.format(point.value)) }
const label = computed(() => props.points[selected.value] ? describe(props.points[selected.value]) : '')
watch(() => props.points, points => { selected.value = Math.max(0, points.length - 1); hovering.value = false }, { immediate: true })
function inspect(index: number): void { hovering.value = true; selected.value = index }
</script>

<style scoped>
.daily-series { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 8px 12px; min-width: 0; }
.daily-series :deep(.date-slider), .daily-single { grid-column: 1 / -1; }
.daily-axis { height: 148px; display: flex; flex-direction: column; justify-content: space-between; text-align: end; }
.daily-axis, .daily-dates, .daily-single { font-size: 12px; line-height: 1.2; color: var(--glacier-readable); }
.daily-plot { min-width: 0; }
.daily-bars { position: relative; display: grid; grid-template-columns: repeat(var(--columns), minmax(0, 1fr)); height: 148px; border-block: 1px solid var(--glacier-line); background: linear-gradient(var(--glacier-line), var(--glacier-line)) center / 100% 1px no-repeat; }
.daily-bars button { display: flex; align-items: end; justify-content: center; min-width: 0; border: 0; padding: 0; border-radius: 4px 4px 0 0; background: transparent; cursor: crosshair; }
.daily-bars button[data-selected=true] { background: var(--glacier-wash); }
.daily-bars button span { width: min(62%, 32px); border-radius: 4px 4px 0 0; background: linear-gradient(var(--glacier-deep), var(--glacier-primary)); }
.daily-dates { display: flex; justify-content: space-between; gap: 8px; margin-top: 7px; }
.daily-tooltip { position: absolute; z-index: 1; top: 7px; left: clamp(72px, var(--position), 100% - 72px); translate: -50% 0; padding: 4px 8px; border-radius: 6px; background: var(--glacier-ink); color: white; font-size: 11px; white-space: nowrap; pointer-events: none; }
.daily-single { margin: 0; }
</style>
