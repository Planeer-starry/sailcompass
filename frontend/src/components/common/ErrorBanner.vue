<template>
  <section class="error-banner" role="alert">
    <span class="banner-icon" aria-hidden="true"><AppIcon name="alert" /></span>
    <div class="banner-copy">
      <p class="banner-message">{{ message }}</p>
      <p v-if="code" class="banner-code">{{ code }}</p>
    </div>
    <button v-if="retry" type="button" class="banner-retry" @click="onRetry">
      <AppIcon name="refresh" /> 重试
    </button>
  </section>
</template>

<script setup lang="ts">
/**
 * 区域级错误横条：表格 / 列表 / 卡片等某个区域加载失败时使用，
 * 与页面级 ErrorState（整页失败）和操作级 Toast（提交失败）构成三层错误体系。
 */
import AppIcon from './AppIcon.vue'

const props = defineProps<{
  /** 后端错误码（可选，展示为次要标签便于报障） */
  code?: string
  /** 面向用户的错误消息 */
  message: string
  /** 提供后显示重试按钮 */
  retry?: () => void
}>()

// 无参调用重试回调，避免把 click 事件对象透传给页面侧的处理函数。
function onRetry(): void {
  props.retry?.()
}
</script>

<style scoped>
.error-banner {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  padding: var(--sp-3) var(--sp-4);
  border: 1px solid var(--c-red);
  border-radius: var(--r-card);
  background: var(--c-red-bg);
  color: var(--c-red);
}

.banner-icon { display: grid; flex: none; place-items: center; }

.banner-copy { display: grid; min-width: 0; gap: 2px; }
.banner-message { margin: 0; overflow-wrap: anywhere; font-weight: 650; }
.banner-code { margin: 0; font-family: ui-monospace, monospace; font-size: 12px; opacity: .78; }

.banner-retry {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: var(--sp-1);
  margin-inline-start: auto;
  min-height: var(--h-control);
  padding: 0 var(--sp-3);
  border: 1px solid var(--c-red);
  border-radius: var(--r-control);
  background: transparent;
  color: var(--c-red);
  font: inherit;
  font-weight: 650;
  cursor: pointer;
}
.banner-retry:hover { background: #ffffffb3; }
.banner-retry:focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>