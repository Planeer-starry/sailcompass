<template>
  <HomeWorkspace v-if="session.user" :portal="false" />
  <div v-else-if="checking" class="bento-card workspace-loading">
    <LoadingState text="正在读取账号…" />
  </div>
  <section v-else class="bento-card workspace-loading">
    <h1>AI 工作台</h1>
    <p>登录后查看你的商品项目、任务进度和可用工具。</p>
    <RouterLink class="action-button action-button--primary" :to="{ name: 'Account' }">登录账号</RouterLink>
  </section>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'
import HomeWorkspace from '@/components/dashboard/HomeWorkspace.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import { useReportDraftScope } from '@/composables/useReportDraftScope'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const { checking } = useReportDraftScope()
</script>

<style scoped>
.workspace-loading { display: grid; justify-items: start; gap: 12px; padding: clamp(16px, 4vw, 32px); }
.workspace-loading :is(h1,p) { margin: 0; }
</style>
