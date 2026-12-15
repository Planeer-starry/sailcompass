<template>
  <header class="topbar" :class="{ 'topbar--landing': landing }">
    <RouterLink class="brand" :to="homeLink.to" aria-label="出海罗盘 SailCompass 首页">
      <BrandMark />
      <span class="brand-name"><RevealText text="出海罗盘" variant="wordmark" /> <RevealText class="brand-en" text="SailCompass" variant="wordmark" /></span>
    </RouterLink>
    <template v-if="landing">
      <nav class="landing-navigation" aria-label="首页导航">
        <RouterLink v-for="link in landingLinks" :key="link.hash" class="nav-underlined"
          :to="{ hash: link.hash }"><span class="nav-underline">{{ link.label }}</span></RouterLink>
      </nav>
      <details ref="menu" class="landing-menu" @keydown.esc.prevent="dismissMenu" @focusout="onMenuBlur">
        <summary aria-label="首页导航菜单"><AppIcon name="menu" /></summary>
        <nav aria-label="手机首页导航">
          <RouterLink v-if="user" :to="aiWorkspaceLink.to" @click="closeMenu">进入 AI 工作台</RouterLink>
          <RouterLink v-for="link in landingLinks" :key="link.hash"
            :to="{ hash: link.hash }" @click="closeMenu">{{ link.label }}</RouterLink>
          <RouterLink v-if="registrationEnabled && !user" :to="{ name: 'Account', query: { mode: 'register' } }" @click="closeMenu">注册</RouterLink>
        </nav>
      </details>
    </template>
    <template v-else>
      <nav v-if="route" class="breadcrumbs" aria-label="当前位置">
        <template v-if="!portalPage">
          <RouterLink :to="aiWorkspaceLink.to">工作区</RouterLink>
          <AppIcon v-if="currentPage" name="chevron" />
        </template>
        <span v-if="currentPage" aria-current="page">{{ currentPage }}</span>
      </nav>
    </template>
    <WorkspaceSearch :class="{ 'workspace-search--hero': landing }" :key="'search-' + (user?.id ?? 'guest')" />
    <div class="account-tools">
      <NotificationBell :key="'notice-' + (user?.id ?? 'guest')" />
      <ModeBadge class="mode" :account-policy="accountPolicy" :live-ai="liveAi" />
      <AccountDrawerTrigger class="account-link action-icon nav-underlined"
        :class="{ 'account-link--guest': !user }"
        :aria-label="user ? `${user.role === 'admin' ? '管理员' : ''}账号设置，${user.username}` : '登录账号'">
        <span class="account-icon"><AppIcon :name="user?.role === 'admin' ? 'shield' : 'user'" /></span>
        <span class="nav-underline">{{ user ? (user.role === 'admin' ? '管理员' : '账号') : '登录' }}</span>
      </AccountDrawerTrigger>
      <RouterLink v-if="registrationEnabled && !user" class="registration-link action-button action-button--primary"
        :to="{ name: 'Account', query: { mode: 'register' } }">注册</RouterLink>
      <RouterLink v-else-if="landing" class="registration-link action-button action-button--primary"
        :to="{ name: user ? 'AiWorkspace' : 'Workbench' }" :title="user ? '进入 AI 工作台' : '打开报告工作台'">
        <AppIcon v-if="user" name="tools" /> 开始使用
      </RouterLink>
    </div>
  </header>
</template>

<script setup lang="ts">
import { computed, inject, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, routeLocationKey } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import BrandMark from '@/components/common/BrandMark.vue'
import RevealText from '@/components/common/RevealText.vue'
import type { AccountUser } from '@/api/endpoints/account'
import NotificationBell from '@/components/dashboard/NotificationBell.vue'
import WorkspaceSearch from '@/components/dashboard/WorkspaceSearch.vue'
import ModeBadge from './ModeBadge.vue'
import AccountDrawerTrigger from './AccountDrawerTrigger.vue'
import { reportEntries, reportHubLinks } from '@/data/dashboard'
import { aiWorkspaceLink, homeLink, navGroups, plansLink, settingsLink } from './navLinks'

defineProps<{ user?: AccountUser | null; accountPolicy?: boolean; liveAi?: boolean; registrationEnabled?: boolean; landing?: boolean }>()

