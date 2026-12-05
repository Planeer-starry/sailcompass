<template>
  <span class="mode-indicator" :data-mode="demo ? 'demo' : 'real'" :data-compact="compact ? '' : undefined">
    <span class="mode-indicator-dot" aria-hidden="true"></span>
    <slot />
  </span>
</template>

<script setup lang="ts">
defineProps<{ demo: boolean; compact?: boolean }>()
</script>

<style scoped>
.mode-indicator {
  --mode-dot-color: var(--c-green);
  --mode-dot-halo: var(--c-green-bg);
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: var(--sp-1) var(--sp-3);
  border-radius: 999px;
  background: var(--c-selected);
  color: var(--c-primary);
  font-size: var(--fs-body);
  line-height: 1.2;
  white-space: nowrap;
}

.mode-indicator[data-mode="demo"] {
  --mode-dot-color: var(--c-yellow);
  --mode-dot-halo: var(--c-yellow-bg);
}

.mode-indicator-dot {
  flex: none;
  inline-size: 6px;
  block-size: 6px;
  border-radius: 50%;
  background-color: var(--mode-dot-color);
  box-shadow: 0 0 0 2px var(--mode-dot-halo);
}

.mode-indicator[data-compact] {
  padding: 2px var(--sp-2);
  font-size: 12px;
}

@media (prefers-reduced-motion: no-preference) {
  .mode-indicator-dot { transition: background-color var(--motion-fast), box-shadow var(--motion-fast); }
}
</style>
