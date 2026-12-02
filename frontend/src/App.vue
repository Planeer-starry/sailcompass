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
}

.main {
  max-width: 1640px;
  margin-inline: auto;
  padding: clamp(20px, 2.5vw, 38px) clamp(20px, 3vw, 48px) 40px;
}

.main > :deep(*) {
  margin-inline: auto;
}

@media (max-width: 1023px) {
  .main {
    padding-bottom: calc(88px + env(safe-area-inset-bottom));
  }
}

@media (max-width: 767px) {
  .main {
    padding-inline: var(--sp-4);
  }
}
</style>
