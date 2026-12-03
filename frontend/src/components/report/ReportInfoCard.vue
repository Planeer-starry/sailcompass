<template>
  <section class="info-card bento-card" :aria-labelledby="titleId">
    <header class="info-heading" @click="emit('header-click')">
      <span class="info-icon"><AppIcon :name="icon" /></span>
      <div class="info-title">
        <h2 :id="titleId">{{ title }}</h2>
        <slot name="subtitle" />
      </div>
      <slot name="action" />
    </header>
    <slot />
  </section>
</template>

<script setup lang="ts">
import { useId } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'

defineProps<{ title: string; icon: 'box' | 'book' }>()
const emit = defineEmits<{ 'header-click': [] }>()
const titleId = useId()
</script>

<style scoped>
.info-card { min-width: 0; padding: var(--bento-padding); }
.info-heading { position: relative; display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-3); }
.info-icon {
  display: grid;
  flex: 0 0 40px;
  place-items: center;
  height: 40px;
  border-radius: 12px;
  background: var(--c-selected);
  color: var(--c-primary);
  font-size: 19px;
}
.info-title { flex: 1 1 8rem; min-width: 0; }
.info-title h2 { margin: 0; color: var(--c-ink); font-size: var(--fs-section-m); line-height: var(--lh-section-m); }
</style>
