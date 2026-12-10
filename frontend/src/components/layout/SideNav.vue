<template>
  <nav ref="rail" class="sidenav" aria-label="主导航" :data-highlight-ready="highlight ? '' : undefined">
    <Transition name="rail-highlight">
      <span v-if="highlight" class="rail-highlight" aria-hidden="true"
        :data-joined="highlight.joined"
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
      <span class="rail-brand-copy">
        <RevealText text="SailCompass" variant="wordmark" />
        <span class="rail-home-label"><AppIcon :name="homeLink.icon" /><span class="nav-underline">返回首页</span></span>
      </span>
    </RouterLink>
    <ul class="nav-list">
      <li v-for="link in primaryLinks" :key="link.to">
        <RouterLink
          class="nav-link nav-underlined"
          :data-rail-active="activePage === link.to ? '' : undefined"
          :to="link.to"
        >
          <AppIcon :name="link.icon" />
          <span class="nav-underline">{{ link.label }}</span>
        </RouterLink>
      </li>
    </ul>
    <details ref="toolsMenu" class="more-tools" :open="toolLinks.some((link) => link.to === route?.path)" @toggle="measureHighlight">
      <summary class="nav-link nav-underlined" @click="nudgeToolsArrow">
        <AppIcon name="tools" />
        <span class="nav-underline">更多工具</span>
        <AppIcon class="summary-arrow" name="chevron" />
      </summary>
      <ul class="nav-list">
        <li v-for="link in toolLinks" :key="link.to">
          <RouterLink class="nav-link nav-underlined" :to="link.to" :data-rail-active="activePage === link.to ? '' : undefined">
            <AppIcon :name="link.icon" /><span class="nav-underline">{{ link.label }}</span>
          </RouterLink>
        </li>
      </ul>
    </details>
    <div class="rail-footer">
      <RouterLink class="plan-link nav-underlined" :to="plansLink.to" :data-rail-active="activePage === plansLink.to ? '' : undefined">
        <AppIcon :name="plansLink.icon" /> <span class="nav-underline">{{ plansLink.label }}</span><AppIcon class="plan-arrow" name="chevron" />
      </RouterLink>
      <RouterLink class="nav-link settings-link nav-underlined" :to="settingsLink.to"
        :data-rail-active="activePage === settingsLink.to ? '' : undefined">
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
import { isReportDetail, navGroups, plansLink, settingsLink } from './navLinks'

const route = inject(routeLocationKey, null)
const homeLink = navGroups[0].links[0]
const primaryLinks = [reportEntries[0], ...reportHubLinks, reportEntries[4]]
const toolLinks = navGroups[1].links.filter((link) => link.to !== '/ask' && link.to !== '/compare')
const rail = ref<HTMLElement | null>(null)
const toolsMenu = ref<HTMLDetailsElement | null>(null)
const highlight = ref<{ top: number; left: number; width: number; height: number; joined: boolean }>()
const activePage = computed(() => {
  const path = route?.path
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
    joined: activePage.value !== settingsLink.to && activePage.value !== plansLink.to,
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
  measureHighlight()
  if (typeof ResizeObserver === 'undefined') return
  resize = new ResizeObserver(measureHighlight)
  if (rail.value) resize.observe(rail.value)
  if (toolsMenu.value) resize.observe(toolsMenu.value)
})
watch(activePage, measureHighlight, { flush: 'post' })
onBeforeUnmount(() => {
  resize?.disconnect()
  arrowMotion?.cancel()
})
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
    scrollbar-color: var(--c-nav-scrollbar) transparent;
    color: var(--c-nav-text);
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
.rail-brand-copy { display: grid; gap: var(--sp-1); }
.rail-home-label { display: flex; align-items: center; gap: var(--sp-1); font-size: 12px; font-weight: 600; }
.rail-home-label .app-icon { width: 14px; height: 14px; }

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
  inline-size: calc(100% + var(--sp-3));
  margin-inline-end: calc(-1 * var(--sp-3));
  border-radius: 13px 0 0 13px;
  background: transparent;
  color: var(--c-nav-ink);
  font-weight: 700;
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
  background: linear-gradient(90deg, var(--c-nav-highlight), var(--workspace-edge));
  transform: translate3d(var(--rail-highlight-x), var(--rail-highlight-y), 0);
  pointer-events: none;
}

.rail-highlight[data-joined="true"] { border-start-end-radius: 0; border-end-end-radius: 0; }

.rail-highlight::before,
.rail-highlight::after {
  position: absolute;
  inset-inline-end: 0;
  width: 8px;
  height: 8px;
  pointer-events: none;
  opacity: 0;
  content: '';
}

.rail-highlight[data-joined="true"]::before,
.rail-highlight[data-joined="true"]::after { opacity: 1; }

.rail-highlight::before {
  bottom: 100%;
  background: radial-gradient(circle at 0 0, transparent 7.5px, var(--workspace-edge) 8px);
}

.rail-highlight::after {
  top: 100%;
  background: radial-gradient(circle at 0 100%, transparent 7.5px, var(--workspace-edge) 8px);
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
.sidenav:not([data-highlight-ready]) [data-rail-active] { background: linear-gradient(90deg, var(--c-nav-highlight), var(--workspace-edge)); }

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

  .rail-highlight::before, .rail-highlight::after { transition: opacity 240ms var(--ease-arrive); }
  .rail-highlight-enter-from, .rail-highlight-leave-to { opacity: 0; }
}

@keyframes rail-label-enter {
  from { transform: translateX(-3px); }
  to { transform: none; }
}

</style>
