<template>
  <div class="date-slider">
    <label :for="inputId">查看日期</label>
    <div class="slider-control" :style="{ '--date-position': percentage + '%' }">
      <span ref="track" class="slider-track" aria-hidden="true">
        <span class="slider-fill"></span>
        <span class="slider-thumb"></span>
      </span>
      <input :id="inputId" v-model.number="selected" type="range" min="0" :max="max" :aria-valuetext="valueText"
        @pointermove="followPointer" @wheel="onWheel" />
    </div>
    <output :for="inputId" aria-live="off">{{ valueText }}</output>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, useId } from 'vue'

const props = defineProps<{ max: number; valueText: string }>()
const selected = defineModel<number>({ required: true })
const inputId = useId()
const track = ref<HTMLElement>()
const percentage = computed(() => props.max ? Math.min(100, Math.max(0, selected.value * 100 / props.max)) : 0)
let lastWheel = -Infinity

function followPointer(event: PointerEvent): void {
  if (event.pointerType !== 'mouse' || event.buttons || !track.value || !props.max) return
  const { left, width } = track.value.getBoundingClientRect()
  if (!width) return
  const index = Math.round((event.clientX - left) * props.max / width)
  selected.value = Math.min(props.max, Math.max(0, index))
}

function onWheel(event: WheelEvent): void {
  if (event.ctrlKey || !event.deltaY || Math.abs(event.deltaX) >= Math.abs(event.deltaY)) return
  const next = selected.value + Math.sign(event.deltaY)
  if (next < 0 || next > props.max) return
  event.preventDefault()
  if (event.timeStamp - lastWheel < 65) return
  lastWheel = event.timeStamp
  selected.value = next
}
</script>

<style scoped>
.date-slider {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 0 var(--sp-2);
  min-width: 0;
  color: var(--c-ink-2);
}
.date-slider label { white-space: nowrap; }
.date-slider output {
  min-inline-size: 20ch;
  color: var(--c-primary);
  font-size: 12px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  text-align: end;
}
.slider-control {
  --slider-thumb: 16px;
  position: relative;
  min-height: 32px;
  border-radius: var(--r-control);
}
.slider-control:has(input:focus-visible) { outline: 2px solid var(--c-primary); outline-offset: 1px; }
.slider-track {
  position: absolute;
  top: 50%;
  inset-inline: calc(var(--slider-thumb) / 2);
  height: 5px;
  border-radius: 999px;
  background: #c6d9f0;
  transform: translateY(-50%);
  pointer-events: none;
}
.slider-fill {
  display: block;
  width: var(--date-position);
  height: 100%;
  border-radius: inherit;
  background: var(--c-primary);
}
.slider-thumb {
  position: absolute;
  top: 50%;
  left: var(--date-position);
  width: var(--slider-thumb);
  height: var(--slider-thumb);
  border: 2px solid var(--c-primary);
  border-radius: 50%;
  background: var(--c-primary);
  transform: translate(-50%, -50%);
}
.slider-control:is(:hover, :focus-within) .slider-thumb { box-shadow: 0 0 0 4px rgb(58 120 195 / 15%); }
.slider-control input {
  appearance: none;
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  margin: 0;
  opacity: 0;
  cursor: pointer;
}
.slider-control input::-webkit-slider-thumb { appearance: none; width: var(--slider-thumb); height: var(--slider-thumb); }
.slider-control input::-moz-range-thumb { width: var(--slider-thumb); height: var(--slider-thumb); border: 0; }
@media (max-width: 600px) {
  .date-slider { grid-template-columns: auto minmax(0, 1fr); }
  .slider-control { grid-row: 2; grid-column: 1 / -1; min-height: var(--h-control); }
  .date-slider output { min-inline-size: 0; }
}
@media (prefers-reduced-motion: no-preference) {
  .slider-fill { transition: width 175ms var(--ease-arrive); }
  .slider-thumb { transition: left 175ms var(--ease-arrive), box-shadow 160ms var(--ease-arrive); }
}
</style>
