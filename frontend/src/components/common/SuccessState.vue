<template>
  <section class="state state--success" role="status">
    <p class="state-title">{{ text }}</p>
    <slot />
  </section>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ text?: string }>(), { text: '已完成' })
</script>

<style scoped>
.state {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-6);
  border: 1px solid var(--c-green);
  border-radius: var(--r-card);
  background: var(--c-green-bg);
  color: var(--c-green);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  text-align: center;
}

.state-title {
  margin: 0;
  font-weight: 600;
}
</style>