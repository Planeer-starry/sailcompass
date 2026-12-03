<template>
  <img class="brand-mark" :src="logo" width="34" height="34" alt="" />
</template>

<script setup lang="ts">
import logo from '@/assets/sailcompass-logo.png'
</script>

<style scoped>
.brand-mark {
  display: block;
  flex: none;
  inline-size: var(--brand-mark-size, 34px);
  block-size: var(--brand-mark-size, 34px);
  padding: 3px;
  border: 1px solid #cfe3e8;
  border-radius: 9px;
  background: #f1fbfa;
  object-fit: contain;
}

@media (prefers-reduced-motion: no-preference) {
  .brand-mark { animation: panel-arrival var(--motion-enter); }
}
</style>
