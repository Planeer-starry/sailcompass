<template>
  <RouterLink v-slot="{ href, navigate, route }" :to="to" custom>
    <a :href="href" class="expandable-card bento-card action-card" :class="{ 'expandable-card--compact': compact }"
      :data-glacier-card="cardId" @click="onClick($event, route.fullPath); navigate($event)">
      <span class="workspace-emblem" data-glacier-part="icon"><AppIcon :name="icon" /></span>
      <span class="card-copy">
        <strong data-glacier-part="title">{{ title }}</strong>
        <span data-glacier-part="description">{{ description }}</span>
      </span>
      <span class="tool-arrow">{{ actionLabel }} <AppIcon name="arrow" /></span>
    </a>
  </RouterLink>
</template>

<script setup lang="ts">
import { RouterLink, type RouteLocationRaw } from 'vue-router'
import AppIcon from './AppIcon.vue'
import { beginToolCardPress } from '@/router/toolCardTransition'

withDefaults(defineProps<{
  cardId: string
  to: RouteLocationRaw
  icon: InstanceType<typeof AppIcon>['$props']['name']
  title: string
  description: string
  compact?: boolean
  actionLabel?: string
}>(), { actionLabel: '打开' })

function onClick(event: MouseEvent, target: string): void {
  if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
  if (event.currentTarget instanceof HTMLElement) beginToolCardPress(event.currentTarget, target)
}
</script>

<style scoped>
.expandable-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  grid-template-areas: "icon arrow" "copy copy";
  align-content: start;
  align-items: center;
  gap: var(--sp-3);
  height: 100%;
  padding: var(--bento-padding);
  border-radius: 14px;
  color: var(--glacier-card-ink);
  text-decoration: none;
  --bento-surface: var(--c-white);
}
.expandable-card:hover { border-color: var(--c-selected-line); }
.expandable-card .workspace-emblem { grid-area: icon; }
.card-copy { grid-area: copy; display: grid; gap: var(--sp-1); min-width: 0; overflow-wrap: anywhere; }
.card-copy strong { font-size: 1.05rem; line-height: 1.4; }
.card-copy > span { color: color-mix(in srgb, var(--glacier-card-secondary) 86%, var(--glacier-card-ink)); }
.tool-arrow { grid-area: arrow; display: flex; align-items: center; gap: var(--sp-1); color: var(--c-primary); font-weight: 650; }
.tool-arrow .app-icon { color: var(--glacier-card-deep); transition: translate var(--motion-fast); }
.expandable-card:hover .tool-arrow .app-icon { translate: 3px 0; }
.expandable-card--compact { grid-template-columns: auto minmax(0,1fr) auto; grid-template-areas: "icon copy arrow"; padding: var(--sp-3); }
.expandable-card--compact .workspace-emblem { width: 38px; }
.expandable-card:focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (prefers-reduced-motion: no-preference) {
  .expandable-card[data-glacier-pressed] {
    scale: .98;
    border-color: var(--glacier-card-light);
    filter: drop-shadow(0 4px 10px var(--glacier-card-halo));
    transition: scale 100ms var(--glacier-card-ease), border-color 100ms ease, filter 100ms ease;
  }
}
</style>
