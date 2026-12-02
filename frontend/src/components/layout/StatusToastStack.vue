<template>
  <Teleport to="body">
    <div class="status-toasts" role="status" aria-live="polite" aria-relevant="additions">
      <TransitionGroup name="status-toast">
        <div v-for="item in statusNotices" :key="item.id" class="status-toast">
          <span class="toast-icon" aria-hidden="true"><AppIcon name="spark" /></span>
          <div class="toast-copy">
            <strong>{{ item.title }}</strong>
            <p>{{ item.description }}</p>
          </div>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import AppIcon from '@/components/common/AppIcon.vue'
import { statusNotices } from '@/composables/useStatusNotices'
</script>

<style scoped>
.status-toasts {
  position: fixed;
  z-index: 24;
  inset-block-start: calc(var(--topbar-h) + var(--sp-3) + env(safe-area-inset-top));
  inset-inline-end: max(var(--sp-4), env(safe-area-inset-right));
  display: grid;
  justify-items: end;
  gap: var(--sp-2);
  width: min(344px, calc(100% - 32px));
  pointer-events: none;
}

.status-toast {
  display: grid;
  width: 100%;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: var(--sp-3);
  padding: var(--sp-3);
  border: 1px solid #fff;
  border-inline-start: 3px solid #4590e0;
  border-radius: 17px;
  background: linear-gradient(128deg, #fcfdff, #edf6ff);
  box-shadow: 0 12px 32px #173e7430, 0 3px 8px #173e7412;
  color: var(--c-ink);
  transform-origin: top right;
}

.toast-icon {
  display: grid;
  width: 37px;
  aspect-ratio: 1;
  place-items: center;
  border-radius: 12px;
  background: linear-gradient(145deg, #ecf7ff, #c5e2ff);
  color: var(--c-primary);
}

.toast-copy { min-width: 0; overflow-wrap: anywhere; }
.toast-copy strong { display: block; font-weight: 720; }
.toast-copy p { margin: 1px 0 0; color: var(--c-ink-2); font-size: 13px; line-height: 1.5; }
.status-toast-enter-active { transition: opacity var(--motion-enter), transform var(--motion-enter); }
.status-toast-leave-active { transition: opacity var(--motion-exit), transform var(--motion-exit); }
.status-toast-move { transition: transform var(--motion-enter); }
.status-toast-enter-from { opacity: 0; transform: translate(12px, -8px) scale(.97); }
.status-toast-leave-to { opacity: 0; transform: translateY(-6px) scale(.98); }

@media (min-width: 1024px) {
  .status-toasts {
    inset-block-start: calc(var(--topbar-h) + 36px);
    inset-inline-end: max(calc((100vw - 1700px) / 2 + var(--workspace-gutter)), calc(clamp(44px, 7vw, 120px) / 2 + var(--workspace-gutter)));
  }
}

@media (prefers-reduced-motion: reduce) {
  .status-toast-enter-from, .status-toast-leave-to { transform: none; }
}
</style>