const route = inject(routeLocationKey, null)
const portalPage = computed(() => route?.path === homeLink.to || route?.path === aiWorkspaceLink.to)
const destinations: readonly { to: string; label: string }[] = [
  ...reportEntries, ...reportHubLinks, ...navGroups[0].links, ...navGroups[1].links, ...navGroups[2].links,
  plansLink, settingsLink,
]
const currentPage = computed(() => {
  const path = route?.path
  if (path?.startsWith('/report/')) return '报告详情'
  if (path?.startsWith('/settings/')) return '设置'
  if (path?.startsWith('/projects/')) return '商品项目'
  if (path?.startsWith('/sales-forecast/opportunity/')) return '选品机会'
  if (path?.startsWith('/sales-forecast/research/')) return '调研商品'
  if (path === '/activity') return '运营动态'
  if (path === '/strategies') return '选品策略'
  if (path === '/admin') return '后台管理'
  if (path === '/account') return '账号'
  if (path === '/drafts') return '草稿箱'
  return destinations.find(link => link.to === path)?.label
})

const landingLinks = [
  { hash: '#home-tools', label: 'AI 工具' },
  { hash: '#home-solutions', label: '解决方案' },
  { hash: '#home-workflow', label: '工作流程' },
  { hash: '#home-plans', label: '专业版' },
  { hash: '#home-faq', label: '使用帮助' },
]
const menu = ref<HTMLDetailsElement>()
function closeMenu() {
  if (menu.value) menu.value.open = false
}
function dismissMenu() {
  closeMenu()
  menu.value?.querySelector('summary')?.focus()
}
function onMenuBlur(event: FocusEvent) {
  if (event.relatedTarget instanceof Node && !menu.value?.contains(event.relatedTarget)) closeMenu()
}
function onPointerDown(event: PointerEvent) {
  if (menu.value?.open && !event.composedPath().includes(menu.value)) closeMenu()
}

onMounted(() => document.addEventListener('pointerdown', onPointerDown))
onBeforeUnmount(() => document.removeEventListener('pointerdown', onPointerDown))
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
  padding: 0 var(--workspace-gutter);
  background: var(--c-sky-veil);
  backdrop-filter: blur(16px);
  border-radius: inherit;
  border-bottom: 1px solid var(--c-foam);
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

@media (min-width: 1024px) {
  .topbar {
    border-radius: var(--join-radius) calc(var(--frame-radius) - 1px) 0 0;
    background: linear-gradient(90deg, var(--workspace-edge), transparent 48px), var(--c-sky-veil);
    border-bottom-color: var(--c-card-line);
  }
  .brand { display: none; }
}

.brand-name {
  font-size: 16px;
  font-weight: 700;
  white-space: nowrap;
}

.brand-en {
  --wordmark-start: 160ms;
  margin-left: var(--sp-1);
  color: var(--c-ink-2);
  font-size: 13px;
  font-weight: 600;
}

.account-tools {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex: none;
  margin-left: auto;
}

