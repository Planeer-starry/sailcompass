<template>
  <div class="report-disclosure" :aria-hidden="!open" :inert="!open">
    <div class="disclosure-inner"><slot /></div>
  </div>
</template>

<script setup lang="ts">
defineProps<{ open: boolean }>()
</script>

<style scoped>
.report-disclosure {
  display: grid;
  grid-template-rows: 0fr;
  opacity: 0;
  visibility: hidden;
}

.report-disclosure[aria-hidden="false"] {
  grid-template-rows: 1fr;
  opacity: 1;
  visibility: visible;
}

.disclosure-inner { min-height: 0; overflow: clip; }

@media (prefers-reduced-motion: no-preference) {
  .report-disclosure {
    transition: grid-template-rows 255ms var(--ease-arrive),
      opacity 190ms var(--ease-arrive), visibility 0s 255ms;
  }
  .report-disclosure[aria-hidden="false"] { transition-delay: 0s; }
}
</style>
