<template>
  <div v-if="points.length && points.some(point => point.value !== null)" class="daily-series" :class="{ 'daily-week': weekly }">
    <div class="daily-axis" aria-hidden="true"><span>{{ format(top) }}</span><span>{{ format(top / 2) }}</span><span>{{ format(0) }}</span></div>
    <div class="daily-plot">
      <div class="daily-bars" :style="{ '--columns': points.length }" @pointerleave="hovering = false">
        <button v-for="(point, index) in points" :key="point.date" type="button" tabindex="-1"
          :data-selected="selected === index" :aria-label="describe(point)"
          :style="{ '--bar-size': (point.value ?? 0) / top * 100 + '%' }"
          @pointerenter="inspect(index)" @click="inspect(index)">
          <span v-if="weekly" class="bar-value" aria-hidden="true">{{ point.value }}</span>
          <span v-if="point.value !== null && point.value > 0" class="bar-fill"></span>
        </button>
        <span v-if="hovering" class="daily-tooltip" :style="{ '--position': (selected + .5) / points.length * 100 + '%' }" aria-hidden="true">{{ label }}</span>
      </div>
      <div v-if="weekly" class="week-dates" aria-hidden="true">
        <span v-for="(point, index) in points" :key="point.date" :data-selected="selected === index">{{ point.date.slice(5).replace('-', '/') }}</span>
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
const weekly = computed(() => props.wholeNumbers && props.points.length === 7
  && props.points.every(point => point.value !== null && point.value < 10_000))
const top = computed(() => {
  const peak = Math.max(0, ...props.points.map(point => point.value ?? 0)) || 1
  // Leave enough headroom for the seven daily labels without rounding the counts.
  return props.wholeNumbers ? Math.ceil(peak * (weekly.value ? 1.21 : 1) / 2) * 2 : peak
})
function describe(point: Point): string { return point.date + ' · ' + (point.value === null ? '未上报' : props.format(point.value)) }
const label = computed(() => props.points[selected.value] ? describe(props.points[selected.value]) : '')
watch(() => props.points, points => { selected.value = Math.max(0, points.length - 1); hovering.value = false }, { immediate: true })
function inspect(index: number): void { hovering.value = true; selected.value = index }
</script>

<style scoped>
.daily-series { container-type: inline-size; display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 8px 12px; min-width: 0; }
.daily-series :deep(.date-slider), .daily-single { grid-column: 1 / -1; }
.daily-axis { height: 148px; display: flex; flex-direction: column; justify-content: space-between; text-align: end; }
.daily-axis, .daily-dates, .daily-single { font-size: 12px; line-height: 1.2; color: var(--glacier-readable); }
.daily-plot { min-width: 0; }
.daily-bars { position: relative; display: grid; grid-template-columns: repeat(var(--columns), minmax(0, 1fr)); height: 148px; border-block: 1px solid var(--glacier-line); background: linear-gradient(var(--glacier-line), var(--glacier-line)) center / 100% 1px no-repeat; }
.daily-bars button { position: relative; display: flex; align-items: end; justify-content: center; min-width: 0; border: 0; padding: 0; border-radius: 4px 4px 0 0; background: transparent; cursor: crosshair; }
.daily-bars button[data-selected=true] { background: var(--glacier-wash); }
.daily-bars .bar-fill {
  width: min(62%, 34px);
  height: var(--bar-size);
  border-radius: 5px 5px 0 0;
  background: linear-gradient(#2782af, #4498b9);
}
.daily-bars [data-selected=true] .bar-fill { background: linear-gradient(#10567d, #2079a0); }
.bar-value, .week-dates { display: none; }
@container (min-width: 375px) {
  .daily-week .daily-tooltip, .daily-week .daily-dates { display: none; }
  .bar-value, .week-dates {
    color: var(--admin-muted, var(--glacier-readable));
    font: 12px/1.4 var(--font-stack);
    font-variant-numeric: tabular-nums;
  }
  .bar-value {
    display: block;
    position: absolute;
    bottom: calc(var(--bar-size) + 3px);
    pointer-events: none;
  }
  .week-dates { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); margin-top: 6px; text-align: center; }
  .week-dates [data-selected=true], [data-selected=true] .bar-value { color: var(--c-primary); font-weight: 750; }
}
@container (max-width: 360px) {
  .daily-axis { max-width: 42px; overflow-wrap: anywhere; font-size: 11px; }
  .daily-dates { flex-wrap: wrap; }
}
.daily-dates { display: flex; justify-content: space-between; gap: 8px; margin-top: 7px; }
.daily-tooltip { position: absolute; z-index: 1; top: 7px; left: clamp(72px, var(--position), 100% - 72px); translate: -50% 0; padding: 4px 8px; border-radius: 6px; background: var(--glacier-ink); color: white; font-size: 11px; white-space: nowrap; pointer-events: none; }
.daily-single { margin: 0; }
</style>
