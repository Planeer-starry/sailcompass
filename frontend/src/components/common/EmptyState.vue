<template>
  <section class="state state--empty" role="status">
    <p class="state-title">{{ title }}</p>
    <p v-if="desc" class="state-desc">{{ desc }}</p>
    <div v-if="$slots.default" class="state-actions"><slot /></div>
  </section>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ title: string; desc?: string }>(), { desc: '' })
</script>

<style scoped>
.state {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-6);
  border: 1px dashed var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  text-align: center;
}

.state-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-body);
  font-weight: 600;
}

.state-desc {
  margin: 0;
}

.state-actions {
  display: flex;
  justify-content: center;
  gap: var(--sp-2);
}
</style>