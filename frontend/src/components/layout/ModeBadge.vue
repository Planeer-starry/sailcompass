<template>
  <ModeIndicator class="mode-badge" :demo="isDemo">{{ label }}</ModeIndicator>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getHealth } from '@/api/endpoints/health'
import ModeIndicator from '@/components/common/ModeIndicator.vue'

// 加载中/请求失败时默认按演示模式呈现，不阻断界面。
const props = defineProps<{ accountPolicy?: boolean; liveAi?: boolean }>()
const legacyDemo = ref(true)
const isDemo = computed(() => props.accountPolicy ? !props.liveAi : legacyDemo.value)

const label = computed(() => (isDemo.value ? '演示模式' : '真实模型'))

watch(() => props.accountPolicy, async (active, _, onCleanup) => {
  if (active) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  try {
    const health = await getHealth(request.signal)
    if (!request.signal.aborted) legacyDemo.value = health.mode.demo
  } catch {
    if (!request.signal.aborted) legacyDemo.value = true
  }
}, { immediate: true })
</script>
