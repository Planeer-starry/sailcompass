<template>
  <header class="topbar">
    <a class="brand" href="#/">
      <span class="logo"><AppIcon name="compass" /></span>
      <span class="brand-name">出海罗盘 <span class="brand-en">SailCompass</span></span>
    </a>
    <WorkspaceSearch :key="'search-' + (user?.id ?? 'guest')" />
    <div class="account-tools">
      <NotificationBell :key="'notice-' + (user?.id ?? 'guest')" />
      <ModeBadge class="mode" :account-policy="accountPolicy" :live-ai="liveAi" />
      <a class="account-link" href="#/account" :aria-label="user ? `账号设置，${user.username}` : '登录账号'">
        <AppIcon :name="user?.role === 'admin' ? 'shield' : 'user'" />
        <span>{{ user ? (user.role === 'admin' ? '管理员' : '账号') : '登录' }}</span>
      </a>
    </div>
  </header>
</template>

<script setup lang="ts">
import AppIcon from '@/components/common/AppIcon.vue'
import type { AccountUser } from '@/api/endpoints/account'
import NotificationBell from '@/components/dashboard/NotificationBell.vue'
import WorkspaceSearch from '@/components/dashboard/WorkspaceSearch.vue'
import ModeBadge from './ModeBadge.vue'

defineProps<{ user?: AccountUser | null; accountPolicy?: boolean; liveAi?: boolean }>()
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
  background: color-mix(in srgb, var(--c-card) 94%, transparent);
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
  background: var(--c-rail);
  color: var(--c-brass);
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
  padding-inline: var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  color: var(--c-primary);
  font-weight: 650;
  text-decoration: none;
  white-space: nowrap;
}
.account-link:hover { background: var(--c-selected); }
.account-link:focus-visible { outline: none; box-shadow: var(--focus-ring); }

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

  .account-link { padding-inline: 7px; }
}

@media (max-width: 350px) {
  .account-link .app-icon { display: none; }
  .topbar { padding-inline: var(--sp-3); }
}

@media (max-width: 420px) {
  .logo { display: none; }
  .account-tools { gap: var(--sp-1); }
  .topbar { gap: var(--sp-1); }
}
</style>
