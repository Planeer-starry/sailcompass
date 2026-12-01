<template>
  <div class="shell">
    <SideNav />
    <div class="workspace">
      <TopBar />
      <main id="workspace-main" class="main">
        <router-view />
      </main>
    </div>
  </div>
  <MobileMenu @open-assistant="assistant?.open()" />
  <FloatingAssistant ref="assistant" />
</template>

<script setup lang="ts">
import { ref } from 'vue'
import FloatingAssistant from '@/components/layout/FloatingAssistant.vue'
import TopBar from '@/components/layout/TopBar.vue'
import SideNav from '@/components/layout/SideNav.vue'
import MobileMenu from '@/components/layout/MobileMenu.vue'

const assistant = ref<InstanceType<typeof FloatingAssistant> | null>(null)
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
