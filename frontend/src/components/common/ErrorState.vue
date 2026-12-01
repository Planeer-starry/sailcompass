<template>
  <section class="state state--error" role="alert">
    <p class="state-title">{{ message }}</p>
    <button type="button" class="state-retry" @click="emit('retry')">{{ retryLabel }}</button>
  </section>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ message: string; retryLabel?: string }>(), { retryLabel: '重试' })

const emit = defineEmits<{ (e: 'retry'): void }>()
</script>

<style scoped>
.state {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-6);
  border: 1px solid var(--c-red);
  border-radius: var(--r-card);
  background: var(--c-red-bg);
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  text-align: center;
}

.state-title {
  margin: 0;
}

.state-retry {
  align-self: center;
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  cursor: pointer;
}

.state-retry:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}
</style>