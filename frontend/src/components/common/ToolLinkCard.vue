<template>
  <RouterLink :to="to" class="tool-link-card bento-card action-card" :class="{ 'tool-link-card--compact': compact }">
    <span class="workspace-emblem"><AppIcon :name="icon" /></span>
    <span class="card-copy"><strong>{{ title }}</strong><span>{{ description }}</span></span>
    <span class="tool-arrow">{{ actionLabel }} <AppIcon name="arrow" /></span>
  </RouterLink>
</template>

<script setup lang="ts">
import { RouterLink, type RouteLocationRaw } from 'vue-router'
import AppIcon from './AppIcon.vue'

withDefaults(defineProps<{
  to: RouteLocationRaw
  icon: InstanceType<typeof AppIcon>['$props']['name']
  title: string
  description: string
  compact?: boolean
  actionLabel?: string
}>(), { actionLabel: '打开' })

</script>

<style scoped>
.tool-link-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  grid-template-areas: "icon arrow" "copy copy";
  align-content: start;
  align-items: center;
  gap: var(--sp-3);
  height: 100%;
  padding: var(--bento-padding);
  border-radius: 14px;
  color: #172d3d;
  text-decoration: none;
  --bento-surface: var(--c-white);
}
.tool-link-card:hover { border-color: var(--c-selected-line); }
.tool-link-card .workspace-emblem { grid-area: icon; }
.card-copy { grid-area: copy; display: grid; gap: var(--sp-1); min-width: 0; overflow-wrap: anywhere; }
.card-copy strong { font-size: 1.05rem; line-height: 1.4; }
.card-copy > span { color: color-mix(in srgb, #647c8c 86%, #172d3d); }
.tool-arrow { grid-area: arrow; display: flex; align-items: center; gap: var(--sp-1); color: var(--c-primary); font-weight: 650; }
.tool-arrow .app-icon { color: #358fbf; transition: translate var(--motion-fast); }
.tool-link-card:hover .tool-arrow .app-icon { translate: 3px 0; }
.tool-link-card--compact { grid-template-columns: auto minmax(0,1fr) auto; grid-template-areas: "icon copy arrow"; padding: var(--sp-3); }
.tool-link-card--compact .workspace-emblem { width: 38px; }
.tool-link-card:focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
