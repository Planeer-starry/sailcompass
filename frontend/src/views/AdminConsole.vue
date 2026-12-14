<template>
  <section class="admin-page">
    <header class="workspace-header admin-header">
      <div class="workspace-intro">
        <span class="workspace-emblem" aria-hidden="true"><AppIcon name="shield" /></span>
        <div class="workspace-heading"><h1>后台管理</h1><p>查看任务与服务状态，管理账号、权益和模型。</p></div>
      </div>
      <RouterLink to="/settings" class="action-button admin-back" aria-label="返回设置"><AppIcon name="settings" /><span>返回设置</span></RouterLink>
    </header>

    <LoadingState v-if="session.status === 'idle' || session.status === 'checking'" text="正在确认管理权限…" />
    <ErrorState v-else-if="session.status === 'error' || session.status === 'unavailable'"
      message="暂时无法确认管理员身份。" @retry="session.restore()" />
    <EmptyState v-else-if="!session.isAdmin" title="此页面需要管理员权限">
      <RouterLink v-if="!session.user" :to="{ name: 'Account', query: { from: 'admin' } }" class="action-button">前往登录</RouterLink>
    </EmptyState>
    <ErrorState v-else-if="denied" :message="denied === 401 ? '登录状态已失效，请重新确认身份。' : '当前账号无权查看后台数据。'"
      retry-label="重新确认身份" @retry="recheckSession" />
    <template v-else>
      <nav class="admin-navigation bento-card" aria-label="后台管理导航">
        <button v-if="overflowing" type="button" class="tab-scroll tab-prev" aria-label="向左滚动后台导航"
          :disabled="atStart" @click="scrollTabs(-1)"><AppIcon name="chevron" /></button>
        <div ref="navigation" class="admin-tab-scroll" @scroll.passive="syncEdges">
          <div ref="track" class="admin-tab-track" :class="{ 'has-indicator': indicator, 'is-switching': animatingIndicator }">
            <span v-if="indicator" class="admin-tab-indicator" aria-hidden="true"
              :style="{ '--tab-x': indicator.left + 'px', '--tab-width': indicator.width + 'px' }" />
            <RouterLink v-for="entry in entries" :key="entry.id"
              :to="{ name: 'AdminConsole', query: entry.id === 'overview' ? {} : { section: entry.id } }"
              custom v-slot="{ href, navigate }">
              <a :href="href" :aria-current="active === entry.id ? 'page' : undefined" @click="navigate">
                <AppIcon :name="entry.icon" /><span>{{ entry.label }}</span>
              </a>
            </RouterLink>
          </div>
        </div>
        <button v-if="overflowing" type="button" class="tab-scroll tab-next" aria-label="向右滚动后台导航"
          :disabled="atEnd" @click="scrollTabs(1)"><AppIcon name="chevron" /></button>
      </nav>
      <Transition name="admin-tab-panel">
        <div :key="session.user?.id + '/' + active" class="admin-tab-content">
          <AdminUsagePanel v-if="active === 'usage'" />
          <AdminOverviewPanel v-else-if="active === 'overview'" @denied="denied = $event" />
          <AdminManualProcessing v-else-if="active === 'manual-processing'" />
          <AdminPanel v-else :key="initialQuery" :section="active" :initial-query="initialQuery" />
        </div>
      </Transition>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AdminPanel from '@/components/admin/AdminPanel.vue'
import AdminOverviewPanel from '@/components/admin/AdminOverviewPanel.vue'
import AdminManualProcessing from '@/components/admin/AdminManualProcessing.vue'
import AdminUsagePanel from '@/components/admin/AdminUsagePanel.vue'
import AppIcon from '@/components/common/AppIcon.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import { useSessionStore } from '@/stores/session'