.mode { flex: none; }
.account-link {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-1);
  min-height: var(--h-control);
  padding-inline: var(--sp-1) var(--sp-2);
  border-radius: 999px;
  color: var(--c-primary);
  font-weight: 650;
  text-decoration: none;
  white-space: nowrap;
}
.account-link--guest { border: 1px solid var(--c-selected-line); background: var(--c-card); }
.account-icon { display: grid; place-items: center; width: 30px; height: 30px; border: 1px solid var(--c-avatar-line); border-radius: 50%; background: var(--surface-emblem); color: var(--c-primary); }
.account-link:hover { background: var(--c-selected); }
.account-link:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.registration-link { display: none; }
.topbar--landing .registration-link {
  padding-inline: 17px;
  background: #115d86;
  border-radius: 11px;
  color: white;
  box-shadow: 0 4px 12px rgb(18 88 126 / 14%);
}
.topbar--landing .registration-link:hover { background: #09496c; }
.topbar--landing .brand { color: var(--glacier-ink); }
.topbar--landing .brand-en { color: #185d78; }
@media (min-width: 1024px) { .registration-link { display: inline-flex; } }

@media (max-width: 767px) {
  .topbar {
    gap: var(--sp-2);
    padding: 0 var(--sp-4);
  }

  .account-link { padding-inline: 7px; }

  /* M41 B3：brand 文字隐藏后仅剩 28px 图标，补内边距使点击区达到 44×44（WCAG 触控目标） */
  .brand { flex: none; padding-inline: var(--sp-2); }
}

@media (max-width: 767px), (max-height: 480px) and (pointer: coarse) {
  .brand-name { display: none; }
}

@media (max-width: 380px) {
  .account-icon { display: none; }
  .topbar { padding-inline: var(--sp-2); }
  .account-tools .mode { font-size: 12px; padding-inline: 7px; gap: 5px; }
  .account-link { min-width: 44px; justify-content: center; padding-inline: 5px; }
}

@media (max-width: 420px) {
  .brand { --brand-mark-size: 28px; }
  .account-tools { gap: var(--sp-1); }
  .topbar { gap: var(--sp-1); }
}
.topbar--landing {
  height: 72px;
  justify-content: space-between;
  padding-inline: max(var(--workspace-gutter), calc((100% - 1200px) / 2));
  border-radius: 0;
  background: color-mix(in srgb, var(--c-white) 92%, var(--c-bg));
  border-bottom-color: var(--c-line);
}
.topbar--landing .brand { display: inline-flex; flex: none; }
.topbar:not(.topbar--landing) {
  background: var(--glacier-card);
  backdrop-filter: none;
  border-bottom-color: var(--glacier-line);
}
.breadcrumbs { display: none; align-items: center; flex: 1 0 auto; gap: var(--sp-2); color: var(--glacier-ink); white-space: nowrap; }
.breadcrumbs a { color: var(--glacier-readable); text-decoration: none; }
.breadcrumbs a:hover { color: var(--c-primary); text-decoration: underline; }
.breadcrumbs .app-icon { color: var(--glacier-muted); width: 13px; }
.breadcrumbs [aria-current] { font-weight: 650; }
.topbar:not(.topbar--landing) :deep(.workspace-search > summary) { background: var(--glacier-page); }
.topbar:not(.topbar--landing) .mode { order: -1; }
@media (min-width: 1024px) {
  .breadcrumbs { display: flex; }
  .topbar:not(.topbar--landing) { border-radius: 0 18px 0 0; }
  .topbar:not(.topbar--landing) .account-tools { flex: 1 0 auto; justify-content: flex-end; }
}
.topbar--landing .account-tools { margin-inline-start: 0; }
.landing-navigation { display: flex; align-items: center; gap: clamp(8px, 1.5vw, 24px); }
.landing-navigation a, .landing-menu a { display: inline-flex; align-items: center; min-height: 44px; color: var(--c-ink); text-decoration: none; white-space: nowrap; }
.landing-navigation a:hover, .landing-menu a:hover { color: var(--c-primary); }
.landing-menu { display: none; position: relative; }
.landing-menu summary { display: grid; width: 44px; min-height: 44px; place-items: center; border: 1px solid var(--c-line); background: var(--c-card); border-radius: var(--r-control); color: var(--c-primary); cursor: pointer; list-style: none; }
.landing-menu summary::-webkit-details-marker { display: none; }
.landing-menu nav { position: absolute; z-index: 1; inset: calc(100% + var(--sp-2)) auto auto 0; display: grid; min-width: 140px; padding: var(--sp-2); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-white); box-shadow: var(--shadow-panel); }
.landing-menu a { padding-inline: var(--sp-2); }
.topbar--landing :is(nav a, summary):focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 1023px) {
  .landing-navigation { display: none; }
  .landing-menu { display: block; }
  .topbar--landing .account-tools { margin-inline-start: auto; }
}
@media (max-width: 380px) {
  .topbar--landing { padding-inline: var(--sp-2); }
}
@media (min-width: 1024px) and (max-width: 1150px) {
  .topbar--landing { padding-inline: 20px; gap: 8px; }
  .landing-navigation { gap: 12px; }
  .topbar--landing .account-tools { gap: 6px; }
}
.topbar--landing :deep(.workspace-search) { width: auto; }
@media (max-width: 920px) {
  .topbar--landing :deep(.workspace-search > summary) { width: var(--h-control); justify-content: center; padding: 0; }
  .topbar--landing :deep(.workspace-search > summary span) { display: none; }
}
@media (min-width: 921px) {
  .topbar--landing :deep(.workspace-search > summary) { width: 262px; background: #f2f8fc; }
}
@media (min-width: 1024px) and (max-width: 1350px) {
  .topbar--landing .brand-en, .topbar--landing :deep(.workspace-search > summary span) { display: none; }
  .topbar--landing :deep(.workspace-search > summary) { width: auto; }
}
@media (max-width: 420px) {
  .topbar--landing { padding-inline: 6px; gap: 2px; }
  .topbar--landing .account-tools { gap: 2px; }
}
@media (max-width: 350px) {
  .topbar--landing, .topbar--landing .account-tools { gap: 0; padding-inline: 0; }
}
@media (prefers-reduced-motion: reduce) {
  /* The global reduced-motion reset sets a tiny duration on every property.
     Don't interpolate the desktop search width for a frame after resizing. */
  .topbar, .topbar :deep(*) { transition-property: none; }
}
</style>
