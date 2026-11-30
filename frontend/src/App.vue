<template>
  <TopBar />
  <div class="shell">
    <SideNav />
    <main class="main">
      <router-view />
    </main>
  </div>
  <MobileMenu />
</template>

<script setup lang="ts">
import TopBar from '@/components/layout/TopBar.vue'
import SideNav from '@/components/layout/SideNav.vue'
import MobileMenu from '@/components/layout/MobileMenu.vue'
</script>

<style scoped>
.shell {
  display: flex;
  align-items: stretch;
}

.main {
  flex: 1 1 auto;
  min-width: 0;
  padding: var(--sp-6);
}
</style>