const entries = [
  { id: 'overview', label: '运营概览', icon: 'bars' },
  { id: 'users', label: '账号管理', icon: 'user' },
  { id: 'memberships', label: '专业版权益', icon: 'star' },
  { id: 'models', label: '平台模型', icon: 'spark' },
  { id: 'usage', label: '模型用量与成本', icon: 'cost' },
  { id: 'audit', label: '审计日志', icon: 'report' },
  { id: 'manual-processing', label: '人工处理记录', icon: 'edit' },
] as const
const route = useRoute()
const session = useSessionStore()
const denied = ref<401 | 403>()
watch(() => session.user?.id, () => { denied.value = undefined })
async function recheckSession(): Promise<void> {
  await session.restore()
  denied.value = undefined
}
const active = computed(() => entries.find(({ id }) => id === route.query.section)?.id ?? 'overview')
const initialQuery = computed(() => typeof route.query.q === 'string' ? route.query.q.slice(0, 100) : '')
const navigation = ref<HTMLElement>()
const track = ref<HTMLElement>()
const indicator = ref<{ left: number; width: number }>()
const animatingIndicator = ref(false)
const overflowing = ref(false)
const atStart = ref(true)
const atEnd = ref(false)

function syncEdges(): void {
  const nav = navigation.value
  if (!nav) return
  atStart.value = nav.scrollLeft <= 1
  atEnd.value = nav.scrollLeft + nav.clientWidth >= nav.scrollWidth - 1
}

function scrollTabs(direction: -1 | 1): void {
  const nav = navigation.value
  if (!nav) return
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const first = track.value?.querySelector('a')
  const second = first?.nextElementSibling
  const pairWidth = first && second ? 2 * (second.getBoundingClientRect().left - first.getBoundingClientRect().left) : 0
  const distance = nav.clientWidth <= 475 && pairWidth > 0 ? pairWidth : nav.clientWidth * .8
  nav.scrollBy({ left: direction * distance, behavior: reduced ? 'instant' : 'smooth' })
}

function syncIndicator(animate = false): void {
  const nav = navigation.value
  const tabs = track.value
  const link = tabs?.querySelector<HTMLAnchorElement>('[aria-current=page]')
  if (!nav || !tabs || !link) return
  overflowing.value = tabs.scrollWidth > (nav.parentElement?.clientWidth ?? nav.clientWidth) + 1
  syncEdges()
  animatingIndicator.value = animate && Boolean(indicator.value)
  // Flex distributes fractional pixels; offsetLeft rounds them and shifts the active underline.
  const rect = link.getBoundingClientRect()
  const left = rect.left - tabs.getBoundingClientRect().left
  const width = rect.width
  indicator.value = { left, width }
  // Narrow screens fit exactly two entries. Keep the pair together when resizing or
  // opening a deep link; revealing only the active tab leaves half-labels on both sides.
  let next = nav.scrollLeft
  if (nav.clientWidth <= 475) {
    const links = Array.from(tabs.querySelectorAll('a'))
    const pairStart = links[Math.floor(links.indexOf(link) / 2) * 2]
    if (pairStart && links[0]) next = pairStart.getBoundingClientRect().left - links[0].getBoundingClientRect().left
  } else if (left < nav.scrollLeft || left + width > nav.scrollLeft + nav.clientWidth) {
    next = left < nav.scrollLeft ? left : left + width - nav.clientWidth
  }
  if (Math.abs(next - nav.scrollLeft) > 1) {
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    nav.scrollTo({ left: next, behavior: animate && !reducedMotion ? 'smooth' : 'instant' })
  }
}

watch(active, () => syncIndicator(true), { flush: 'post' })
watch([navigation, track], ([nav, tabs], _, onCleanup) => {
  if (!nav || !tabs) {
    indicator.value = undefined
    overflowing.value = false
    return
  }
  syncIndicator()
  if (typeof ResizeObserver === 'undefined') return
  const resize = new ResizeObserver(() => syncIndicator())
  resize.observe(nav)
  tabs.querySelectorAll('a').forEach(tab => resize.observe(tab))
  onCleanup(() => resize.disconnect())
}, { flush: 'post' })
</script>

