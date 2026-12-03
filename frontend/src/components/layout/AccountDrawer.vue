<template>
  <Teleport to="body">
    <Transition name="account-drawer" @enter="showDialog" @after-leave="restoreFocus">
      <dialog v-if="open" id="account-drawer" ref="drawer" class="account-drawer" aria-labelledby="account-drawer-title"
        @cancel.prevent="close" @click.self="close">
        <div class="drawer-sheet">
          <header class="drawer-head">
            <span class="workspace-emblem"><AppIcon :name="session.isAdmin ? 'shield' : 'user'" /></span>
            <h2 id="account-drawer-title">{{ session.user ? '我的账号' : '登录出海罗盘' }}</h2>
            <button type="button" class="action-button close-drawer" aria-label="关闭账号抽屉" autofocus @click="close">
              <AppIcon name="close" />
            </button>
          </header>
          <div class="drawer-body"><Account drawer @navigate="close" /></div>
        </div>
      </dialog>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { defineAsyncComponent, ref } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { useSessionStore } from '@/stores/session'

const Account = defineAsyncComponent({ loader: () => import('@/views/Account.vue'), loadingComponent: LoadingState })
const open = defineModel<boolean>({ required: true })
const session = useSessionStore()
const drawer = ref<HTMLDialogElement | null>(null)
useFocusTrap(drawer, open, close)
let returnFocus: HTMLElement | null = null

function showDialog(element: Element): void {
  const dialog = element as HTMLDialogElement
  if (!open.value || dialog.open) return
  returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
  dialog.showModal()
}

function close(): void { open.value = false }

function restoreFocus(element: Element): void {
  const dialog = element as HTMLDialogElement
  if (dialog.open) dialog.close()
  if (!open.value && returnFocus?.isConnected) returnFocus.focus({ preventScroll: true })
  returnFocus = null
}
</script>

<style scoped>
.account-drawer {
  --drawer-edge: 14px;
  position: fixed;
  inset: var(--drawer-edge) var(--drawer-edge) var(--drawer-edge) auto;
  width: min(460px, calc(100% - var(--drawer-edge) * 2));
  height: calc(100dvh - var(--drawer-edge) * 2);
  max-width: none;
  max-height: none;
  margin: 0;
  padding: 0;
  border: var(--bento-border);
  border-radius: 24px;
  background: linear-gradient(158deg, #f8fbff, #e9f3ff);
  color: var(--c-ink);
  box-shadow: var(--shadow-panel);
  overflow: hidden;
}
.account-drawer::backdrop { background: rgb(14 43 83 / 34%); }
.drawer-sheet { display: flex; flex-direction: column; height: 100%; }
.drawer-head { display: flex; align-items: center; gap: var(--sp-3); padding: var(--sp-4); border-bottom: 1px solid var(--c-line); }
.drawer-head h2 { flex: 1; margin: 0; font-size: var(--fs-section); overflow-wrap: anywhere; }
.close-drawer { flex: none; width: var(--h-control); padding: 0; }
.drawer-body { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain; padding: var(--sp-4); }
:global(body:has(.account-drawer[open])) { overflow: hidden; }
.account-drawer-leave-active { pointer-events: none; }
@media (max-width: 520px) {
  .account-drawer { --drawer-edge: 8px; }
  .drawer-head { padding-block-start: max(var(--sp-4), env(safe-area-inset-top)); }
  .drawer-body { padding-bottom: max(var(--sp-4), env(safe-area-inset-bottom)); }
}
@media (prefers-reduced-motion: no-preference) {
  .account-drawer-enter-active { transition: transform 350ms var(--ease-arrive), opacity 180ms var(--ease-arrive); }
  .account-drawer-leave-active { transition: transform 235ms var(--ease-leave), opacity 200ms var(--ease-leave); }
  .account-drawer-enter-active::backdrop, .account-drawer-leave-active::backdrop { transition: opacity 230ms var(--ease-arrive); }
  .account-drawer-enter-from, .account-drawer-leave-to { transform: translateX(calc(100% + var(--drawer-edge))); opacity: .35; }
  .account-drawer-enter-from::backdrop, .account-drawer-leave-to::backdrop { opacity: 0; }
}
</style>
