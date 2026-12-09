<template>
  <section class="account-page">
    <header v-if="!drawer" class="workspace-header">
      <span class="workspace-emblem"><AppIcon :name="session.isAdmin ? 'shield' : 'user'" /></span>
      <div class="workspace-heading">
        <h1>{{ session.user ? '我的账号' : '登录出海罗盘' }}</h1>
        <p v-if="!session.user">{{ loginDescription }}</p>
      </div>
    </header>

    <Transition name="account-layout" mode="out-in">
      <div :key="viewState" class="account-content">
        <p v-if="session.notice" class="notice" role="status">{{ session.notice }}</p>
        <p v-if="session.status === 'checking' || session.status === 'idle'" role="status">正在确认登录状态…</p>
        <section v-else-if="session.status === 'unavailable' || session.status === 'error'" class="account-card bento-card">
          <p role="alert">{{ session.status === 'unavailable' ? '当前服务尚未接通账号登录。' : '账号服务暂时无法连接。' }}</p>
          <button type="button" class="control" @click="session.restore()">重新连接</button>
        </section>
        <form v-else-if="!session.user" class="account-card bento-card" @submit.prevent="signIn">
          <label>
            用户名
            <input v-model.trim="username" name="username" autocomplete="username" spellcheck="false" required maxlength="64" />
          </label>
          <label>
            密码
            <input v-model="password" name="password" :type="passwordVisible ? 'text' : 'password'" autocomplete="current-password" required maxlength="256" />
          </label>
          <label class="show-password">
            <input v-model="passwordVisible" type="checkbox" /> 显示密码
          </label>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
          <button type="submit" class="control primary" :disabled="session.busy">{{ session.busy ? '正在登录…' : '登录' }}</button>
        </form>
        <template v-else>
          <section class="account-card bento-card">
            <div class="account-identity">
              <div><p>当前账号</p><strong>{{ session.user.username }}</strong></div>
              <span class="role">{{ session.isAdmin ? '管理员' : '普通账号' }}</span>
            </div>
            <p v-if="error" class="error" role="alert">{{ error }}</p>
            <button type="button" class="control" :disabled="session.busy" @click="signOut">{{ session.busy ? '正在退出…' : '退出登录' }}</button>
            <a v-if="session.isAdmin" href="#/admin" class="control primary" @click="onNavigate">后台管理 <AppIcon name="arrow" /></a>
          </section>
          <section class="account-card bento-card" aria-labelledby="account-ai-title">
            <h2 id="account-ai-title">AI 能力</h2>
            <p v-if="!session.isAdmin">可为文本、识图和生图分别配置自己的 API。</p>
            <ul class="capabilities">
              <li v-for="item in AI_CAPABILITIES" :key="item.key">
                <div><strong>{{ item.label }}</strong><p>{{ item.description }}</p></div>
                <span :class="{ available: session.session?.ai[item.key] }">
                  {{ session.session?.ai[item.key] ? '可用' : '暂未开通' }}
                </span>
              </li>
            </ul>
            <a v-if="!session.isAdmin" href="#/settings/personal-api" class="control" @click="onNavigate">配置个人 API <AppIcon name="settings" /></a>
            <a v-if="session.hasLiveAI" href="#/" class="control primary" @click="onNavigate">返回首页使用 AI <AppIcon name="arrow" /></a>
          </section>
          <section class="account-card bento-card" aria-labelledby="account-data-title">
            <h2 id="account-data-title">报告数据</h2>
            <p>下载本账号的商品资料、报告正文和风险状态。</p>
            <div class="data-actions">
              <button type="button" class="control" :disabled="exporting || session.busy" @click="exportReports">
                <AppIcon name="download" /> {{ exporting ? '正在打包…' : '下载报告数据（JSON）' }}
              </button>
              <a href="#/products" class="control" @click="onNavigate">管理报告 <AppIcon name="arrow" /></a>
            </div>
            <p v-if="exportNotice" class="notice" role="status">{{ exportNotice }}</p>
            <p v-if="exportError" class="error" role="alert">{{ exportError }}</p>
          </section>
        </template>
        <details class="account-card bento-card data-guide">
          <summary>数据使用说明</summary>
          <p>账号下的报告会保存商品资料、生成内容和合规处理状态，便于继续编辑和复核。</p>
          <p>使用真实 AI 时，执行该功能所需的资料会提交给相应的模型服务。上传前请移除与任务无关的个人信息。</p>
        </details>
      </div>
    </Transition>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '@/api/client'
import { AI_CAPABILITIES, downloadMyReports } from '@/api/endpoints/account'
import AppIcon from '@/components/common/AppIcon.vue'
import { useSessionStore } from '@/stores/session'
import { downloadBlob } from '@/utils/downloadBlob'

const session = useSessionStore()
const props = defineProps<{ drawer?: boolean }>()
const emit = defineEmits<{ navigate: [] }>()
const viewState = computed(() => session.status + ':' + (session.user?.id ?? 'guest'))
const route = useRoute()
const router = useRouter()
const loginDescription = computed(() => {
  switch (route.query.from) {
    case 'plans': return '登录后将返回专业版页面。'
    case 'personal-api': return '登录后将返回个人 API 配置。'
    case 'skills': return '登录后将返回项目 Skill 导入。'
    case 'admin': return '请使用管理员账号登录后台。'
    default: return '登录后可查看和使用账号可用的 AI 能力。'
  }
})
const username = ref('')
const password = ref('')
const passwordVisible = ref(false)
const error = ref('')
const exporting = ref(false)
const exportNotice = ref('')
const exportError = ref('')
let exportRequest: AbortController | undefined

