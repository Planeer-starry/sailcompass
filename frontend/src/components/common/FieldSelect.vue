<template>
  <FieldPopover v-model:open="open" :id="id" :label="label" role="listbox"
    :max-width="menuMaxWidth" :max-height="menuMaxHeight">
    <button :id="inputId" type="button" class="field-control select-trigger" role="combobox"
      :aria-label="label" :aria-describedby="describedBy" :aria-expanded="open" :aria-controls="open ? id : undefined"
      :aria-activedescendant="open && active >= 0 ? optionId(active) : undefined"
      @click="open ? (open = false) : show()" @keydown="onKey">
      <span ref="selectedLabel">{{ options.find((entry) => entry.value === model)?.label ?? model }}</span>
      <AppIcon name="chevron" />
    </button>
    <template #panel>
      <div v-for="(group, groupIndex) in groups" :key="groupIndex" :role="group.label ? 'group' : 'presentation'"
        :aria-label="group.label" class="field-option-group">
        <div v-if="group.label" aria-hidden="true" class="field-group-label">{{ group.label }}</div>
        <div v-for="{ option, index } in group.entries" :id="optionId(index)" :key="index" role="option"
          class="field-option" :data-active="index === active" :aria-selected="option.value === model"
          @pointermove="active = index" @mousedown.prevent @click="choose(index)">
          <span data-option-label>{{ option.label }}</span><AppIcon v-if="option.value === model" name="check" />
        </div>
      </div>
    </template>
  </FieldPopover>
</template>

<script setup lang="ts" generic="T extends string | number">
import { computed, nextTick, ref, useId } from 'vue'
import { useFieldSelectionMotion } from '@/composables/useFieldSelectionMotion'
import AppIcon from './AppIcon.vue'
import FieldPopover from './FieldPopover.vue'

type Option = { value: T; label: string; group?: string }
const props = defineProps<{
  label: string
  inputId?: string
  describedBy?: string
  options: readonly Option[]
  sharedTransition?: boolean
  menuMaxWidth?: number
  menuMaxHeight?: number
}>()
const model = defineModel<T>({ required: true })
const id = useId()
const open = ref(false)
const active = ref(-1)
const selectedLabel = ref<HTMLElement>()
const groups = computed(() => {
  const result: { label?: string; entries: { option: Option; index: number }[] }[] = []
  props.options.forEach((option, index) => {
    let group = result.at(-1)
    if (!group || group.label !== option.group) {
      group = { label: option.group, entries: [] }
      result.push(group)
    }
    group.entries.push({ option, index })
  })
  return result
})
const motion = useFieldSelectionMotion()
let query = ''
let lastKey = 0
const optionId = (index: number) => id + '-' + index

function reveal(): void {
  void nextTick(() => {
    if (open.value) document.getElementById(optionId(active.value))?.scrollIntoView?.({ block: 'nearest' })
  })
}

function show(): void {
  motion.cancel()
  active.value = Math.max(0, props.options.findIndex(({ value }) => value === model.value))
  query = ''
  open.value = true
  reveal()
}

function choose(index: number): void {
  const option = props.options[index]
  open.value = false
  if (!option) return
  const source = props.sharedTransition && model.value !== option.value
    ? document.getElementById(optionId(index))?.querySelector<HTMLElement>('[data-option-label]')
    : null
  model.value = option.value
  if (source) motion.transfer(source, () => selectedLabel.value, option.label)
}

function onKey(event: KeyboardEvent): void {
  const { key } = event
  const max = props.options.length - 1
  if (key === 'ArrowDown' || key === 'ArrowUp' || key === 'Home' || key === 'End') {
    event.preventDefault()
    if (!open.value) show()
    else if (key === 'ArrowDown') active.value = Math.min(max, active.value + 1)
    else if (key === 'ArrowUp') active.value = Math.max(0, active.value - 1)
    if (key === 'Home') active.value = 0
    if (key === 'End') active.value = max
    reveal()
  } else if (open.value && (key === 'Enter' || key === ' ')) {
    event.preventDefault()
    choose(active.value)
  } else if (key.length === 1 && key !== ' ' && !event.metaKey && !event.ctrlKey && !event.altKey) {
    if (!open.value) show()
    const now = performance.now()
    query = (now - lastKey < 550 ? query : '') + key.toLocaleLowerCase()
    lastKey = now
    const match = props.options.findIndex(({ label, value }) =>
      label.toLocaleLowerCase().startsWith(query) || String(value).toLocaleLowerCase().startsWith(query))
    if (match >= 0) active.value = match
    reveal()
  }
}
</script>

<style scoped>
.select-trigger, .field-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  text-align: start;
  cursor: pointer;
}
.select-trigger span { min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.select-trigger .app-icon { flex: none; color: var(--c-primary); transform: rotate(90deg); }
.select-trigger[aria-expanded="true"] .app-icon { transform: rotate(-90deg); }
.field-option-group + .field-option-group { margin-top: 4px; padding-top: 4px; border-top: 1px solid var(--c-line); }
.field-group-label { padding: 5px 10px 3px; color: var(--c-ink-2); font-size: .86em; font-weight: 650; }
.field-option { min-height: 40px; padding: 7px 10px; border-radius: 8px; }
.field-option[aria-selected="true"] { background: var(--bento-tint); color: var(--c-primary); font-weight: 700; }
.field-option[data-active="true"] { background: var(--c-selected); }
.field-option .app-icon { flex: none; }
@media (prefers-reduced-motion: no-preference) {
  .select-trigger .app-icon { transition: transform 220ms var(--ease-spring); }
  .field-option { transition: background-color 160ms var(--ease-arrive); }
}
</style>
