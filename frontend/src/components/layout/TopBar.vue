<template>
  <header class="topbar">
    <div class="brand">
      <span class="logo" aria-hidden="true">SC</span>
      <span class="brand-name">出海罗盘 SailCompass</span>
    </div>
    <ModeBadge />
  </header>
</template>

<script setup lang="ts">
import ModeBadge from './ModeBadge.vue'
</script>

<style scoped>
.topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-4);
  height: var(--h-control);
  padding: 0 var(--sp-4);
  background: var(--c-card);
  border-bottom: 1px solid var(--c-line);
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  min-width: 0;
}

.logo {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: var(--sp-8);
  height: var(--sp-8);
  border-radius: var(--r-control);
  background: var(--c-primary);
  color: var(--c-card);
  font-size: var(--fs-body);
  font-weight: 700;
}

.brand-name {
  font-size: var(--fs-section);
  font-weight: 600;
  color: var(--c-ink);
  white-space: nowrap;
}

@media (max-width: 767px) {
  /* 为移动端汉堡按钮（MobileMenu）留出位置。 */
  .topbar {
    padding-left: calc(var(--h-control) + var(--sp-2));
  }
}
</style>