<style scoped>
.admin-page {
  --admin-panel-padding: clamp(15px, 1.55vw, 24px);
  --admin-accent: #176b94;
  --admin-muted: #526b7a;
  --admin-gap: clamp(14px, 1.3vw, 20px);
  gap: var(--admin-gap);
  color: var(--glacier-ink);
}
.admin-header { padding: 4px 0 0; border: 0; background: transparent; box-shadow: none; }
.admin-header .workspace-emblem {
  width: 50px; border: 1px solid #c3e4f3; border-radius: 15px;
  color: var(--admin-accent); background: linear-gradient(145deg, #fff, #daf2fd); font-size: 22px;
}
.admin-header .workspace-heading { gap: 2px; }
.admin-header .workspace-heading p { font-size: 13px; color: var(--admin-muted); }
.admin-header h1 { font-size: clamp(25px, 2vw, 32px); line-height: 1.2; }
.admin-back { border-radius: 9px; }
.admin-navigation { display: flex; align-items: stretch; overflow: hidden; }
.admin-tab-scroll { container-type: inline-size; flex: 1; min-width: 0; overflow-x: auto; overscroll-behavior-inline: contain; scrollbar-width: thin; }
.tab-scroll {
  display: grid; flex: none; place-items: center; width: 34px; min-height: 44px; border: 0;
  background: var(--glacier-card); color: var(--admin-accent); cursor: pointer; font-size: 15px;
}
.tab-prev { border-right: 1px solid var(--glacier-line); }
.tab-prev .app-icon { transform: rotate(180deg); }
.tab-next { border-left: 1px solid var(--glacier-line); }
.tab-scroll:hover:not(:disabled) { background: var(--glacier-wash); }
.tab-scroll:disabled { opacity: .4; cursor: default; }
.tab-scroll:focus-visible { outline: 2px solid var(--admin-accent); outline-offset: -4px; }
.admin-tab-track {
  position: relative; isolation: isolate; display: flex; gap: 3px; inline-size: max-content; min-inline-size: 100%;
  padding: 4px 5px 0; overflow: clip; box-sizing: border-box;
}
.admin-tab-indicator {
  position: absolute; z-index: -1; pointer-events: none; top: 4px; bottom: 0; left: 0; width: var(--tab-width);
  transform: translateX(var(--tab-x)); border-radius: 8px 8px 0 0;
  background: linear-gradient(to bottom, #f0f9fe, #e1f2fa); border-bottom: 3px solid var(--admin-accent);
}
.admin-tab-content { min-width: 0; }
.admin-navigation a {
  display: inline-flex; flex: 1 0 auto; align-items: center; justify-content: center; gap: 7px; min-height: 46px; padding: 0 13px;
  border-bottom: 2px solid transparent; border-radius: 8px 8px 0 0; color: var(--glacier-readable);
  text-decoration: none; white-space: nowrap; font-weight: 650;
}
.admin-navigation a:hover { background: var(--glacier-page); color: var(--glacier-ink); }
.admin-navigation a:focus-visible { outline: 2px solid var(--admin-accent); outline-offset: -4px; }
.admin-navigation [aria-current="page"] { color: var(--glacier-ink); font-weight: 750; }
.admin-tab-track:not(.has-indicator) [aria-current="page"] { background: var(--glacier-wash); border-bottom-color: var(--admin-accent); }
.admin-tab-track.has-indicator [aria-current="page"] { background: transparent; }
@media (max-width: 540px) {
  .admin-header .workspace-emblem { display: none; }
  .admin-header .workspace-heading { gap: 9px; }
  .admin-navigation a { padding: 0 11px; min-height: 44px; font-size: 14px; }
  .admin-header { position: relative; display: block; padding-top: 0; }
  .admin-header h1 { padding-inline-end: 50px; }
  .admin-back { position: absolute; top: 0; inset-inline-end: 0; min-width: 40px; min-height: 40px; padding: 0; }
  .admin-back span { display: none; }
}
@container (max-width: 475px) {
  .admin-navigation .admin-tab-track a {
    flex: none; width: calc((100cqi - 13px) / 2); min-width: 0; padding-inline: 3px; gap: 4px;
    white-space: normal; text-align: center; text-wrap: balance; font-size: 13px; line-height: 1.4;
  }
}
@container (max-width: 265px) {
  .admin-navigation .admin-tab-track .app-icon { display: none; }
}
@media (prefers-reduced-motion: no-preference) {
  .admin-navigation a { transition: color var(--glacier-interaction), background-color var(--glacier-interaction); }
  .is-switching .admin-tab-indicator {
    transition: transform 420ms cubic-bezier(.23, 1.28, .38, 1), width 420ms cubic-bezier(.23, 1.16, .38, 1);
  }
  .admin-tab-panel-enter-active { transition: opacity 180ms ease-out, transform 240ms cubic-bezier(.22, 1, .36, 1); }
  .admin-tab-panel-enter-from { opacity: 0; transform: translateY(6px); }
}
</style>
