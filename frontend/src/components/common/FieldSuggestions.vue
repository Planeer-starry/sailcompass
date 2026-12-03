<template>
  <FieldPopover v-model:open="open" :id="id" :label="label" role="listbox">
    <div class="field-control suggestion-field" :data-open="open">
      <input :id="inputId" ref="input" type="text" data-field-part role="combobox" aria-autocomplete="list" autocomplete="off"
        :aria-label="label" :aria-expanded="open" :aria-controls="open ? id : undefined"
        :aria-activedescendant="open && active >= 0 && matches[active] ? optionId(active) : undefined"
        :placeholder="placeholder" :required="required" :maxlength="maxlength" :value="model"
        @click="showMatches" @input="onInput" @keydown="onKey" />
      <button type="button" class="suggestion-toggle" :aria-label="'展开' + label + '选项'" :aria-expanded="open"
        :aria-controls="open ? id : undefined" :disabled="!options.length" @click="toggle">
        <AppIcon name="chevron" />
      </button>
    </div>
    <template #panel>
      <div v-for="(option, index) in matches" :id="optionId(index)" :key="option" role="option"
        class="suggestion-option" :data-active="index === active" :aria-selected="option === model"
        @pointermove="active = index" @mousedown.prevent @click="choose(index)">
        <span data-option-label>{{ option }}</span><AppIcon v-if="option === model" name="check" />
      </div>
    </template>
  </FieldPopover>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from 'vue'
import { useFieldSelectionMotion } from '@/composables/useFieldSelectionMotion'
import AppIcon from './AppIcon.vue'
import FieldPopover from './FieldPopover.vue'

const props = defineProps<{
  label: string
  inputId?: string
  options: readonly string[]
  placeholder?: string
  required?: boolean
  maxlength?: number
}>()
const model = defineModel<string>({ required: true })
const id = useId()
const input = ref<HTMLInputElement>()
const open = ref(false)
const showAll = ref(false)
const active = ref(-1)
const motion = useFieldSelectionMotion()
const query = computed(() => model.value.trim().toLocaleLowerCase())
const matches = computed(() => props.options.filter((value) =>
  showAll.value || value.toLocaleLowerCase().includes(query.value),
))
const optionId = (index: number) => id + '-' + index
watch(matches, (items) => {
  if (!items.length) open.value = false
  if (active.value >= items.length) active.value = -1
})

function toggle(): void {
  motion.cancel()
  input.value?.focus()
  showAll.value = true
  active.value = -1
  open.value = !open.value && matches.value.length > 0
}

function onInput(event: Event): void {
  motion.cancel()
  model.value = (event.target as HTMLInputElement).value
  showAll.value = false
  active.value = -1
  if (!(event as InputEvent).isComposing) void nextTick(showMatches)
}

function showMatches(): void {
  if (document.activeElement !== input.value) return
  showAll.value = false
  open.value = matches.value.length > 0
}

function choose(index: number): void {
  const value = matches.value[index]
  if (!value) return
  const source = document.getElementById(optionId(index))?.querySelector<HTMLElement>('[data-option-label]')
  model.value = value
  open.value = false
  motion.transfer(source ?? null, () => input.value, value)
  input.value?.focus()
}

function onKey(event: KeyboardEvent): void {
  if (event.isComposing) return
  if ((event.key === 'ArrowDown' || event.key === 'ArrowUp') && props.options.length) {
    event.preventDefault()
    if (!open.value) {
      showAll.value = true
      open.value = true
      active.value = event.key === 'ArrowDown' ? 0 : matches.value.length - 1
    } else {
      const step = event.key === 'ArrowDown' ? 1 : -1
      active.value = Math.max(0, Math.min(matches.value.length - 1, active.value + step))
    }
    void nextTick(() => document.getElementById(optionId(active.value))?.scrollIntoView({ block: 'nearest' }))
  } else if (event.key === 'Enter' && open.value) {
    if (active.value >= 0 && matches.value[active.value]) {
      event.preventDefault()
      choose(active.value)
    } else open.value = false
  }
}
</script>

<style scoped>
.suggestion-field, .suggestion-option { display: flex; align-items: center; gap: var(--sp-2); }
.suggestion-field { padding-block: 0; padding-inline-end: 3px; }
.suggestion-field input {
  flex: 1 1 0; align-self: stretch; width: 100%; min-width: 0; padding: 0;
  border: 0; outline: none; background: transparent; color: inherit; font: inherit;
}
.suggestion-field input::placeholder { color: #566f92; opacity: 1; }
.suggestion-toggle {
  display: grid; place-items: center; flex: 0 0 36px; min-height: 36px;
  border: 0; border-radius: 8px; background: transparent; color: var(--c-primary); cursor: pointer;
}
.suggestion-toggle:disabled { opacity: .4; cursor: default; }
.suggestion-toggle:focus-visible { outline: 2px solid var(--c-primary); outline-offset: -2px; }
.suggestion-toggle:not(:disabled):hover, .suggestion-toggle[aria-expanded="true"] { background: var(--c-selected); }
.suggestion-toggle .app-icon { transform: rotate(90deg); }
.suggestion-toggle[aria-expanded="true"] .app-icon { transform: rotate(-90deg); }
.suggestion-option { justify-content: space-between; min-height: 40px; padding: 7px 10px; border-radius: 8px; cursor: pointer; }
.suggestion-option[data-active="true"] { background: var(--c-selected); }
.suggestion-option[aria-selected="true"] { color: var(--c-primary); font-weight: 700; }
@media (prefers-reduced-motion: no-preference) {
  .suggestion-toggle .app-icon { transition: transform 220ms var(--ease-spring); }
  .suggestion-option { transition: background-color 160ms var(--ease-arrive); }
}
</style>
