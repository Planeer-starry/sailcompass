<template>
  <Teleport to="body">
    <div class="action-toasts" role="status" aria-live="polite" aria-relevant="additions">
      <TransitionGroup name="action-toast">
        <div v-for="item in toasts" :key="item.id" class="action-toast" :data-kind="item.kind">
          <span class="toast-icon" aria-hidden="true"><AppIcon :name="icons[item.kind]" /></span>
          <p class="toast-message">{{ item.message }}</p>
          <button type="button" class="toast-close" aria-label="关闭提示" @click="dismissToast(item.id)">
            <AppIcon name="close" />
          </button>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
/**
 * 操作级 Toast 渲染层：右下角堆叠，3 秒自动消失，可手动关闭。
 * 只负责渲染 useToast.ts 中的状态，页面不直接挂载本组件（App.vue 统一挂载一次）。
 */
import AppIcon from './AppIcon.vue'
import { dismissToast, toasts, type ToastKind } from '@/composables/useToast'

type IconName = InstanceType<typeof AppIcon>['$props'] extends { name: infer N } ? N : never
const icons: Record<ToastKind, IconName> = { error: 'alert', success: 'check', info: 'info' }
</script>

<style scoped>
.action-toasts {
  position: fixed;
  z-index: 30;
  /* 抬高到右下角「?」快捷键按钮上方，两者共存不重叠 */
  inset-block-end: calc(var(--sp-4) + var(--h-control) + var(--sp-3) + env(safe-area-inset-bottom));
  inset-inline-end: max(var(--sp-4), env(safe-area-inset-right));
  display: grid;
  justify-items: end;
  gap: var(--sp-2);
  width: min(344px, calc(100vw - 32px));
  pointer-events: none;
}

.action-toast {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--sp-2);
  width: 100%;
  padding: var(--sp-3);
  border: 1px solid #fff;
  border-inline-start: 3px solid var(--c-primary);
  border-radius: 17px;
  background: linear-gradient(128deg, #fcfdff, #edf6ff);
  box-shadow: 0 12px 32px #173e7430, 0 3px 8px #173e7412;
  color: var(--c-ink);
  pointer-events: auto;
  transform-origin: bottom right;
}

.action-toast[data-kind="error"] { border-inline-start-color: var(--c-red); }
.action-toast[data-kind="error"] .toast-icon { background: var(--c-red-bg); color: var(--c-red); }
.action-toast[data-kind="success"] { border-inline-start-color: var(--c-green); }
.action-toast[data-kind="success"] .toast-icon { background: var(--c-green-bg); color: var(--c-green); }
.action-toast[data-kind="info"] { border-inline-start-color: var(--c-primary); }

.toast-icon {
  display: grid;
  width: 37px;
  aspect-ratio: 1;
  place-items: center;
  border-radius: 12px;
  background: linear-gradient(145deg, #ecf7ff, #c5e2ff);
  color: var(--c-primary);
}

.toast-message { margin: 0; min-width: 0; overflow-wrap: anywhere; font-weight: 600; }

.toast-close {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  padding: 0;
  border: none;
  border-radius: 9px;
  background: transparent;
  color: var(--c-ink-2);
  cursor: pointer;
}
.toast-close:hover { background: #ffffffa6; color: var(--c-ink); }
.toast-close:focus-visible { outline: none; box-shadow: var(--focus-ring); }

.action-toast-enter-active { transition: opacity var(--motion-enter), transform var(--motion-enter); }
.action-toast-leave-active { transition: opacity var(--motion-exit), transform var(--motion-exit); }
.action-toast-move { transition: transform var(--motion-enter); }
.action-toast-enter-from { opacity: 0; transform: translateY(12px) scale(.97); }
.action-toast-leave-to { opacity: 0; transform: translateY(6px) scale(.98); }

@media (prefers-reduced-motion: reduce) {
  .action-toast-enter-from, .action-toast-leave-to { transform: none; }
}
</style>