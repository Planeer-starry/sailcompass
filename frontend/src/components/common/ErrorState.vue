<template>
  <section class="state state--error" role="alert">
    <p class="state-title">{{ message }}</p>
    <button type="button" class="action-button state-retry" @click="emit('retry')"><AppIcon name="refresh" /> {{ retryLabel }}</button>
  </section>
</template>

<script setup lang="ts">
import AppIcon from './AppIcon.vue'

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
}
</style>
