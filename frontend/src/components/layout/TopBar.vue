<template>
  <header class="topbar">
    <a class="brand" href="#/" aria-label="出海罗盘 SailCompass 首页">
      <span class="logo"><AppIcon name="sail" /></span>
      <span class="brand-name"><RevealText text="出海罗盘" variant="wordmark" /> <RevealText class="brand-en" text="SailCompass" variant="wordmark" /></span>
    </a>
    <WorkspaceSearch :key="'search-' + (user?.id ?? 'guest')" />
    <div class="account-tools">
      <NotificationBell :key="'notice-' + (user?.id ?? 'guest')" />
      <ModeBadge class="mode" :account-policy="accountPolicy" :live-ai="liveAi" />
      <AccountDrawerTrigger class="account-link action-icon nav-underlined" :aria-label="user ? `账号设置，${user.username}` : '登录账号'">
        <span class="account-icon"><AppIcon :name="user?.role === 'admin' ? 'shield' : 'user'" /></span>
        <span class="nav-underline">{{ user ? (user.role === 'admin' ? '管理员' : '账号') : '登录' }}</span>
      </AccountDrawerTrigger>
    </div>
  </header>
</template>

<script setup lang="ts">
import AppIcon from '@/components/common/AppIcon.vue'
import RevealText from '@/components/common/RevealText.vue'
import type { AccountUser } from '@/api/endpoints/account'
import NotificationBell from '@/components/dashboard/NotificationBell.vue'
import WorkspaceSearch from '@/components/dashboard/WorkspaceSearch.vue'
import ModeBadge from './ModeBadge.vue'
import AccountDrawerTrigger from './AccountDrawerTrigger.vue'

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
  padding: 0 var(--workspace-gutter);
  background: #edf6ffed;
  backdrop-filter: blur(16px);
  border-radius: inherit;
  border-bottom: 1px solid #f9fcff;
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
  .topbar {
    border-radius: var(--join-radius) calc(var(--frame-radius) - 1px) 0 0;
    background: linear-gradient(90deg, var(--workspace-edge), transparent 48px), #edf6ffed;
    border-bottom-color: #f8fbff9e;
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

@media (prefers-reduced-motion: no-preference) {
  .brand .logo { animation: panel-arrival var(--motion-enter); }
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
.account-icon { display: grid; place-items: center; width: 30px; height: 30px; border: 1px solid #edf7ff; border-radius: 50%; background: linear-gradient(145deg, #d4eaff, #abcffa); color: var(--c-primary); }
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
  .account-icon { display: none; }
  .topbar { padding-inline: var(--sp-3); }
}

@media (max-width: 420px) {
  .logo { display: none; }
  .account-tools { gap: var(--sp-1); }
  .topbar { gap: var(--sp-1); }
}
</style>
