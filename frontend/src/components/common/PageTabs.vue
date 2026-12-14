<template>
  <nav ref="bar" class="page-tabs" :aria-label="label">
    <span v-if="indicator" class="page-tabs-marker" aria-hidden="true"
      :style="{ width: indicator.width + 'px', transform: 'translateX(' + indicator.left + 'px)' }" />
    <template v-for="tab in tabs" :key="tab.key">
      <RouterLink v-if="tab.to" v-slot="{ href, navigate }" custom :to="tab.to">
        <a :href="href" class="page-tab" :aria-current="active === tab.key ? 'page' : undefined" @click="navigate">
          <AppIcon v-if="tab.icon" :name="tab.icon" />{{ tab.label }}
        </a>
      </RouterLink>
      <button v-else class="page-tab" type="button" :aria-pressed="active === tab.key" @click="emit('select', tab.key)">
        <AppIcon v-if="tab.icon" :name="tab.icon" />{{ tab.label }}
      </button>
    </template>
  </nav>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, type RouteLocationRaw } from 'vue-router'
import AppIcon from './AppIcon.vue'

type PageTab = {
  key: string
  label: string
  icon?: InstanceType<typeof AppIcon>['$props']['name']
  to?: RouteLocationRaw
}
const props = defineProps<{ label: string; tabs: readonly PageTab[]; active: string }>()
const emit = defineEmits<{ select: [key: string] }>()
const bar = ref<HTMLElement>()
const indicator = ref<{ width: number; left: number }>()
let resize: ResizeObserver | undefined

function positionTab() {
  const nav = bar.value
  const tab = nav?.querySelector<HTMLElement>('[aria-current="page"], [aria-pressed="true"]')
  if (!nav || !tab?.offsetWidth) {
    indicator.value = undefined
    return
  }
  const left = tab.offsetLeft
  const width = tab.offsetWidth
  indicator.value = { left, width }
  // Keep the active item visible on deep links and browser history changes.
  // Only the tab strip scrolls, so the reader's page position stays intact.
  if (left < nav.scrollLeft || left + width > nav.scrollLeft + nav.clientWidth) {
    nav.scrollLeft = left - (nav.clientWidth - width) / 2
  }
}

onMounted(() => {
  positionTab()
  if (!bar.value || typeof ResizeObserver === 'undefined') return
  resize = new ResizeObserver(positionTab)
  resize.observe(bar.value)
})
watch(() => [props.active, props.tabs], positionTab, { flush: 'post' })
onBeforeUnmount(() => resize?.disconnect())
</script>

<style scoped>
.page-tabs {
  position: relative;
  display: flex;
  gap: var(--sp-1);
  min-width: 0;
  max-width: 100%;
  padding: 5px;
  overflow-x: auto;
  overscroll-behavior-inline: contain;
  scrollbar-width: thin;
  scrollbar-color: var(--c-selected-line) transparent;
  border: 1px solid var(--glacier-line);
  border-radius: 15px;
  background: var(--glacier-card);
  box-shadow: var(--glacier-panel-shadow);
}
.page-tabs-marker {
  position: absolute;
  inset: 5px auto 5px 0;
  background: var(--glacier-wash);
  border-radius: var(--r-control);
  pointer-events: none;
}
.page-tab {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 1 0 max-content;
  gap: 7px;
  min-height: var(--h-control);
  padding: 6px 12px;
  color: var(--glacier-readable);
  background: transparent;
  border: 0;
  border-radius: var(--r-control);
  font: inherit;
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
}
.page-tab:is(:hover, :active) { scale: none; filter: none; color: var(--glacier-ink); }
.page-tab:hover { background: var(--glacier-page); }
.page-tab:is([aria-current], [aria-pressed="true"]) { color: var(--glacier-deep); background: transparent; }
.page-tabs:not(:has(.page-tabs-marker)) .page-tab:is([aria-current], [aria-pressed="true"]) { background: var(--glacier-wash); }
.page-tab:focus-visible { outline: 2px solid var(--glacier-deep); outline-offset: -2px; }
@media (prefers-reduced-motion: no-preference) {
  .page-tabs-marker { transition: transform 270ms var(--ease-spring), width var(--glacier-interaction); }
  .page-tab { transition: color var(--glacier-interaction), background-color var(--glacier-interaction); }
}
@media (max-width: 767px) {
  .page-tabs { scroll-snap-type: x proximity; }
  .page-tab {
    flex-basis: calc((100% - 4 * var(--sp-1)) / 5);
    scroll-snap-align: start;
    font-size: 13px;
    padding-inline: 4px;
  }
  .page-tab .app-icon { display: none; }
}
@media (max-width: 540px) {
  .page-tab { flex-basis: calc((100% - 2 * var(--sp-1)) / 3); }
}
@media (max-width: 330px) {
  .page-tab { flex-basis: calc((100% - var(--sp-1)) / 2); }
}
</style>
