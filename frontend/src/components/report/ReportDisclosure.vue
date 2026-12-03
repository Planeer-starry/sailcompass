<template>
  <div v-show="open" class="report-disclosure" :aria-hidden="!open" :inert="!open">
    <div class="disclosure-inner"><slot /></div>
  </div>
</template>

<script setup lang="ts">
defineProps<{ open: boolean }>()
</script>

<style scoped>
@media (prefers-reduced-motion: no-preference) {
  .report-disclosure[aria-hidden="false"] > .disclosure-inner {
    animation: reveal-content var(--motion-fast) both;
  }
}

@keyframes reveal-content {
  from { opacity: 0; transform: translateY(-3px); }
  to { opacity: 1; transform: none; }
}
</style>
