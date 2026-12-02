<template>
  <div class="shell" :data-home-intro="introPhase">
    <SideNav :pull="pull ? pull.direction * pullProgress : 0" />
    <div class="workspace">
      <TopBar :user="session.user" :account-policy="session.status !== 'unavailable'" :live-ai="session.hasLiveAI" />
      <main id="workspace-main" ref="main" class="main" tabindex="-1">
        <div ref="surface" class="page-surface" :style="pullStyle"
          :data-page-pulling="pull && !switching ? '' : undefined" :data-page-switching="switching ? '' : undefined">
          <router-view :key="sessionScope" v-slot="{ Component }">
            <Transition name="page" :css="!switching" appear @before-leave="deactivateLeavingPage" @leave-cancelled="reactivatePage">
              <component :is="Component" class="workspace-page" />
            </Transition>
          </router-view>
        </div>
      </main>
    </div>
  </div>
  <MobileMenu @open-assistant="assistant?.open()" />
  <FloatingAssistant :key="sessionScope" ref="assistant" />
  <StatusToastStack />
  <Transition name="pull-hint">
    <div v-if="pull && pullProgress > 0" class="page-pull-hint" aria-hidden="true"
      :data-direction="pull.direction === 1 ? 'next' : 'previous'" :data-charged="pullProgress === 1">
      <span class="page-pull-icon"><AppIcon name="arrow" /></span>
      <span class="page-pull-copy">
        <small>{{ switching ? '正在切换' : pull.input === 'wheel' ? '继续滚动切换' : pullProgress === 1 ? '松手切换' : '继续拉动切换' }}</small>
        <strong>{{ pull.destination.label }}</strong>
        <span class="page-pull-meter"><span :style="{ transform: `scaleX(${pullProgress})` }"></span></span>
      </span>
    </div>
  </Transition>
  <div class="visually-hidden" role="status">{{ announcement }}</div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { SESSION_EXPIRED_EVENT } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import FloatingAssistant from '@/components/layout/FloatingAssistant.vue'
import TopBar from '@/components/layout/TopBar.vue'
import SideNav from '@/components/layout/SideNav.vue'
import StatusToastStack from '@/components/layout/StatusToastStack.vue'
import MobileMenu from '@/components/layout/MobileMenu.vue'
import { provideHomeIntro } from '@/composables/useHomeIntro'
import { usePagePull } from '@/composables/usePagePull'
import { usePrefillStore } from '@/stores/prefill'
import { useSessionStore } from '@/stores/session'
import { useTaskStore } from '@/stores/task'

const assistant = ref<InstanceType<typeof FloatingAssistant> | null>(null)
const session = useSessionStore()
const sessionScope = ref(0)
const tasks = useTaskStore()
const prefill = usePrefillStore()
const { phase: introPhase } = provideHomeIntro()
const main = ref<HTMLElement | null>(null)
const surface = ref<HTMLElement | null>(null)
const { pull, progress: pullProgress, pullStyle, switching, announcement, cancel: cancelPagePull } = usePagePull(main, surface)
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
  tasks.$reset()
  prefill.$reset()
  cancelPagePull()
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
.main:focus { outline: none; }

.page-pull-hint {
  position: fixed;
  z-index: 24;
  inset-inline-start: 50%;
  inset-block-end: 28px;
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  min-width: min(12rem, 85vw);
  max-width: 85vw;
  padding: 10px 15px 10px 10px;
  transform: translateX(-50%);
  border: var(--bento-border);
  border-radius: 17px;
  background: var(--surface-glass);
  box-shadow: var(--shadow-panel);
  color: var(--c-ink);
  pointer-events: none;
}

.page-pull-hint[data-direction="previous"] {
  inset-block: max(18px, env(safe-area-inset-top)) auto;
}

.page-pull-icon {
  display: grid;
  flex: 0 0 34px;
  place-items: center;
  width: 34px;
  aspect-ratio: 1;
  border-radius: 11px;
  background: var(--c-selected);
  color: var(--c-primary);
  font-size: 18px;
}

.page-pull-icon .app-icon { transform: rotate(90deg); }
.page-pull-hint[data-direction="previous"] .app-icon { transform: rotate(-90deg); }
.page-pull-hint[data-charged="true"] .page-pull-icon { background: var(--c-primary); color: #fff; }
.page-pull-copy { display: grid; flex: 1; line-height: 1.35; min-width: 0; }
.page-pull-copy small { color: var(--c-ink-2); }
.page-pull-copy strong { overflow-wrap: anywhere; }
.page-pull-meter { height: 3px; margin-top: 5px; overflow: hidden; border-radius: 10px; background: var(--c-line); }
.page-pull-meter > span { display: block; height: 100%; border-radius: inherit; background: var(--c-chart-line); transform-origin: left; }

.page-enter-active:not(.home) { animation: page-arrival var(--motion-enter); }

.workspace-page.page-leave-active {
  position: absolute;
  inset: 0 0 auto;
  visibility: hidden;
  pointer-events: none;
}

@media (prefers-reduced-motion: no-preference) {
  .page-surface {
    transform: var(--page-pull-transform, none);
    transform-origin: center var(--page-pull-origin, center);
    transition: transform 350ms var(--ease-spring);
  }

  .page-surface[data-page-pulling] { transition: transform 86ms var(--ease-arrive); }
  .page-surface[data-page-switching] { transition: none; }
  .page-pull-meter > span { transition: transform 100ms var(--ease-arrive); }
  .pull-hint-enter-active { transition: opacity 160ms var(--ease-arrive), translate 220ms var(--ease-arrive); }
  .pull-hint-leave-active { transition: opacity 140ms var(--ease-leave), translate 180ms var(--ease-leave); }
  .pull-hint-enter-from, .pull-hint-leave-to { opacity: 0; translate: 0 7px; }
  .page-pull-hint[data-direction="previous"]:is(.pull-hint-enter-from, .pull-hint-leave-to) { translate: 0 -7px; }

  .home.workspace-page.page-leave-active {
    visibility: visible;
    animation: home-departure 180ms var(--ease-leave) both;
    transform-origin: center top;
  }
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
  .page-pull-hint[data-direction="next"] { inset-block-end: calc(70px + env(safe-area-inset-bottom)); }
  .main {
    padding-bottom: var(--mobile-content-clearance);
  }
}

@media (min-width: 1024px) {
  .page-pull-hint { inset-inline-start: calc(50% + var(--sidebar-w) / 2); }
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
