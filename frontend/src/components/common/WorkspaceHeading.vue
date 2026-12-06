<template>
  <div class="workspace-intro">
    <span class="workspace-emblem"><AppIcon :name="workspaceIcons[feature]" /></span>
    <div class="workspace-heading">
      <slot name="kicker" />
      <h1>{{ title }}</h1>
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
import { workspaceIcons } from '@/data/workspaceIcons'
import AppIcon from './AppIcon.vue'

defineProps<{ feature: keyof typeof workspaceIcons; title: string }>()
</script>
