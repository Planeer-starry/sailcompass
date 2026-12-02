<template>
  <nav class="sidenav" aria-label="主导航">
    <a class="rail-brand" href="#/" aria-label="出海罗盘首页"><AppIcon name="compass" /></a>
    <ul class="nav-list">
      <li v-for="link in primaryLinks" :key="link.to">
        <RouterLink
          class="nav-link"
          :class="{ 'nav-link--active': isReportDetail(link.to, route?.path) }"
          :to="link.to"
        >
          <AppIcon :name="link.icon" />
          <span>{{ link.label }}</span>
        </RouterLink>
      </li>
    </ul>
    <RouterLink class="nav-link settings-link" :to="settingsLink.to">
      <AppIcon :name="settingsLink.icon" />
      <span>{{ settingsLink.label }}</span>
    </RouterLink>
  </nav>
</template>

<script setup lang="ts">
import { inject } from 'vue'
import { RouterLink, routeLocationKey } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import { isReportDetail, navGroups, settingsLink } from './navLinks'

const route = inject(routeLocationKey, null)
const primaryLinks = [...navGroups[0].links, ...navGroups[1].links.filter((link) => link.to !== '/ask')]
</script>

<style scoped>
.sidenav {
  display: none;
}

@media (min-width: 1024px) {
  .sidenav {
    position: sticky;
    top: 0;
    z-index: 23;
    display: flex;
    flex: 0 0 var(--sidebar-w);
    flex-direction: column;
    align-self: flex-start;
    align-items: center;
    gap: 24px;
    height: 100dvh;
    overflow-y: auto;
    padding: 17px 7px 13px;
    background: var(--c-rail);
    color: var(--c-night-muted);
  }
}

.rail-brand {
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  flex: none;
  border: 1px solid var(--c-night-line);
  border-radius: 15px;
  background: var(--c-night-lift);
  color: var(--c-brass);
  font-size: 24px;
}

.nav-list {
  list-style: none;
  padding: 0;
  margin: 0;
}

.nav-list {
  display: grid;
  flex: none;
  align-content: start;
  gap: 5px;
  width: 100%;
}

.nav-link {
  position: relative;
  display: grid;
  width: 100%;
  min-height: 59px;
  place-content: center;
  place-items: center;
  gap: 2px;
  padding: 6px 2px;
  border-radius: 12px;
  color: var(--c-night-muted);
  font-size: 11px;
  line-height: 16px;
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
  transition: color var(--motion-fast), background var(--motion-fast);
}

.nav-link .app-icon {
  width: 21px;
  height: 21px;
}

.nav-link:hover {
  background: color-mix(in srgb, var(--c-night-lift) 55%, var(--c-rail));
  color: var(--c-card);
}

.nav-link.router-link-active,
.nav-link--active {
  background: var(--c-night-lift);
  color: var(--c-card);
}

.nav-link.router-link-active::before,
.nav-link--active::before {
  position: absolute;
  inset-block: 13px;
  left: 0;
  width: 3px;
  border-radius: 3px;
  background: var(--c-brass);
  content: '';
}

.settings-link {
  flex: none;
  margin-top: auto;
}

.rail-brand:focus-visible,
.nav-link:focus-visible {
  outline: 2px solid var(--c-brass-hover);
  outline-offset: 2px;
}

</style>
