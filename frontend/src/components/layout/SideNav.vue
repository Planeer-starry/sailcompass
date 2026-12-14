<template>
  <nav ref="rail" class="sidenav" aria-label="主导航" :data-highlight-ready="highlight ? '' : undefined">
    <Transition name="rail-highlight">
      <span v-if="highlight" class="rail-highlight" aria-hidden="true"
        :style="{
          '--rail-highlight-x': `${highlight.left}px`,
          '--rail-highlight-y': `${highlight.top}px`,
          inlineSize: `${highlight.width}px`,
          blockSize: `${highlight.height}px`,
        }"
      ></span>
    </Transition>
    <RouterLink class="rail-brand nav-underlined" :to="homeLink.to" aria-label="SailCompass 返回首页">
      <BrandMark />
      <RevealText text="SailCompass" variant="wordmark" />
    </RouterLink>
    <ul class="nav-list">
      <li v-for="link in primaryLinks" :key="link.to" :class="{ 'portal-divider': link === aiWorkspaceLink }">
        <RouterLink
          class="nav-link nav-underlined"
          :data-rail-active="activePage === link.to ? '' : undefined" :aria-current="activePage === link.to ? 'page' : undefined"
          :to="link.to"
        >
          <AppIcon :name="link.icon" />
          <span class="nav-underline">{{ link.label }}</span>
        </RouterLink>
      </li>
    </ul>
    <details ref="toolsMenu" class="more-tools" :open="toolLinks.some((link) => link.to === activePage)" @toggle="measureHighlight">
      <summary class="nav-link nav-underlined" @click="nudgeToolsArrow">
        <AppIcon name="tools" />
        <span class="nav-underline">更多工具</span>
        <AppIcon class="summary-arrow" name="chevron" />
      </summary>
      <ul class="nav-list">
        <li v-for="link in toolLinks" :key="link.to">
          <RouterLink class="nav-link nav-underlined" :to="link.to" :data-rail-active="activePage === link.to ? '' : undefined" :aria-current="activePage === link.to ? 'page' : undefined">
            <AppIcon :name="link.icon" /><span class="nav-underline">{{ link.label }}</span>
          </RouterLink>
        </li>
      </ul>
    </details>
    <div class="rail-footer">
      <RouterLink class="plan-link nav-underlined" :to="plansLink.to" :data-rail-active="activePage === plansLink.to ? '' : undefined" :aria-current="activePage === plansLink.to ? 'page' : undefined">
        <AppIcon :name="plansLink.icon" /> <span class="nav-underline">{{ plansLink.label }}</span><AppIcon class="plan-arrow" name="chevron" />
      </RouterLink>
      <RouterLink class="nav-link settings-link nav-underlined" :to="settingsLink.to"
        :data-rail-active="activePage === settingsLink.to ? '' : undefined" :aria-current="activePage === settingsLink.to ? 'page' : undefined">
        <AppIcon :name="settingsLink.icon" />
        <span class="nav-underline">{{ settingsLink.label }}</span>
      </RouterLink>
    </div>
  </nav>
</template>

<script setup lang="ts">
import { computed, inject, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, routeLocationKey } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import BrandMark from '@/components/common/BrandMark.vue'
import RevealText from '@/components/common/RevealText.vue'
import { reportEntries, reportHubLinks } from '@/data/dashboard'
import { aiWorkspaceLink, homeLink, isReportDetail, navGroups, plansLink, settingsLink } from './navLinks'

const route = inject(routeLocationKey, null)
const primaryLinks = [homeLink, aiWorkspaceLink, reportEntries[0], ...reportHubLinks, reportEntries[4]]
const toolLinks = navGroups[1].links.filter((link) => link.to !== '/ask' && link.to !== '/compare')
const rail = ref<HTMLElement | null>(null)
const toolsMenu = ref<HTMLDetailsElement | null>(null)
const highlight = ref<{ top: number; left: number; width: number; height: number }>()
const activePage = computed(() => {
  const path = route?.path
  if (path === '/') return homeLink.to
  if (path?.startsWith('/projects/')) return reportEntries[0].to
  if (path?.startsWith('/sales-forecast/')) return '/sales-forecast'
  if (path?.startsWith('/settings/')) return settingsLink.to
  return [...primaryLinks, ...toolLinks, plansLink, settingsLink].find(({ to }) =>
    to === path || isReportDetail(to, path, route?.params.section),
  )?.to
})

