<template>
  <FieldPopover v-model:open="open" :id="id" :label="label" role="dialog" :max-height="290" @escape="focusTrigger">
    <button :id="inputId" ref="trigger" type="button" class="field-control multi-trigger" :disabled="disabled"
      aria-haspopup="dialog" :aria-expanded="open" :aria-controls="open ? id : undefined"
      @click="togglePanel">
      <span>{{ summary || '请选择' + label }}</span>
      <AppIcon name="chevron" />
    </button>
    <template #panel>
      <fieldset ref="list" class="multi-options">
        <legend class="visually-hidden">{{ label }}</legend>
        <label v-for="option in options" :key="option.value" class="multi-option"
          :data-selected="model.includes(option.value) || undefined">
          <input type="checkbox" :checked="model.includes(option.value)" :disabled="disabled" @change="toggle(option.value)" />
          <span>{{ option.label }}</span>
        </label>
      </fieldset>
      <div class="multi-footer">
        <span>已选 {{ model.length }} 项</span>
        <button type="button" class="action-button" @click="closePanel">完成</button>
      </div>
    </template>
  </FieldPopover>
</template>

<script setup lang="ts" generic="T extends string">
import { computed, nextTick, ref, useId, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import FieldPopover from './FieldPopover.vue'

const props = defineProps<{
  inputId: string
  label: string
  options: readonly { value: T; label: string }[]
  disabled?: boolean
}>()
const model = defineModel<T[]>({ required: true })
const id = useId()
const open = ref(false)
const trigger = ref<HTMLButtonElement>()
const list = ref<HTMLFieldSetElement>()
const summary = computed(() => props.options.filter(({ value }) => model.value.includes(value)).map(({ label }) => label).join('、'))
watch(() => props.disabled, (disabled) => { if (disabled) open.value = false })

function focusTrigger(): void {
  trigger.value?.focus({ preventScroll: true })
}

function togglePanel(): void {
  open.value = !open.value
  if (open.value) void nextTick(() => list.value?.querySelector('input')?.focus({ preventScroll: true }))
}

function closePanel(): void {
  open.value = false
  focusTrigger()
}

function toggle(value: T): void {
  if (props.disabled) return
  model.value = model.value.includes(value) ? model.value.filter((item) => item !== value) : [...model.value, value]
}
</script>

<style scoped>
.multi-trigger, .multi-option, .multi-footer { display: flex; align-items: center; gap: var(--sp-2); }
.multi-trigger { justify-content: space-between; text-align: start; cursor: pointer; }
.multi-trigger:disabled { cursor: default; }
.multi-trigger > span { min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.multi-trigger > .app-icon { color: var(--c-primary); transform: rotate(90deg); }
.multi-trigger[aria-expanded="true"] > .app-icon { transform: rotate(-90deg); }
.multi-options { display: grid; gap: 2px; margin: 0; padding: 0; border: 0; min-width: 0; }
.multi-option { min-height: 38px; padding: 4px 8px; border-radius: 8px; cursor: pointer; }
.multi-option:hover, .multi-option:focus-within { background: var(--c-selected); }
.multi-option[data-selected] { background: var(--bento-tint); color: var(--c-primary); font-weight: 700; }
.multi-option input { margin: 0; width: 16px; height: 16px; }
.multi-footer { justify-content: space-between; margin: 4px 0 0; padding: 4px 4px 0; border-top: 1px solid var(--c-line); color: var(--c-ink-2); }
.multi-footer .action-button { min-height: 34px; }
@media (prefers-reduced-motion: no-preference) {
  .multi-trigger > .app-icon { transition: transform 220ms var(--ease-spring); }
  .multi-option { transition: background-color var(--motion-fast); }
}
</style>
