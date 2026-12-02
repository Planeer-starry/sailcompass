<template>
  <nav class="sidenav" aria-label="主导航">
    <a class="rail-brand" href="#/" aria-label="出海罗盘首页"><AppIcon name="sail" /><RevealText text="SailCompass" variant="wordmark" /></a>
    <ul class="nav-list">
      <li v-for="link in primaryLinks" :key="link.to">
        <RouterLink
          class="nav-link nav-underlined"
          :class="{ 'nav-link--active': isReportDetail(link.to, route?.path, route?.params.section) }"
          :to="link.to"
        >
          <AppIcon :name="link.icon" />
          <span class="nav-underline">{{ link.label }}</span>
        </RouterLink>
      </li>
    </ul>
    <details class="more-tools" :open="toolLinks.some((link) => link.to === route?.path)">
      <summary class="nav-link nav-underlined"><AppIcon name="menu" /> <span class="nav-underline">更多工具</span> <AppIcon class="summary-arrow" name="chevron" /></summary>
      <ul class="nav-list">
        <li v-for="link in toolLinks" :key="link.to">
          <RouterLink class="nav-link nav-underlined" :to="link.to"><AppIcon :name="link.icon" /><span class="nav-underline">{{ link.label }}</span></RouterLink>
        </li>
      </ul>
    </details>
    <div class="rail-footer">
      <RouterLink class="plan-link nav-underlined" :to="plansLink.to"><AppIcon :name="plansLink.icon" /> <span class="nav-underline">{{ plansLink.label }}</span><AppIcon class="plan-arrow" name="chevron" /></RouterLink>
      <RouterLink class="nav-link settings-link nav-underlined" :to="settingsLink.to"
        :class="{ 'nav-link--active': route?.path.startsWith('/settings/') }">
        <AppIcon :name="settingsLink.icon" />
        <span class="nav-underline">{{ settingsLink.label }}</span>
      </RouterLink>
    </div>
  </nav>
</template>

<script setup lang="ts">
import { inject } from 'vue'
import { RouterLink, routeLocationKey } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import RevealText from '@/components/common/RevealText.vue'
import { reportEntries, reportHubLinks } from '@/data/dashboard'
import { isReportDetail, navGroups, plansLink, settingsLink } from './navLinks'

const route = inject(routeLocationKey, null)
const primaryLinks = [navGroups[0].links[0], reportEntries[0], ...reportHubLinks, reportEntries[4]]
const toolLinks = navGroups[1].links.filter((link) => link.to !== '/ask' && link.to !== '/compare')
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
    align-items: stretch;
    gap: var(--sp-2);
    height: calc(100dvh - 2 * var(--frame-offset));
    overflow-x: hidden;
    overflow-y: auto;
    padding: 0 var(--sp-3) var(--sp-4);
    scrollbar-width: thin;
    scrollbar-color: #a9cbe795 transparent;
    color: var(--c-night-muted);
  }
}

.rail-brand {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  min-height: var(--topbar-h);
  flex: none;
  margin-bottom: var(--sp-3);
  padding-inline: var(--sp-2);
  color: #fff;
  font-size: 16px;
  font-weight: 750;
  text-decoration: none;
}

.rail-brand .app-icon { font-size: 25px; }

@media (prefers-reduced-motion: no-preference) {
  .rail-brand > .app-icon { animation: panel-arrival var(--motion-enter); }
}

.nav-list {
  display: grid;
  flex: none;
  align-content: start;
  gap: var(--sp-1);
  width: 100%;
  padding: 0;
  margin: 0;
  list-style: none;
}

.nav-link {
  position: relative;
  display: flex;
  width: 100%;
  min-height: var(--h-control);
  align-items: center;
  gap: var(--sp-2);
  padding: 6px var(--sp-3);
  border-radius: 13px;
  color: #f2f7ff;
  font-size: 13px;
  line-height: 18px;
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
  transition: color var(--motion-fast), background var(--motion-fast);
}

.nav-link .app-icon {
  width: 17px;
  height: 17px;
}

.nav-link:hover {
  background: #14396850;
  color: #fff;
}

.nav-link:is(.router-link-active, .nav-link--active) {
  inline-size: calc(100% + var(--sp-3));
  margin-inline-end: calc(-1 * var(--sp-3));
  border-radius: 13px 0 0 13px;
  background: linear-gradient(90deg, #bde3ff, var(--workspace-edge));
  color: #143f79;
  font-weight: 700;
}

.settings-link:is(.router-link-active, .nav-link--active) {
  inline-size: 100%;
  margin-inline-end: 0;
  border-radius: 13px;
}

.nav-link:not(.settings-link):is(.router-link-active, .nav-link--active)::before,
.nav-link:not(.settings-link):is(.router-link-active, .nav-link--active)::after {
  position: absolute;
  inset-inline-end: 0;
  width: 8px;
  height: 8px;
  pointer-events: none;
  content: '';
}

.nav-link:not(.settings-link):is(.router-link-active, .nav-link--active)::before {
  bottom: 100%;
  background: radial-gradient(circle at 0 0, transparent 7.5px, var(--workspace-edge) 8px);
}

.nav-link:not(.settings-link):is(.router-link-active, .nav-link--active)::after {
  top: 100%;
  background: radial-gradient(circle at 0 100%, transparent 7.5px, var(--workspace-edge) 8px);
}

.more-tools { flex: none; border-top: 1px solid #91b9e55c; padding-top: var(--sp-1); }
.more-tools summary { list-style: none; }
.more-tools summary::-webkit-details-marker { display: none; }
.summary-arrow { margin-left: auto; }
.more-tools[open] .summary-arrow { transform: rotate(90deg); }
.more-tools .nav-list { padding-inline-start: var(--sp-2); }

.rail-footer { flex: none; display: grid; gap: var(--sp-2); margin-top: auto; }
.plan-link { display: flex; align-items: center; gap: var(--sp-2); min-height: 54px; padding-inline: var(--sp-2); border: 1px solid #9ec6f182; border-radius: 13px; background: #173d6d55; color: #fff; text-decoration: none; }
.plan-link span { font-weight: 700; }
.plan-arrow { margin-inline-start: auto; }
.plan-link .app-icon { color: #d3ecff; }
.plan-link:hover { background: #173d6dc4; }
.plan-link[aria-current="page"] { border-color: #b7dcff; background: #174374c7; }

.rail-brand:focus-visible,
.nav-link:focus-visible,
.plan-link:focus-visible {
  outline: 2px solid var(--c-brass-hover);
  outline-offset: 2px;
}

.nav-link:is(.router-link-active, .nav-link--active):focus-visible {
  outline-color: var(--c-primary);
  outline-offset: -3px;
}

</style>
