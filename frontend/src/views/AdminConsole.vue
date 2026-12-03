<template>
  <section class="admin-page">
    <header class="workspace-header">
      <div class="workspace-intro">
        <span class="workspace-emblem"><AppIcon name="shield" /></span>
        <div class="workspace-heading"><h1>后台管理</h1><p>管理账号和专业版权益，查看平台运行与操作记录。</p></div>
      </div>
      <RouterLink to="/settings" class="action-button"><AppIcon name="settings" /> 返回设置</RouterLink>
    </header>

    <LoadingState v-if="session.status === 'idle' || session.status === 'checking'" text="正在确认管理权限…" />
    <ErrorState v-else-if="session.status === 'error' || session.status === 'unavailable'"
      message="暂时无法确认管理员身份。" @retry="session.restore()" />
    <EmptyState v-else-if="!session.isAdmin" title="此页面需要管理员权限">
      <RouterLink v-if="!session.user" :to="{ name: 'Account', query: { from: 'admin' } }" class="action-button">前往登录</RouterLink>
    </EmptyState>
    <template v-else>
      <nav class="admin-navigation bento-card" aria-label="后台管理导航">
        <RouterLink v-for="entry in entries" :key="entry.id"
          :to="{ name: 'AdminConsole', query: entry.id === 'overview' ? {} : { section: entry.id } }"
          custom v-slot="{ href, navigate }">
          <a :href="href" class="action-button nav-underlined" :aria-current="active === entry.id ? 'page' : undefined"
            @click="navigate">
            <AppIcon :name="entry.icon" /><span class="nav-underline">{{ entry.label }}</span>
          </a>
        </RouterLink>
      </nav>
      <AdminUsagePanel v-if="active === 'usage'" />
      <AdminPanel v-else :key="active" :section="active" />
      <nav v-if="active === 'overview'" class="admin-navigation bento-card" aria-label="管理工具">
        <RouterLink class="action-button" to="/settings/compliance-rules"><AppIcon name="shield" /> 合规规则库</RouterLink>
        <RouterLink class="action-button" to="/settings/skills"><AppIcon name="book" /> 项目 Skill</RouterLink>
      </nav>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AdminPanel from '@/components/admin/AdminPanel.vue'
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
</script>

<style scoped>
.admin-navigation { display: flex; flex-wrap: wrap; gap: var(--sp-2); padding: var(--sp-3); }
.admin-navigation [aria-current="page"] { background: var(--c-selected); border-color: var(--c-primary); }
</style>
