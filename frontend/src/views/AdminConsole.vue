<template>
  <section class="admin-page">
    <header class="workspace-header admin-header">
      <div class="workspace-intro">
        <span class="workspace-emblem"><AppIcon name="shield" /></span>
        <div class="workspace-heading"><h1>后台管理</h1><p>管理平台账号、专业版权益、AI 模型和运营数据。</p></div>
      </div>
      <RouterLink to="/settings" class="action-button admin-back" aria-label="返回设置"><AppIcon name="settings" /><span>返回设置</span></RouterLink>
    </header>

    <LoadingState v-if="session.status === 'idle' || session.status === 'checking'" text="正在确认管理权限…" />
    <ErrorState v-else-if="session.status === 'error' || session.status === 'unavailable'"
      message="暂时无法确认管理员身份。" @retry="session.restore()" />
    <EmptyState v-else-if="!session.isAdmin" title="此页面需要管理员权限">
      <RouterLink v-if="!session.user" :to="{ name: 'Account', query: { from: 'admin' } }" class="action-button">前往登录</RouterLink>
    </EmptyState>
    <template v-else>
      <nav ref="navigation" class="admin-navigation bento-card" aria-label="后台管理导航">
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
      </nav>
      <Transition name="admin-tab-panel">
        <div :key="active" class="admin-tab-content">
          <AdminUsagePanel v-if="active === 'usage'" />
          <AdminOverviewPanel v-else-if="active === 'overview'" />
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
] as const
const route = useRoute()
const session = useSessionStore()
const active = computed(() => entries.find(({ id }) => id === route.query.section)?.id ?? 'overview')
const initialQuery = computed(() => typeof route.query.q === 'string' ? route.query.q.slice(0, 100) : '')
const navigation = ref<HTMLElement>()
const track = ref<HTMLElement>()
const indicator = ref<{ left: number; width: number }>()
const animatingIndicator = ref(false)

function syncIndicator(animate = false): void {
  const nav = navigation.value
  const link = track.value?.querySelector<HTMLElement>('[aria-current=page]')
  if (!nav || !link) return
  animatingIndicator.value = animate && Boolean(indicator.value)
  const left = link.offsetLeft
  const width = link.offsetWidth
  indicator.value = { left, width }
  if (left < nav.scrollLeft || left + width > nav.scrollLeft + nav.clientWidth) {
    const next = left < nav.scrollLeft ? left : left + width - nav.clientWidth
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    nav.scrollTo({ left: next, behavior: animate && !reducedMotion ? 'smooth' : 'instant' })
  }
}

watch(active, () => syncIndicator(true), { flush: 'post' })
watch([navigation, track], ([nav, tabs], _, onCleanup) => {
  if (!nav || !tabs) {
    indicator.value = undefined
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
.admin-page { --admin-panel-padding: clamp(14px, 1.7vw, 24px); gap: clamp(14px, 1.8vw, 24px); }
.admin-header { padding: 4px 0 0; border: 0; background: transparent; box-shadow: none; }
.admin-header .workspace-emblem { display: none; }
.admin-header h1 { font-size: clamp(30px, 2.4vw, 38px); line-height: 1.2; }
.admin-back { border-radius: 9px; }
.admin-navigation { overflow-x: auto; scrollbar-width: thin; }
.admin-tab-track {
  position: relative; isolation: isolate; display: flex; gap: 3px; inline-size: max-content; min-inline-size: 100%;
  padding: 4px 5px 0; overflow: clip; box-sizing: border-box;
}
.admin-tab-indicator {
  position: absolute; z-index: -1; pointer-events: none; top: 4px; bottom: 0; left: 0; width: var(--tab-width);
  transform: translateX(var(--tab-x)); border-radius: 8px 8px 0 0;
  background: var(--glacier-wash); border-bottom: 2px solid var(--glacier-deep);
}
.admin-tab-content { min-width: 0; }
.admin-navigation a {
  display: inline-flex; flex: none; align-items: center; gap: 7px; min-height: 46px; padding: 0 13px;
  border-bottom: 2px solid transparent; border-radius: 8px 8px 0 0; color: var(--glacier-readable);
  text-decoration: none; white-space: nowrap; font-weight: 650;
}
.admin-navigation a:hover { background: var(--glacier-page); color: var(--glacier-ink); }
.admin-navigation a:focus-visible { outline-offset: -3px; }
.admin-navigation [aria-current="page"] { color: var(--glacier-ink); }
.admin-tab-track:not(.has-indicator) [aria-current="page"] { background: var(--glacier-wash); border-bottom-color: var(--glacier-deep); }
.admin-tab-track.has-indicator [aria-current="page"] { background: transparent; }
@media (max-width: 540px) {
  .admin-header { position: relative; display: block; padding-top: 0; }
  .admin-header h1 { padding-inline-end: 50px; }
  .admin-back { position: absolute; top: 0; inset-inline-end: 0; min-width: 40px; min-height: 40px; padding: 0; }
  .admin-back span { display: none; }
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
