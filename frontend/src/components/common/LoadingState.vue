<template>
  <section class="state state--loading" role="status" aria-live="polite">
    <p class="state-title">{{ text }}</p>
  </section>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ text?: string }>(), { text: '加载中…' })
</script>

<style scoped>
.state {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-6);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  text-align: center;
}

.state-title {
  margin: 0;
}

.state-title::before {
  content: '○ ';
  color: var(--c-primary);
}
</style>