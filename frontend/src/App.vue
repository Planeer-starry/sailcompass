<template>
  <div class="shell">
    <SideNav />
    <div class="workspace">
      <TopBar :user="session.user" :account-policy="session.status !== 'unavailable'" :live-ai="session.hasLiveAI" />
      <main id="workspace-main" class="main">
        <router-view :key="sessionScope" />
      </main>
    </div>
  </div>
  <MobileMenu @open-assistant="assistant?.open()" />
  <FloatingAssistant :key="sessionScope" ref="assistant" />
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { SESSION_EXPIRED_EVENT } from '@/api/client'
import FloatingAssistant from '@/components/layout/FloatingAssistant.vue'
import TopBar from '@/components/layout/TopBar.vue'
import SideNav from '@/components/layout/SideNav.vue'
import MobileMenu from '@/components/layout/MobileMenu.vue'
import { usePrefillStore } from '@/stores/prefill'
import { useSessionStore } from '@/stores/session'
import { useTaskStore } from '@/stores/task'

const assistant = ref<InstanceType<typeof FloatingAssistant> | null>(null)
const session = useSessionStore()
const sessionScope = ref(0)
const tasks = useTaskStore()
const prefill = usePrefillStore()
function invalidateSession(): void {
  session.clearSession(true)
}
window.addEventListener(SESSION_EXPIRED_EVENT, invalidateSession)
onBeforeUnmount(() => window.removeEventListener(SESSION_EXPIRED_EVENT, invalidateSession))

watch(() => session.user?.id, (value, previous) => {
  if (value === previous) return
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
  flex: 1 1 auto;
  min-width: 0;
  position: relative;
  border-radius: 24px;
  background: linear-gradient(145deg, #f2f8ff, #e9f3ff 68%);
}

.main {
  max-width: 1640px;
  margin-inline: auto;
  padding: var(--sp-6) var(--workspace-gutter) 40px;
}

.main > :deep(*) {
  margin-inline: auto;
}

@media (max-width: 1023px) {
  .workspace { border-radius: 0; }
  .main {
    padding-bottom: calc(88px + env(safe-area-inset-bottom));
  }
}

@media (min-width: 1024px) {
  .shell {
    max-width: 1700px;
    min-height: calc(100dvh - 48px);
    margin: 24px auto;
    width: calc(100% - clamp(44px, 7vw, 120px));
    border: 1px solid #f3faff;
    border-radius: 27px;
    background: #d3e7fc;
    box-shadow: 0 22px 60px rgb(38 92 159 / 12%);
  }
}

@media (max-width: 767px) {
  .workspace { --workspace-gutter: var(--sp-4); }
  .main {
    padding-top: var(--sp-4);
  }
}
</style>
