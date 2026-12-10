<template>
  <div class="personal-api workspace-readable">
    <header class="workspace-header">
      <WorkspaceHeading feature="settings" title="个人 API 配置">
        <p>为报告与问答、图片识别和商品生图分别连接自己的模型服务。</p>
      </WorkspaceHeading>
      <RouterLink class="action-button" :to="{ name: 'Settings' }">返回设置</RouterLink>
    </header>

    <PersonalModels v-if="session.user?.role === 'user'" :key="session.user.id" />
    <section v-else class="personal-api-state bento-card">
      <p v-if="session.status === 'checking' || session.status === 'idle'" role="status">正在确认登录状态…</p>
      <template v-else-if="session.isAdmin">
        <p>管理员使用平台 AI 配置。</p>
        <RouterLink class="action-button" to="/admin">前往后台管理</RouterLink>
      </template>
      <template v-else>
        <p>请登录普通账号后配置个人 API。</p>
        <RouterLink class="action-button action-button--primary" :to="{ name: 'Account', query: { from: 'personal-api' } }">前往登录</RouterLink>
      </template>
    </section>
  </div>
</template>

<script setup lang="ts">
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import PersonalModels from '@/components/settings/PersonalModels.vue'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
</script>

<style scoped>
.personal-api { display: grid; gap: var(--workspace-section-gap); }
.personal-api-state { display: grid; justify-items: start; gap: var(--sp-3); padding: var(--sp-4); }
.personal-api-state p { margin: 0; color: var(--c-ink-2); }
</style>
