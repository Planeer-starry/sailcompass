<template>
  <RouterLink :to="to" class="generation-prompt bento-inset action-card">
    <span class="prompt-icon"><AppIcon name="spark" /></span>
    <span class="prompt-copy">
      <span>{{ message }}</span>
      <strong>{{ action }}</strong>
    </span>
    <AppIcon class="prompt-arrow" name="arrow" />
  </RouterLink>
</template>

<script setup lang="ts">
import { RouterLink, type RouteLocationRaw } from 'vue-router'
import AppIcon from './AppIcon.vue'

defineProps<{
  message: string
  action: string
  to: RouteLocationRaw
}>()
</script>

<style scoped>
.generation-prompt {
  --bento-surface: var(--bento-tint);
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--sp-2);
  width: 100%;
  min-height: var(--h-control);
  padding: var(--sp-2) var(--sp-3);
  color: var(--c-ink);
  font: inherit;
  line-height: 1.4;
  text-align: start;
  text-decoration: none;
  cursor: pointer;
}
.generation-prompt:hover { background: var(--c-selected); border-color: var(--c-selected-line); }
.generation-prompt:focus-visible { outline: 2px solid var(--c-primary); outline-offset: 2px; }
.prompt-copy { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px var(--sp-3); overflow-wrap: anywhere; }
.prompt-copy strong, .prompt-arrow, .prompt-icon { color: var(--c-primary); }
.prompt-icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 9px;
  background: var(--c-selected);
}
.prompt-icon .app-icon, .prompt-arrow { width: 16px; height: 16px; }
@media (prefers-reduced-motion: no-preference) {
  .prompt-arrow { transition: transform 200ms var(--ease-arrive); }
  .generation-prompt:is(:hover, :focus-visible) .prompt-arrow { transform: translateX(3px); }
}
</style>
