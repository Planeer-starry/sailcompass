<template>
  <div class="date-field">
    <FieldPopover v-model:open="open" :id="id" :label="label + '日历'" role="dialog" :min-width="304"
      @escape="trigger?.focus()">
      <div class="field-control date-trigger" :data-open="open" :aria-invalid="touched && invalid || undefined">
        <input ref="input" type="text" data-field-part :value="draft" :aria-label="label"
          placeholder="YYYY-MM-DD" maxlength="10" autocomplete="off"
          :aria-invalid="touched && invalid || undefined" :aria-describedby="touched && invalid ? errorId : undefined"
          @input="onInput" @blur="touched = true" @invalid="touched = true" @keydown.alt.down.prevent="show" />
        <button ref="trigger" type="button" class="calendar-trigger" :aria-label="label + '日历'"
          aria-haspopup="dialog" :aria-expanded="open" :aria-controls="open ? id : undefined"
          @click="open ? (open = false) : show()"><AppIcon name="calendar" /></button>
      </div>
      <template #panel>
        <div class="calendar-header">
          <button type="button" class="calendar-nav" aria-label="上个月" :disabled="!canShiftMonth(-1)"
            @click="shiftMonth(-1)"><AppIcon class="previous" name="chevron" /></button>
          <strong aria-live="polite">{{ monthLabel }}</strong>
          <button type="button" class="calendar-nav" aria-label="下个月" :disabled="!canShiftMonth(1)"
            @click="shiftMonth(1)"><AppIcon name="chevron" /></button>
        </div>
        <div class="calendar-grid" role="grid" :aria-label="monthLabel" @keydown="onDayKey">
          <div class="calendar-row weekdays" role="row">
            <span v-for="day in weekdays" :key="day" role="columnheader" :aria-label="'星期' + day">{{ day }}</span>
          </div>
          <div v-for="(week, index) in weeks" :key="index" class="calendar-row" role="row">
            <div v-for="cell in week" :key="cell.day.getTime()" role="gridcell"
              :aria-selected="cell.value === model && cell.value !== ''">
              <button type="button" class="calendar-day" :id="id + '-' + cell.value"
                :disabled="!cell.value" :tabindex="cell.value === activeDate ? 0 : -1"
                :data-other-month="cell.day.getUTCMonth() !== cursor.getUTCMonth()"
                :data-selected="cell.value === model && cell.value !== ''"
                :aria-current="cell.value === today ? 'date' : undefined"
                :aria-label="cell.value ? dayLabel.format(cell.day) : undefined" @click="pick(cell.value)">
                {{ cell.value ? cell.day.getUTCDate() : '' }}
              </button>
            </div>
          </div>
        </div>
        <div class="calendar-actions">
          <button type="button" @click="pick('')">清除日期</button>
          <button type="button" @click="pick(today)">今天</button>
        </div>
      </template>
    </FieldPopover>
    <small v-if="touched && invalid" :id="errorId" class="date-error">{{ validationMessage }}</small>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import FieldPopover from './FieldPopover.vue'

defineProps<{ label: string }>()
const model = defineModel<string>({ required: true })
const id = useId()
const errorId = id + '-error'
const input = ref<HTMLInputElement>()
const trigger = ref<HTMLButtonElement>()
const draft = ref(model.value)
const touched = ref(false)
const open = ref(false)
const validationMessage = '请输入有效日期，格式为 YYYY-MM-DD。'
const weekdays = ['一', '二', '三', '四', '五', '六', '日']
const dayLabel = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'full', timeZone: 'UTC' })

function iso(day: Date): string {
  const year = day.getUTCFullYear()
  return year >= 1 && year <= 9999 ? day.toISOString().slice(0, 10) : ''
}

function parseDate(value: string): Date | undefined {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return
  const date = new Date(value + 'T00:00:00Z')
  return iso(date) === value ? date : undefined
}

function currentDate(): string {
  const now = new Date()
  return [
    String(now.getFullYear()).padStart(4, '0'),
    String(now.getMonth() + 1).padStart(2, '0'),
    String(now.getDate()).padStart(2, '0'),
  ].join('-')
}

const today = ref(currentDate())
const cursor = ref(new Date(today.value + 'T00:00:00Z'))
const activeDate = computed(() => iso(cursor.value))
const monthLabel = computed(() => cursor.value.getUTCFullYear() + '年' + (cursor.value.getUTCMonth() + 1) + '月')
const invalid = computed(() => Boolean(draft.value && !parseDate(draft.value)))
const weeks = computed(() => {
  const first = new Date(cursor.value)
  first.setUTCDate(1)
  const mondayOffset = (first.getUTCDay() + 6) % 7
  return Array.from({ length: 6 }, (_, week) => Array.from({ length: 7 }, (_, column) => {
    const day = new Date(first)
    day.setUTCDate(1 - mondayOffset + week * 7 + column)
    return { day, value: iso(day) }
  }))
})