function measureHighlight(): void {
  const nav = rail.value
  const link = nav?.querySelector<HTMLElement>('[data-rail-active]')
  if (!nav || !link?.offsetWidth) {
    highlight.value = undefined
    return
  }
  highlight.value = {
    top: link.offsetTop,
    left: link.offsetLeft,
    width: link.offsetWidth,
    height: link.offsetHeight,
  }
}

let arrowMotion: Animation | undefined
function nudgeToolsArrow(event: MouseEvent): void {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const arrow = (event.currentTarget as HTMLElement).querySelector('.summary-arrow')
  if (!arrow || typeof arrow.animate !== 'function') return
  const current = getComputedStyle(arrow).translate
  arrowMotion?.cancel()
  arrowMotion = arrow.animate([
    { translate: current === 'none' ? '0px' : current, easing: 'cubic-bezier(.2,.8,.3,1)' },
    { translate: '5px', offset: .27, easing: 'cubic-bezier(.22,.85,.34,1)' },
    { translate: '-.65px', offset: .78 },
    { translate: '0px' },
  ], { duration: 270 })
}

let resize: ResizeObserver | undefined
onMounted(() => {
  syncActiveLink()
  if (typeof ResizeObserver === 'undefined') return
  resize = new ResizeObserver(measureHighlight)
  if (rail.value) resize.observe(rail.value)
  if (toolsMenu.value) resize.observe(toolsMenu.value)
})
function syncActiveLink() {
  if (toolsMenu.value && toolLinks.some(link => link.to === activePage.value)) toolsMenu.value.open = true
  measureHighlight()
  const nav = rail.value
  const link = nav?.querySelector<HTMLElement>('[data-rail-active]')
  if (!nav || !link?.offsetWidth) return
  // Keep the active link in view without moving the page or a report panel.
  if (link.offsetTop < nav.scrollTop) nav.scrollTop = link.offsetTop
  else if (link.offsetTop + link.offsetHeight > nav.scrollTop + nav.clientHeight) {
    nav.scrollTop = link.offsetTop + link.offsetHeight - nav.clientHeight
  }
}
watch(activePage, syncActiveLink, { flush: 'post' })
onBeforeUnmount(() => {
  resize?.disconnect()
  arrowMotion?.cancel()
})
</script>

<style scoped>
.sidenav {
  display: none;
  --c-nav-text: #506a7b;
  --c-nav-ink: var(--glacier-ink);
  --c-nav-plan-wash: var(--glacier-wash);
  --c-nav-plan-hover: var(--glacier-line);
  --c-nav-plan-line: var(--glacier-line);
  --c-nav-divider: var(--glacier-line);
  --c-nav-hover-wash: var(--glacier-page);
  --c-nav-highlight: #def1fc;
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
    scrollbar-color: var(--c-nav-scrollbar) transparent;
    color: var(--c-nav-text);
    border-inline-end: 1px solid var(--glacier-line);
    background: var(--glacier-card);
    border-radius: 18px 0 0 18px;
  }
}

.rail-brand {
  --brand-mark-size: clamp(29px, 2.4vw, 34px);
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  min-height: max(44px, calc(var(--topbar-h) - var(--sp-4)));
  flex: none;
  margin-block: var(--sp-2) var(--sp-3);
  padding-inline: var(--sp-2);
  border-radius: 13px;
  color: var(--c-nav-text);
  font-size: clamp(13px, 1.25vw, 16px);
  line-height: 1.2;
  font-weight: 750;
  text-decoration: none;
  transition: background var(--motion-fast);
}

