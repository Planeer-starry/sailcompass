<template>
  <header class="workspace-header page-header">
    <WorkspaceHeading :feature="feature" :title="title">
      <template #kicker><slot name="kicker" /></template>
      <slot />
    </WorkspaceHeading>
    <div v-if="$slots.actions" class="page-actions"><slot name="actions" /></div>
  </header>
</template>

<script setup lang="ts">
import type { workspaceIcons } from '@/data/workspaceIcons'
import WorkspaceHeading from './WorkspaceHeading.vue'

defineProps<{ feature: keyof typeof workspaceIcons; title: string }>()
</script>

<style scoped>
.page-header {
  min-height: 104px;
  gap: var(--sp-3) var(--sp-6);
  padding: 18px var(--sp-6);
  background: var(--glacier-card);
  border: 1px solid var(--glacier-line);
  box-shadow: var(--glacier-panel-shadow);
  color: var(--glacier-ink);
}
.page-header :deep(.workspace-intro) { flex: 1 1 22rem; }
.page-header :deep(.workspace-emblem) {
  width: 48px;
  border: 0;
  border-radius: 14px;
  background: var(--glacier-wash);
  color: var(--glacier-deep);
}
.page-header :deep(.workspace-heading p) {
  font-size: 14px;
  line-height: 1.55;
  color: var(--glacier-readable);
}
.page-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--sp-2);
  max-width: 100%;
}
.page-actions:empty { display: none; }
.page-actions :slotted(.action-button) {
  min-height: var(--h-control);
  border-radius: var(--r-control);
  font-size: 14px;
}
@media (max-width: 767px) {
  .page-header { padding: var(--sp-4); min-height: 0; }
  .page-header :deep(.workspace-intro) { align-items: flex-start; }
  .page-header :deep(.workspace-emblem) { width: 40px; border-radius: 12px; }
  .page-actions { width: 100%; }
  .page-actions :slotted(.action-button) { flex: 1 1 auto; padding-inline: var(--sp-2); }
}
</style>
