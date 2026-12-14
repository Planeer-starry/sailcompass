<template>
  <div class="shell" :class="{ 'shell--report': reportDetail, 'shell--landing': landing }"
    :data-home-intro="introPhase" :data-account-open="accountDrawerOpen || undefined">
    <SideNav v-if="!landing" />
    <div class="workspace">
      <TopBar :user="session.user" :account-policy="session.status !== 'unavailable'" :live-ai="session.hasLiveAI"
        :registration-enabled="session.canRegister" :landing="landing" />
      <main id="workspace-main" class="main" v-on="reportDetail ? {} : scrollListeners">
        <div class="page-surface">
          <router-view :key="sessionScope" v-slot="{ Component }">
            <Transition name="page" appear :css="!routeTransitionActive && !instantRouteChange" @before-leave="deactivateLeavingPage" @leave-cancelled="reactivatePage">
              <component :is="Component" class="workspace-page" />
            </Transition>
          </router-view>
        </div>
      </main>
    </div>
  </div>
  <MobileMenu @open-assistant="assistant?.open()" />
  <FloatingAssistant :key="sessionScope" ref="assistant" :workspace="!landing" />
  <AccountDrawer v-model="accountDrawerOpen" />
  <StatusToastStack />
  <Toast />
  <HotkeyHelp :show-launcher="false" />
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
import { instantRouteChange, reportHeadingPreview, routeTransitionActive } from '@/router/routeTransitions'
import { rememberWorkspacePage } from '@/router/loginDestination'

const router = useRouter()
installGlobalHotkeys(router)

const assistant = ref<InstanceType<typeof FloatingAssistant> | null>(null)
const session = useSessionStore()
const sessionScope = ref(0)
const accountDrawerOpen = ref(false)
const route = useRoute()
const landing = computed(() => route.name === 'Home' || route.name === 'UserHome')
const reportDetail = computed(() => route.name === 'Report' || route.name === 'ReportSection')
const { onWheel, stop: stopScroll } = useSmoothPageScroll()
const scrollListeners = { wheel: onWheel }
provide(accountDrawerKey, accountDrawerOpen)
// Redirect legacy #/ links before commit. A second replace after committing the
// landing page would cancel the return animation before it can reveal the page.
const removeHomeRedirect = router.beforeEach(to => {
  if (to.name === 'Home' && session.user) return { name: 'UserHome', hash: to.hash, query: to.query }
})
onBeforeUnmount(removeHomeRedirect)
watch(() => route.fullPath, () => {
  stopScroll()
  accountDrawerOpen.value = false
  if (session.user) rememberWorkspacePage(session.user.id, route)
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
// A cold load can finish routing before the session request settles.
void session.restore().then(async () => {
  await router.isReady()
  if (!session.user) return
  if (route.name === 'Home') await router.replace({ name: 'UserHome', hash: route.hash, query: route.query })
  else rememberWorkspacePage(session.user.id, route)
})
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
  background: var(--surface-workspace);
}

.main {
  --main-top-padding: var(--sp-6);
  flex: 1 0 auto;
  position: relative;
  padding: var(--main-top-padding) var(--workspace-gutter) 40px;
}

.page-surface { position: relative; min-width: 0; }

.shell:not(.shell--landing) {
  --c-ink: var(--glacier-ink);
  --c-ink-2: var(--glacier-readable);
  --c-bg: var(--glacier-page);
  --c-card: var(--glacier-card);
  --c-line: var(--glacier-line);
  --c-sky: var(--glacier-wash);
  --c-selected: var(--glacier-wash);
  --surface-feature-card: var(--glacier-card);
  --surface-glass: var(--glacier-card);
  --surface-emblem: var(--glacier-wash);
  --surface-workspace: var(--glacier-page);
  --surface-action: var(--glacier-primary);
  --c-action-hover: var(--glacier-light);
  --bento-tint: var(--glacier-wash);
  --bento-border: 1px solid var(--glacier-line);
  --shadow-card: var(--glacier-panel-shadow);
  --r-card: 15px;
  --mobile-content-clearance: calc(90px + env(safe-area-inset-bottom));
}

.shell--report :deep(.topbar) {
  background-color: var(--c-sky);
  backdrop-filter: none;
}

.workspace-page.page-leave-active {
  position: absolute;
  inset: 0 0 auto;
  visibility: hidden;
  pointer-events: none;
}

@media (prefers-reduced-motion: no-preference) {
  /* Keep text at full contrast from the first frame, including on a cold load. */
  .page-enter-active:not(.home, .report) { animation: page-arrival 180ms var(--ease-arrive); }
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
  from { transform: translateY(4px); }
  to { transform: none; }
}

@keyframes home-departure {
  from { opacity: 1; transform: none; }
  to { opacity: 0; transform: translateY(-3px) scale(.99); }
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
    --workspace-edge: var(--c-edge);
    --rail-backdrop-width: calc(var(--sidebar-w) + var(--join-radius));
    max-width: 1700px;
    min-height: calc(100dvh - 2 * var(--frame-offset));
    margin: var(--frame-offset) auto;
    width: calc(100% - clamp(44px, 7vw, 120px));
    border: 1px solid var(--c-glow);
    border-radius: var(--frame-radius);
    background:
      var(--surface-rail-glow) left top / var(--rail-backdrop-width) 100% no-repeat,
      var(--surface-rail) left top / var(--rail-backdrop-width) 100% no-repeat,
      var(--c-mist);
    box-shadow: 0 22px 60px rgb(90 167 214 / 16%);
  }

  .workspace {
    border-radius: var(--join-radius) calc(var(--frame-radius) - 1px) calc(var(--frame-radius) - 1px) var(--join-radius);
    background:
      linear-gradient(90deg, var(--workspace-edge), transparent 48px),
      var(--surface-workspace);
    box-shadow: -8px 0 20px rgb(90 167 214 / 12%), inset 1px 0 var(--c-white);
  }
}

@media (max-width: 767px) {
  .workspace { --workspace-gutter: var(--sp-4); }
  .main {
    --main-top-padding: var(--sp-4);
  }
}

.shell--landing {
  width: 100%;
  max-width: none;
  min-height: 100dvh;
  margin: 0;
  border: 0;
  border-radius: 0;
  background: var(--c-haze);
  box-shadow: none;
}
.shell--landing .workspace {
  --workspace-gutter: clamp(16px, 4vw, 54px);
  border-radius: 0;
  background: linear-gradient(180deg, var(--c-sky), var(--c-haze) 720px);
  box-shadow: none;
}
.shell--landing .main { --main-top-padding: clamp(24px, 4.2vw, 64px); }
.shell--landing .page-surface { max-width: 1200px; margin-inline: auto; }

@media (min-width: 1024px) {
  .shell:not(.shell--landing) {
    --workspace-edge: var(--glacier-page);
    background: var(--glacier-card);
    border-color: var(--glacier-line);
    border-radius: 19px;
    box-shadow: 0 6px 24px rgb(23 54 74 / 5%);
  }
  .shell:not(.shell--landing) .workspace {
    border-radius: 0 18px 18px 0;
    background: var(--glacier-page);
    box-shadow: none;
  }
}
</style>