watch(model, (value) => { draft.value = value })
watch([invalid, input], ([bad, field]) => field?.setCustomValidity(bad ? validationMessage : ''), { flush: 'sync' })

function onInput(event: Event): void {
  draft.value = (event.target as HTMLInputElement).value
  if (!invalid.value) model.value = draft.value
}

function focusDay(): void {
  void nextTick(() => {
    if (!open.value) return
    const day = document.getElementById(id + '-' + activeDate.value)
    day?.focus({ preventScroll: true })
    day?.scrollIntoView({ block: 'nearest', behavior: 'instant' })
  })
}

function show(): void {
  today.value = currentDate()
  cursor.value = parseDate(draft.value) ?? new Date(today.value + 'T00:00:00Z')
  open.value = true
  focusDay()
}

function pick(value: string): void {
  model.value = value
  draft.value = value
  touched.value = false
  open.value = false
  trigger.value?.focus({ preventScroll: true })
}

function nextMonth(delta: number): Date {
  const month = new Date(cursor.value)
  month.setUTCMonth(month.getUTCMonth() + delta, 1)
  return month
}

function canShiftMonth(delta: number): boolean {
  return Boolean(iso(nextMonth(delta)))
}

function shiftMonth(delta: number): void {
  const date = nextMonth(delta)
  if (!iso(date)) return
  const monthEnd = new Date(date)
  monthEnd.setUTCMonth(date.getUTCMonth() + 1, 0)
  date.setUTCDate(Math.min(cursor.value.getUTCDate(), monthEnd.getUTCDate()))
  cursor.value = date
}

function onDayKey(event: KeyboardEvent): void {
  const { key } = event
  if (key === 'PageUp' || key === 'PageDown') {
    event.preventDefault()
    shiftMonth((key === 'PageUp' ? -1 : 1) * (event.shiftKey ? 12 : 1))
  } else {
    const offset = (cursor.value.getUTCDay() + 6) % 7
    const steps: Record<string, number> = {
      ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7, Home: -offset, End: 6 - offset,
    }
    if (!Object.prototype.hasOwnProperty.call(steps, key)) return
    event.preventDefault()
    const day = new Date(cursor.value)
    day.setUTCDate(day.getUTCDate() + steps[key])
    if (iso(day)) cursor.value = day
  }
  focusDay()
}
</script>

<style scoped>
.date-field { display: grid; gap: var(--sp-1); min-width: 0; }
.date-trigger { display: flex; align-items: stretch; gap: 2px; padding-block: 0; padding-inline-end: 3px; }
.date-trigger input { flex: 1 1 0; width: 100%; min-width: 0; padding: 0; border: 0; outline: none; background: transparent; color: inherit; font: inherit; }
.date-trigger input::placeholder { color: #566f92; opacity: 1; }
.calendar-trigger, .calendar-nav, .calendar-day, .calendar-actions button {
  display: grid; place-items: center; min-width: 0; border: 1px solid transparent; border-radius: 9px;
  background: transparent; color: var(--c-primary); font: inherit; cursor: pointer;
}
.calendar-trigger { flex: 0 0 36px; }
.calendar-trigger[aria-expanded="true"] { background: var(--c-selected); }
.calendar-trigger:focus-visible, .calendar-nav:focus-visible, .calendar-day:focus-visible, .calendar-actions button:focus-visible {
  outline: 2px solid var(--c-primary); outline-offset: -2px;
}
.calendar-header { display: grid; grid-template-columns: 40px 1fr 40px; place-items: center; gap: 4px; padding: 3px; }
.calendar-nav { width: 100%; height: 36px; }
.calendar-nav .previous { transform: rotate(180deg); }
.calendar-nav:disabled, .calendar-day:disabled { opacity: .4; cursor: default; }
.calendar-grid { display: grid; gap: 2px; padding: 3px; }
.calendar-row { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 2px; text-align: center; }
.weekdays { padding-block: 4px; color: var(--c-ink-2); font-size: 12px; font-weight: 600; }
.calendar-day { width: 100%; min-height: 35px; padding: 0; color: var(--c-ink); font-variant-numeric: tabular-nums; }
.calendar-day[data-other-month="true"] { color: var(--c-ink-2); }
.calendar-day[aria-current="date"] { border-color: var(--c-selected-line); font-weight: 700; }
.calendar-day[data-selected="true"] { background: var(--c-primary); color: #fff; font-weight: 700; }
.calendar-day[data-selected="true"]:focus-visible { outline-color: #fff; }
.calendar-trigger:hover, .calendar-nav:hover:not(:disabled), .calendar-day:hover:not(:disabled, [data-selected="true"]),
.calendar-actions button:hover { background: var(--c-selected); }
.calendar-actions { display: flex; justify-content: space-between; gap: 4px; margin-top: 5px; padding-top: 4px; border-top: 1px solid var(--c-line); }
.calendar-actions button { min-height: 36px; padding: 0 8px; font-weight: 650; }
.date-error { color: var(--c-red); }
</style>
