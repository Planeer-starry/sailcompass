<template>
  <div class="shell" :class="{ 'shell--report': reportDetail }"
    :data-home-intro="introPhase" :data-account-open="accountDrawerOpen || undefined">
    <SideNav />
    <div class="workspace">
      <TopBar :user="session.user" :account-policy="session.status !== 'unavailable'" :live-ai="session.hasLiveAI" />
      <main id="workspace-main" class="main" v-on="reportDetail ? {} : scrollListeners">
        <div class="page-surface">
          <router-view :key="sessionScope" v-slot="{ Component }">
            <Transition name="page" appear :css="!routeTransitionActive" @before-leave="deactivateLeavingPage" @leave-cancelled="reactivatePage">
              <component :is="Component" class="workspace-page" />
            </Transition>
          </router-view>
        </div>
      </main>
    </div>
  </div>
  <MobileMenu @open-assistant="assistant?.open()" />
  <FloatingAssistant :key="sessionScope" ref="assistant" />
  <AccountDrawer v-model="accountDrawerOpen" />
  <StatusToastStack />
  <Toast />
  <HotkeyHelp />
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { SESSION_EXPIRED_EVENT } from '@/api/client'
import FloatingAssistant from '@/components/layout/FloatingAssistant.vue'
import TopBar from '@/components/layout/TopBar.vue'
import SideNav from '@/components/layout/SideNav.vue'
import StatusToastStack from '@/components/layout/StatusToastStack.vue'
import MobileMenu from '@/components/layout/MobileMenu.vue'
import AccountDrawer from '@/components/layout/AccountDrawer.vue'
import Toast from '@/components/common/Toast.vue'
import HotkeyHelp from '@/components/common/HotkeyHelp.vue'
import { accountDrawerKey } from '@/composables/accountDrawer'
import { installGlobalHotkeys } from '@/composables/globalHotkeys'
import { useClickRipples } from '@/composables/useClickRipples'
import { provideHomeIntro } from '@/composables/useHomeIntro'
import { useSmoothPageScroll } from '@/composables/useSmoothPageScroll'
import { usePrefillStore } from '@/stores/prefill'
import { useSessionStore } from '@/stores/session'
import { useTaskStore } from '@/stores/task'
import { reportHeadingPreview, routeTransitionActive } from '@/router/routeTransitions'

installGlobalHotkeys(useRouter())

const assistant = ref<InstanceType<typeof FloatingAssistant> | null>(null)
const session = useSessionStore()
const sessionScope = ref(0)
const accountDrawerOpen = ref(false)
const route = useRoute()
const reportDetail = computed(() => route.name === 'Report' || route.name === 'ReportSection')
const { onWheel, stop: stopScroll } = useSmoothPageScroll()
const scrollListeners = { wheel: onWheel }
provide(accountDrawerKey, accountDrawerOpen)
watch(() => route.fullPath, () => {
  stopScroll()
  accountDrawerOpen.value = false
})
const tasks = useTaskStore()
const prefill = usePrefillStore()
const { phase: introPhase } = provideHomeIntro()
useClickRipples()
function deactivateLeavingPage(element: Element): void {
  element.setAttribute('inert', '')
}
function reactivatePage(element: Element): void {
  element.removeAttribute('inert')
}
function invalidateSession(): void {
  session.clearSession(true)
}
window.addEventListener(SESSION_EXPIRED_EVENT, invalidateSession)
onBeforeUnmount(() => window.removeEventListener(SESSION_EXPIRED_EVENT, invalidateSession))

watch(() => session.user?.id, (value, previous) => {
  if (value === previous) return
  reportHeadingPreview.value = undefined
  tasks.$reset()
  prefill.$reset()
  sessionScope.value += 1
})
void session.restore()
</script>

<style scoped>
.shell {
  display: flex;
  align-items: stretch;
  min-height: 100dvh;
}

.workspace {
  display: flex;
  flex-direction: column;
  flex: 1 1 auto;
  min-width: 0;
  position: relative;
  border-radius: 24px;
  background: linear-gradient(145deg, #f2f8ff, #e9f3ff 68%);
}

.main {
  --main-top-padding: var(--sp-6);
  flex: 1 0 auto;
  position: relative;
  padding: var(--main-top-padding) var(--workspace-gutter) 40px;
}

.page-surface { position: relative; min-width: 0; }

.page-enter-active:not(.home, .report) { animation: page-arrival var(--motion-enter); }

.shell--report :deep(.topbar) {
  background-color: #edf6ff;
  backdrop-filter: none;
}

.workspace-page.page-leave-active {
  position: absolute;
  inset: 0 0 auto;
  visibility: hidden;
  pointer-events: none;
}

@media (prefers-reduced-motion: no-preference) {
  .home.workspace-page.page-leave-active {
    visibility: visible;
    animation: home-departure 180ms var(--ease-leave) both;
    transform-origin: center top;
  }
}

@media (min-width: 1024px) and (prefers-reduced-motion: no-preference) {
  .shell:not(.shell--report) { transform-origin: left top; transition: transform 300ms var(--ease-arrive); }
  .shell:not(.shell--report)[data-account-open] { transform: translateX(-6px) scale(.992); }
}

@keyframes page-arrival {
  from { opacity: .72; }
  to { opacity: 1; }
}

@keyframes home-departure {
  from { opacity: 1; transform: none; }
  to { opacity: 0; transform: translateY(-3px) scale(.99); }
}

@media (prefers-reduced-motion: reduce) {
  .page-enter-active { animation: none; }
}

@media (max-width: 1023px) {
  .workspace { border-radius: 0; }
  .main {
    padding-bottom: var(--mobile-content-clearance);
  }
}

@media (min-width: 1024px) {
  .shell {
    --frame-offset: 24px;
    --frame-radius: 27px;
    --join-radius: 22px;
    --workspace-edge: #e7f2ff;
    --rail-backdrop-width: calc(var(--sidebar-w) + var(--join-radius));
    max-width: 1700px;
    min-height: calc(100dvh - 2 * var(--frame-offset));
    margin: var(--frame-offset) auto;
    width: calc(100% - clamp(44px, 7vw, 120px));
    border: 1px solid #f3faff;
    border-radius: var(--frame-radius);
    background:
      radial-gradient(ellipse at 45% 96%, #5188be, transparent 54%) left top / var(--rail-backdrop-width) 100% no-repeat,
      linear-gradient(158deg, #3077bc, #275784 560px, #2e6191) left top / var(--rail-backdrop-width) 100% no-repeat,
      #e9f3ff;
    box-shadow: 0 22px 60px rgb(38 92 159 / 12%);
  }

  .workspace {
    border-radius: var(--join-radius) calc(var(--frame-radius) - 1px) calc(var(--frame-radius) - 1px) var(--join-radius);
    background:
      linear-gradient(90deg, var(--workspace-edge), transparent 48px),
      linear-gradient(145deg, #f2f8ff, #e9f3ff 68%);
    box-shadow: -8px 0 20px rgb(22 54 99 / 13%), inset 1px 0 #fff9;
  }
}

@media (max-width: 767px) {
  .workspace { --workspace-gutter: var(--sp-4); }
  .main {
    --main-top-padding: var(--sp-4);
  }
}
</style>
