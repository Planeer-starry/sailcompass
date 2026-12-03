<template>
  <div ref="anchor" class="field-anchor">
    <slot />
    <Teleport :to="portalTarget">
      <Transition name="field-pop">
        <div v-if="open" :id="id" ref="panel" class="field-popover"
          :role="role" :aria-label="label" :style="position"
          :data-side="above ? 'above' : 'below'">
          <slot name="panel" />
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch, type CSSProperties } from 'vue'

const props = withDefaults(defineProps<{
  id: string
  label: string
  role: 'listbox' | 'dialog'
  minWidth?: number
  maxWidth?: number
  maxHeight?: number
}>(), { minWidth: 160 })
const emit = defineEmits<{ escape: [] }>()
const open = defineModel<boolean>('open', { required: true })
const anchor = ref<HTMLElement>()
const portalTarget = computed(() => anchor.value?.closest('dialog, [role="dialog"][aria-modal="true"]') ?? 'body')
const panel = ref<HTMLElement>()
const above = ref(false)
const position = ref<CSSProperties>({ visibility: 'hidden' })

function positionPanel(): void {
  if (!panel.value || !anchor.value) return
  const bounds = anchor.value.getBoundingClientRect()
  const { clientWidth: viewportWidth, clientHeight: viewportHeight } = document.documentElement
  const margin = 10
  const gap = 8
  if (bounds.bottom <= 0 || bounds.top >= viewportHeight || bounds.width === 0) {
    open.value = false
    return
  }
  const width = Math.min(viewportWidth - margin * 2, props.maxWidth ?? Infinity, Math.max(bounds.width, props.minWidth))
  panel.value.style.width = width + 'px'
  const below = Math.max(0, viewportHeight - bounds.bottom - gap - margin)
  const upper = Math.max(0, bounds.top - gap - margin)
  const heightLimit = props.maxHeight ?? Infinity
  const naturalHeight = Math.min(panel.value.scrollHeight + 2, heightLimit)
  above.value = naturalHeight > below && upper > below
  const available = Math.min(above.value ? upper : below, heightLimit)
  position.value = {
    left: Math.max(margin, Math.min(bounds.left, viewportWidth - width - margin)) + 'px',
    top: (above.value ? Math.max(margin, bounds.top - gap - Math.min(naturalHeight, available)) : bounds.bottom + gap) + 'px',
    width: width + 'px',
    maxHeight: available + 'px',
  }
}

watch(open, (visible, _, cleanup) => {
  if (!visible) return
  positionPanel()
  const resize = typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(positionPanel)
  if (panel.value) resize?.observe(panel.value)
  if (anchor.value) resize?.observe(anchor.value)
  const controller = new AbortController()
  const options = { signal: controller.signal }
  const dismissOutside = (event: Event) => {
    const target = event.target
    if (!(target instanceof Node) || anchor.value?.contains(target) || panel.value?.contains(target)) return
    open.value = false
  }
  window.addEventListener('resize', positionPanel, options)
  window.addEventListener('scroll', (event) => {
    if (event.target instanceof Node && panel.value?.contains(event.target)) return
    positionPanel()
  }, { ...options, capture: true, passive: true })
  document.addEventListener('pointerdown', dismissOutside, options)
  document.addEventListener('focusin', dismissOutside, options)
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || event.defaultPrevented) return
    event.preventDefault()
    open.value = false
    emit('escape')
  }, { ...options, capture: true })
  cleanup(() => {
    resize?.disconnect()
    controller.abort()
  })
}, { flush: 'post' })
</script>

<style scoped>
.field-anchor { min-width: 0; }
.field-popover {
  position: fixed;
  z-index: 45;
  overflow: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: var(--c-selected-line) transparent;
  padding: var(--sp-2);
  border: var(--bento-border);
  border-radius: 15px;
  background: linear-gradient(#fff, #f1f7ff);
  color: var(--c-ink);
  box-shadow: var(--shadow-panel);
  transform-origin: 50% 0%;
}
.field-popover[data-side="above"] { transform-origin: 50% 100%; --field-pop-shift: 6px; }
.field-pop-leave-active { pointer-events: none; }

@media (prefers-reduced-motion: no-preference) {
  .field-pop-enter-active {
    transition: transform 280ms var(--ease-spring), opacity 160ms var(--ease-arrive);
  }
  .field-pop-leave-active {
    transition: transform 160ms var(--ease-leave), opacity 140ms var(--ease-leave);
  }
  .field-pop-enter-from, .field-pop-leave-to {
    transform: translateY(var(--field-pop-shift, -6px)) scale(.97);
    opacity: 0;
  }
}
</style>
