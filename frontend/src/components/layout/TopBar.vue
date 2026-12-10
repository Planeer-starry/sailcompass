<template>
  <header class="topbar">
    <a class="brand" href="#/" aria-label="出海罗盘 SailCompass 首页">
      <BrandMark />
      <span class="brand-name"><RevealText text="出海罗盘" variant="wordmark" /> <RevealText class="brand-en" text="SailCompass" variant="wordmark" /></span>
    </a>
    <WorkspaceSearch :key="'search-' + (user?.id ?? 'guest')" />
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
    </div>
  </header>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import BrandMark from '@/components/common/BrandMark.vue'
import RevealText from '@/components/common/RevealText.vue'
import type { AccountUser } from '@/api/endpoints/account'
import NotificationBell from '@/components/dashboard/NotificationBell.vue'
import WorkspaceSearch from '@/components/dashboard/WorkspaceSearch.vue'
import ModeBadge from './ModeBadge.vue'
import AccountDrawerTrigger from './AccountDrawerTrigger.vue'

defineProps<{ user?: AccountUser | null; accountPolicy?: boolean; liveAi?: boolean; registrationEnabled?: boolean }>()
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
@media (min-width: 1024px) { .registration-link { display: inline-flex; } }

@media (max-width: 767px) {
  .topbar {
    gap: var(--sp-2);
    padding: 0 var(--sp-4);
  }

  .account-link { padding-inline: 7px; }

  /* M41 B3：brand 文字隐藏后仅剩 28px 图标，补内边距使点击区达到 44×44（WCAG 触控目标） */
  .brand { padding-inline: var(--sp-2); }
}

@media (max-width: 767px), (max-height: 480px) and (pointer: coarse) {
  .brand-name { display: none; }
}

@media (max-width: 350px) {
  .account-icon { display: none; }
  .topbar { padding-inline: var(--sp-3); }
}

@media (max-width: 420px) {
  .brand { --brand-mark-size: 28px; }
  .account-tools { gap: var(--sp-1); }
  .topbar { gap: var(--sp-1); }
}
</style>