.rail-brand:hover, .rail-brand:focus-visible { background: var(--c-nav-hover-wash); }
.portal-divider { padding-bottom: var(--sp-1); border-bottom: 1px solid var(--c-nav-divider); }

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
  z-index: 1;
  display: flex;
  width: 100%;
  min-height: var(--h-control);
  align-items: center;
  gap: var(--sp-2);
  padding: 6px var(--sp-3);
  border-radius: 13px;
  color: var(--c-nav-text);
  font-size: 13px;
  line-height: 18px;
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
  transition: color var(--motion-fast), background var(--motion-fast);
}

.nav-link .app-icon,
.plan-link .app-icon {
  width: 18px;
  height: 18px;
}

.nav-link:hover {
  background: var(--c-nav-hover-wash);
  color: var(--c-nav-ink);
}

.nav-link[data-rail-active] {
  inline-size: 100%;
  background: transparent;
  color: #0b5178;
  font-weight: 700;
}
.nav-link[data-rail-active]::after {
  content: '';
  margin-inline-start: auto;
  inline-size: 6px;
  block-size: 6px;
  border-radius: 50%;
  background: #1a789d;
}
@media (min-width: 1024px) and (max-width: 1180px) {
  .nav-link { padding-inline: var(--sp-2); gap: 6px; }
  .rail-brand { padding-inline: 2px; }
}

.settings-link[data-rail-active] {
  inline-size: 100%;
  margin-inline-end: 0;
  border-radius: 13px;
}

.rail-highlight {
  position: absolute;
  z-index: 0;
  inset: 0 auto auto 0;
  border-radius: 13px;
  background: var(--c-nav-highlight);
  transform: translate3d(var(--rail-highlight-x), var(--rail-highlight-y), 0);
  pointer-events: none;
}


.more-tools { flex: none; border-top: 1px solid var(--c-nav-divider); padding-top: var(--sp-1); }
.more-tools summary { list-style: none; }
.more-tools summary::-webkit-details-marker { display: none; }
.summary-arrow { margin-left: auto; }
.more-tools[open] .summary-arrow { transform: rotate(90deg); }
.more-tools .nav-list { padding-inline-start: var(--sp-2); }

.rail-footer { flex: none; display: grid; gap: var(--sp-2); margin-top: auto; }
.plan-link { position: relative; z-index: 1; display: flex; align-items: center; gap: var(--sp-2); min-height: 54px; padding-inline: var(--sp-2); border: 1px solid var(--c-nav-plan-line); border-radius: 13px; background: var(--c-nav-plan-wash); color: var(--c-nav-ink); text-decoration: none; }
.plan-link span { font-weight: 700; }
.plan-arrow { margin-inline-start: auto; }
.plan-link:hover { background: var(--c-nav-plan-hover); }
.plan-link[data-rail-active] { border-color: transparent; background: transparent; color: var(--c-nav-ink); }
.sidenav:not([data-highlight-ready]) [data-rail-active] { background: var(--c-nav-highlight); }

.rail-brand:focus-visible,
.nav-link:focus-visible,
.plan-link:focus-visible {
  outline: 2px solid var(--c-nav-text);
  outline-offset: 2px;
}

:is(.nav-link, .plan-link)[data-rail-active]:focus-visible {
  outline-color: var(--c-primary);
  outline-offset: -3px;
}

@media (prefers-reduced-motion: no-preference) {
  .summary-arrow { transition: transform 210ms var(--ease-arrive) 72ms; }
  [data-rail-active] .nav-underline { animation: rail-label-enter 290ms var(--ease-spring); }

  .rail-highlight {
    transition: transform 350ms var(--ease-arrive), inline-size 260ms var(--ease-arrive),
      block-size 260ms var(--ease-arrive), border-radius 260ms var(--ease-arrive), opacity 150ms ease;
  }

  .rail-highlight-enter-from, .rail-highlight-leave-to { opacity: 0; }
}

@keyframes rail-label-enter {
  from { transform: translateX(-3px); }
  to { transform: none; }
}

</style>
