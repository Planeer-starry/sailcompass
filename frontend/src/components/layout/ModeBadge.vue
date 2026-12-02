<template>
  <span class="mode-badge" :class="isDemo ? 'mode-badge--demo' : 'mode-badge--real'">{{ label }}</span>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getHealth } from '@/api/endpoints/health'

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

<style scoped>
.mode-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: var(--sp-1) var(--sp-3);
  border-radius: 999px;
  font-size: var(--fs-body);
  line-height: 1.2;
  white-space: nowrap;
}

.mode-badge::before {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
  content: '';
}

.mode-badge--demo {
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
}

.mode-badge--real {
  background: var(--c-green-bg);
  color: var(--c-green);
}
</style>