function onNavigate(event: MouseEvent): void {
  if (event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) emit('navigate')
}

async function exportReports(): Promise<void> {
  if (!session.user || exporting.value || session.busy) return
  const request = new AbortController()
  exportRequest = request
  exporting.value = true
  exportNotice.value = ''
  exportError.value = ''
  try {
    const { blob, filename } = await downloadMyReports(request.signal)
    if (request.signal.aborted) return
    downloadBlob(blob, filename)
    exportNotice.value = '已开始下载报告数据。'
  } catch {
    if (!request.signal.aborted) exportError.value = '报告数据下载失败，请稍后重试。'
  } finally {
    if (exportRequest === request) {
      exportRequest = undefined
      exporting.value = false
    }
  }
}

async function signIn(): Promise<void> {
  if (!username.value || !password.value || session.busy) return
  error.value = ''
  try {
    await session.login(username.value, password.value)
    if (!props.drawer && session.user && route.name === 'Account') {
      if (route.query.from === 'plans') await router.replace({ name: 'Plans' })
      if (route.query.from === 'personal-api') await router.replace({ name: 'PersonalApi' })
      if (route.query.from === 'skills') await router.replace({ name: 'Skills', query: { import: '1' } })
      if (route.query.from === 'admin') await router.replace({ name: 'AdminConsole' })
    }
  } catch (cause) {
    const status = cause instanceof ApiError ? cause.status : 0
    error.value = status === 401 || status === 403 ? '用户名或密码无效。'
      : status === 429 ? '登录尝试过多，请稍后重试。' : '登录失败，请稍后重试。'
  } finally {
    password.value = ''
    passwordVisible.value = false
  }
}

async function signOut(): Promise<void> {
  error.value = ''
  try {
    await session.logout()
  } catch {
    error.value = '退出登录失败，请重试。'
  }
}

function clearExport(): void {
  exportRequest?.abort()
  exportRequest = undefined
  exporting.value = false
  exportNotice.value = ''
  exportError.value = ''
}

watch(() => session.user?.id, clearExport, { flush: 'sync' })
onBeforeUnmount(() => {
  password.value = ''
  clearExport()
})
</script>

<style scoped>
.account-page > :not(.workspace-header) { width: 100%; max-width: 34rem; }
.account-content { display: grid; gap: var(--sp-3); min-width: 0; }
.account-page .workspace-header { justify-content: flex-start; }
h1, h2, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
.account-card { display: grid; gap: var(--sp-3); min-width: 0; padding: var(--sp-4);  }
label { display: grid; gap: var(--sp-1); font-weight: 650; }
label > input:not([type='checkbox']) { width: 100%; min-width: 0; padding: 0 var(--sp-3); }
.show-password { display: flex; align-items: center; gap: var(--sp-2); min-height: var(--h-control); color: var(--c-ink-2); cursor: pointer; font-weight: 500; }
.notice, .error { padding: var(--sp-2) var(--sp-3); border-radius: var(--r-control); }
.notice { background: var(--c-selected); color: var(--c-primary); }
.error { background: var(--c-red-bg); color: var(--c-red); }
.account-identity, .capabilities li { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-2); min-width: 0; }
.account-identity strong { font-size: var(--fs-section); overflow-wrap: anywhere; }
.account-identity p, .capabilities p { color: var(--c-ink-2); }
.role, .capabilities span { padding: 0 var(--sp-2); border-radius: var(--r-control); background: var(--c-bg); color: var(--c-ink-2); white-space: nowrap; }
.role { background: var(--c-selected); color: var(--c-primary); }
.capabilities { display: grid; padding: 0; list-style: none; }
.capabilities li { padding: var(--sp-2) 0; border-bottom: 1px solid var(--c-line); }
.capabilities span.available { color: var(--c-green); background: var(--c-green-bg); }
.data-actions { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.data-guide > summary { color: var(--c-ink); font-weight: 650; cursor: pointer; }
.data-guide > summary:focus-visible { outline: none; box-shadow: var(--focus-ring); border-radius: var(--r-control); }
.data-guide > p { color: var(--c-ink-2); }
@media (prefers-reduced-motion: no-preference) {
  .account-layout-enter-active { transition: opacity 200ms var(--ease-arrive), transform 260ms var(--ease-arrive); }
  .account-layout-leave-active { transition: opacity 130ms var(--ease-leave), transform 130ms var(--ease-leave); }
  .account-layout-enter-from { opacity: 0; transform: translateY(8px); }
  .account-layout-leave-to { opacity: 0; transform: translateY(-4px); }
}
.control { justify-self: start; display: inline-flex; align-items: center; justify-content: center; gap: var(--sp-2); min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); font: inherit; text-decoration: none; cursor: pointer; }
.primary { border-color: var(--c-primary); background: var(--c-primary); color: var(--c-card); font-weight: 650; }
.primary:hover:not(:disabled) { background: var(--c-primary-hover); }
.control:disabled { border-color: var(--c-line); background: var(--c-disabled); color: var(--c-ink-2); }
.control:focus-visible, input:focus-visible { outline: none; box-shadow: var(--focus-ring); }
form .primary { width: 100%; }
</style>
