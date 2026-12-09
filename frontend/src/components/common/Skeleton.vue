<template>
  <div class="skeleton" aria-hidden="true" :data-skeleton="''">
    <span
      v-for="index in count"
      :key="index"
      class="skeleton-block"
      :style="{ width, height, borderRadius: rounded }"
    ></span>
  </div>
</template>

<script setup lang="ts">
/**
 * 骨架屏基础块：纯 CSS 渐变 shimmer（无 JS 动画，prefers-reduced-motion 时静止）。
 * 所有块同一动画步调（无依次入场 delay），数据到达后由调用方直接切换为真实内容。
 */
withDefaults(defineProps<{
  /** 块宽度（CSS 值，如 '100%' / '64px'），默认撑满容器 */
  width?: string
  /** 块高度（CSS 值，默认 14px 文本行高量级） */
  height?: string
  /** 渲染块数量 */
  count?: number
  /** 圆角（CSS 值） */
  rounded?: string
}>(), {
  width: '100%',
  height: '14px',
  count: 1,
  rounded: '8px',
})
</script>

<style scoped>
.skeleton {
  display: grid;
  gap: var(--sp-2);
  min-width: 0;
}

.skeleton-block {
  display: block;
  background: linear-gradient(90deg, var(--c-skeleton) 25%, var(--c-skeleton-sheen) 50%, var(--c-skeleton) 75%);
  background-size: 200% 100%;
  background-position: 200% 0;
}

@media (prefers-reduced-motion: no-preference) {
  .skeleton-block { animation: skeleton-shimmer 1.4s linear infinite; }
}

@media (prefers-reduced-motion: reduce) {
  .skeleton-block { background-position: 50% 0; }
}

@keyframes skeleton-shimmer {
  from { background-position: 200% 0; }
  to { background-position: -200% 0; }
}
</style>