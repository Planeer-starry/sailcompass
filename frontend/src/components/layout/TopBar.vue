<template>
  <header class="topbar">
    <a class="brand" href="#/">
      <span class="logo"><AppIcon name="compass" /></span>
      <span class="brand-name">出海罗盘 <span class="brand-en">SailCompass</span></span>
    </a>
    <ModeBadge class="mode" />
  </header>
</template>

<script setup lang="ts">
import AppIcon from '@/components/common/AppIcon.vue'
import ModeBadge from './ModeBadge.vue'
</script>

<style scoped>
.topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  height: var(--topbar-h);
  padding: 0 clamp(20px, 3vw, 48px);
  background: rgb(255 255 255 / 94%);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--c-line);
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-2);
  min-height: var(--h-control);
  min-width: 0;
  color: var(--c-ink);
  text-decoration: none;
  border-radius: var(--r-control);
}

.brand:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.logo {
  display: grid;
  flex: none;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: var(--r-control);
  background: linear-gradient(145deg, #6579fb, #3c4cd2);
  color: var(--c-card);
  font-size: 19px;
}

@media (min-width: 1024px) {
  .logo { display: none; }
}

.brand-name {
  font-size: 16px;
  font-weight: 700;
  white-space: nowrap;
}

.brand-en {
  margin-left: var(--sp-1);
  color: var(--c-ink-2);
  font-size: 13px;
  font-weight: 600;
}

.mode {
  flex: none;
  margin-left: auto;
}

@media (max-width: 767px) {
  .topbar {
    gap: var(--sp-2);
    padding: 0 var(--sp-4);
  }

  .brand-en {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
}
</style>
