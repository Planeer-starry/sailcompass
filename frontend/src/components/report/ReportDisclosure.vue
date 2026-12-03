<template>
  <div class="report-disclosure" :data-open="open" :aria-hidden="!open" :inert="!open">
    <div class="disclosure-inner"><slot /></div>
  </div>
</template>

<script setup lang="ts">
defineProps<{ open: boolean }>()
</script>

<style scoped>
.report-disclosure { display: grid; grid-template-rows: 0fr; }
.report-disclosure[data-open="true"] { grid-template-rows: 1fr; }
.disclosure-inner { min-height: 0; overflow: hidden; opacity: 0; }
.report-disclosure[data-open="true"] > .disclosure-inner { opacity: 1; }

@media (prefers-reduced-motion: no-preference) {
  .report-disclosure { transition: grid-template-rows 260ms var(--ease-arrive); }
  .disclosure-inner { transition: opacity 125ms var(--ease-arrive); }
  .report-disclosure[data-open="true"] > .disclosure-inner { transition-delay: 35ms; }
}
</style>
