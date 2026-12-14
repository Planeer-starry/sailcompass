<template>
  <HomeWorkspace v-if="session.user" :portal="false" />
  <div v-else-if="checking" class="bento-card workspace-loading">
    <LoadingState text="正在读取账号…" />
  </div>
  <section v-else class="bento-card workspace-loading workspace-guest" aria-labelledby="guest-workspace">
    <div class="guest-copy">
      <span class="workspace-emblem"><AppIcon name="tools" /></span>
      <h1 id="guest-workspace">AI 工作台</h1>
      <p v-if="session.status === 'error'" role="status">暂时无法确认登录状态。你可以重新连接，或先查看示例。</p>
      <p v-else-if="session.status === 'unavailable'">当前服务尚未接通账号登录。你可以先用示例了解报告流程。</p>
      <p v-else>登录后可以继续编辑商品项目，查看报告与市场调研进度。</p>
      <div class="guest-links">
        <button v-if="session.status === 'error'" class="action-button action-button--primary"
          type="button" @click="session.restore()">重新连接</button>
        <RouterLink v-else-if="session.status !== 'unavailable'" class="action-button action-button--primary"
          :to="{ name: 'Account' }">登录账号 <AppIcon name="arrow" /></RouterLink>
        <RouterLink class="action-button" :to="{ name: 'UserHome' }">返回首页</RouterLink>
      </div>
    </div>
    <article class="guest-demo">
      <img :src="bottle" alt="冰川蓝保温杯示例" width="900" height="600">
      <div>
        <h2>试用保温杯示例</h2>
        <p>{{ reportExample.product }} · {{ reportExample.platform }} {{ reportExample.market }}站</p>
        <RouterLink :to="{ name: 'Workbench', query: { example: '1' } }">
          打开报告工作台 <AppIcon name="arrow" />
        </RouterLink>
      </div>
    </article>
  </section>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'
import bottle from '@/assets/commuter-bottle-demo.webp'
import AppIcon from '@/components/common/AppIcon.vue'
import HomeWorkspace from '@/components/dashboard/HomeWorkspace.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import { useReportDraftScope } from '@/composables/useReportDraftScope'
import { reportExample } from '@/data/reportExample'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const { checking } = useReportDraftScope()
</script>

<style scoped>
.workspace-loading { display: grid; gap: 18px; padding: clamp(16px, 4vw, 40px); }
.workspace-loading :is(h1,h2,p) { margin: 0; overflow-wrap: anywhere; }
.workspace-guest { align-items: center; grid-template-columns: minmax(0,1fr) minmax(250px, .88fr); background: linear-gradient(110deg, #fff, #eef9ff); }
.guest-copy { display: grid; gap: 13px; justify-items: start; }
.guest-copy h1 { font-size: clamp(28px, 3vw, 40px); line-height: 1.3; }
.workspace-guest p { color: #466477; line-height: 1.7; }
.guest-links { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 6px; }
.guest-links .action-button { border-radius: 11px; padding-inline: 16px; }
.guest-links .action-button--primary { background: #115d86; color: #fff; }
.guest-links .action-button--primary:hover { background: #09496c; }
.guest-demo { display: grid; grid-template-columns: minmax(0,34%) minmax(0,1fr); gap: 15px; padding: 12px; border: 1px solid var(--glacier-line); border-radius: 16px; background: #fff; }
.guest-demo img { width: 100%; height: 100%; min-height: 158px; object-fit: cover; border-radius: 10px; }
.guest-demo div { display: grid; gap: 6px; align-content: center; }
.guest-demo h2 { font-size: 18px; line-height: 1.4; }
.guest-demo a { display: inline-flex; align-items: center; gap: 6px; color: var(--c-primary); font-weight: 650; min-height: 44px; text-decoration: none; }
.guest-demo a:hover { text-decoration: underline; }
.guest-demo a:focus-visible { outline: 2px solid var(--c-primary); outline-offset: 3px; }
@media (max-width: 740px) {
  .workspace-guest { grid-template-columns: minmax(0,1fr); }
  .guest-demo { gap: 10px; }
  .guest-demo p { font-size: 13px; }
}
</style>
