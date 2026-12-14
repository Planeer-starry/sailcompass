<template>
  <section class="settings" :class="{ 'workspace-readable': legacySettings }">
    <header class="workspace-header">
      <WorkspaceHeading feature="settings" title="设置">
        <p v-if="legacySettings">分别配置文本、识图、生图模型，并选择演示或真实运行模式。</p>
        <p v-else-if="session.status !== 'ready'">查看项目资源和账号偏好。</p>
        <p v-else-if="session.isAdmin">设置登录首页，管理平台账号和项目资源。</p>
        <p v-else-if="session.user">设置登录首页，配置个人模型，查看项目资源。</p>
        <p v-else>登录后可设置默认页面，查看账号可用的模型。</p>
      </WorkspaceHeading>
      <AccountDrawerTrigger v-if="session.status === 'ready'" class="action-button settings-action">
        <AppIcon name="user" /> {{ session.user ? '查看账号' : '前往登录' }}
      </AccountDrawerTrigger>
    </header>

    <section class="settings-links" :class="{ 'has-account': session.user }" aria-label="项目设置">
      <a v-if="session.isAdmin" class="settings-shortcut bento-card action-card" href="#/admin">
        <AppIcon name="shield" />
        <div><strong>后台管理</strong><p>管理账号、权益和平台模型。</p></div>
        <AppIcon name="chevron" />
      </a>
      <a v-if="session.user?.role === 'user'" class="settings-shortcut bento-card action-card" href="#/settings/personal-api">
        <AppIcon name="settings" />
        <div><strong>个人 API 配置</strong><p>设置文本、识图和生图模型。</p></div>
        <AppIcon name="chevron" />
      </a>
      <a class="settings-shortcut bento-card action-card" :href="'#' + skillsLink.to">
        <AppIcon :name="skillsLink.icon" />
        <div><strong>{{ skillsLink.label }}</strong><p>浏览内置技能和导入的 Skill。</p></div>
        <AppIcon name="chevron" />
      </a>
      <a class="settings-shortcut bento-card action-card" href="#/settings/compliance-rules">
        <AppIcon name="shield" />
        <div><strong>合规规则库</strong><p>{{ session.isAdmin ? '查看与管理合规检测规则。' : '查看检测词条和认证要求。' }}</p></div>
        <AppIcon name="chevron" />
      </a>
      <a class="settings-shortcut bento-card action-card" href="#/settings/compliance-watch">
        <AppIcon name="refresh" />
        <div><strong>合规变化 Agent</strong><p>{{ session.isAdmin ? '检查认证变化并同步知识库。' : '查看已有的认证变化记录。' }}</p></div>
        <AppIcon name="chevron" />
      </a>
    </section>

    <section v-if="session.user" class="mode bento-card entry-preference" aria-labelledby="entry-preference-title">
      <div>
        <h2 id="entry-preference-title" class="section-title">默认登录页面</h2>
        <p class="section-hint">偏好保存在当前浏览器，仅对这个账号生效。</p>
      </div>
      <FieldSelect :model-value="entryPage" :options="entryOptions" label="默认登录页面" @update:model-value="updateEntry" />
      <p v-if="entryNotice" class="mode-notice" role="status">{{ entryNotice }}</p>
    </section>

    <LoadingState v-if="session.status === 'checking'" text="正在确认账号状态…" />
    <ErrorState v-else-if="session.status === 'error'" message="暂时无法读取账号设置。" @retry="session.restore()" />
    <section v-else-if="!legacySettings" class="mode bento-card account-mode" aria-labelledby="account-mode-title">
      <div>
        <h2 id="account-mode-title" class="section-title">账号与 AI</h2>
        <p v-if="session.user" class="section-hint">
          {{ session.isAdmin ? '管理员使用平台配置的模型。' : '可在个人 API 配置中分别设置三类模型。' }}
        </p>
        <p v-else class="section-hint">尚未登录，可先使用内置示例体验报告流程。</p>
      </div>
      <dl v-if="session.user && session.session" class="capability-list">
        <div v-for="item in AI_CAPABILITIES" :key="item.key">
          <dt>{{ item.label }}</dt>
          <dd :class="{ available: session.session?.ai[item.key] }">{{ session.session?.ai[item.key] ? '可用' : '暂未开通' }}</dd>
        </div>
      </dl>
    </section>
    <template v-else>
      <p v-if="store.managed" class="managed-note" role="status">模型由服务端统一配置</p>

      <LoadingState v-if="bootstrapping" text="正在读取模型配置…" />
      <ErrorState
        v-else-if="!store.loaded && store.error"
        :message="store.error"
        @retry="load"
      />
      <template v-else>
        <section class="mode bento-card" aria-labelledby="mode-title">
          <div class="mode-head">
            <h2 id="mode-title" class="section-title">运行模式</h2>
            <p class="section-hint">演示模式使用内置示例数据；正常模式调用下方配置的真实模型。</p>
          </div>
          <div class="mode-switch" role="group" aria-label="运行模式">
            <button
              v-for="option in MODE_OPTIONS"
              :key="option.value"
              type="button"
              class="mode-option"
              :class="{ 'mode-option--active': store.mode === option.value }"
              :aria-pressed="store.mode === option.value"
              @click="switchMode(option.value)"
            >
              {{ option.label }}
            </button>
          </div>
          <p v-if="modeNotice" class="mode-notice" role="status">{{ modeNotice }}</p>
        </section>

        <section
          v-for="provider in PROVIDERS"
          :key="provider.key"
          class="provider bento-card"
          :data-provider="provider.key"
        >
          <header class="provider-head">
            <h2 class="provider-title">{{ provider.label }}</h2>
            <p class="provider-desc">{{ provider.desc }}</p>
          </header>

          <dl class="provider-meta">
            <div class="meta-row">
              <dt>服务端地址</dt>
              <dd class="provider-host">{{ store.providers[provider.key].base_url_host || '未配置' }}</dd>
            </div>
            <div class="meta-row">
              <dt>服务端模型</dt>
              <dd class="provider-server-model">{{ store.providers[provider.key].model || '未配置' }}</dd>
            </div>
            <div class="meta-row">
              <dt>状态</dt>
              <dd>{{ store.providers[provider.key].configured ? '已配置' : '未配置' }}</dd>
            </div>
          </dl>

          <div class="fields">
            <label class="field">
              <span class="field-label">接口地址</span>
              <input
                v-model="forms[provider.key].baseUrl"
                class="provider-base-url"
                type="text"
                inputmode="url"
                autocomplete="off"
                placeholder="https://api.example.com/v1"
                :disabled="store.managed"
              />
            </label>

            <div class="field">
              <label class="field-label" :for="`api-key-${provider.key}`">API 密钥</label>
              <span class="key-row">
                <input
                  :id="`api-key-${provider.key}`"
                  :value="store.apiKeys[provider.key]"
                  class="provider-api-key"
                  :type="showKeys[provider.key] ? 'text' : 'password'"
                  autocomplete="off"
                  placeholder="仅存当前浏览器会话"
                  :disabled="store.managed"
                  @input="onKeyInput(provider.key, $event)"
                />
                <button
                  type="button"
                  class="key-toggle"
                  :disabled="store.managed"
                  :aria-label="showKeys[provider.key] ? '隐藏密钥' : '显示密钥'"
                  @click="showKeys[provider.key] = !showKeys[provider.key]"
                >
                  {{ showKeys[provider.key] ? '隐藏' : '显示' }}
                </button>
              </span>
            </div>

            <label class="field">
              <span class="field-label">模型名称</span>
              <input
                v-model="forms[provider.key].model"
                class="provider-model-input"
                type="text"
                autocomplete="off"
                placeholder="例如 gpt-4o-mini"
                :disabled="store.managed"
              />
            </label>
          </div>

          <button
            type="button"
            class="test-btn"
            :disabled="store.managed || testState[provider.key].phase === 'loading'"
            @click="runTest(provider.key)"
          >
            测试连通
          </button>

          <div class="test-state" :data-phase="testState[provider.key].phase">
            <LoadingState v-if="testState[provider.key].phase === 'loading'" text="检测中…" />
            <SuccessState
              v-else-if="testState[provider.key].phase === 'success'"
              :text="successText(testState[provider.key])"
            />
            <ErrorState
              v-else-if="testState[provider.key].phase === 'error'"
              :message="testState[provider.key].error || '连通失败'"
              @retry="runTest(provider.key)"
            />
            <EmptyState
              v-else
              title="未测试"
              :desc="
                store.managed
                  ? '托管模式下由服务端统一验证连通性'
                  : '填写表单后点「测试连通」验证配置可用'
              "
            />
          </div>
        </section>
      </template>
    </template>
  </section>
</template>

<script setup lang="ts">
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import { computed, reactive, ref, watch } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'
import AccountDrawerTrigger from '@/components/layout/AccountDrawerTrigger.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import SuccessState from '@/components/common/SuccessState.vue'
import { skillsLink } from '@/components/layout/navLinks'
import { entryOptions, readEntryPreference, saveEntryPreference } from '@/router/loginDestination'
import { AI_CAPABILITIES } from '@/api/endpoints/account'
import type { ProviderKey } from '@/api/endpoints/settings'
import { useSessionStore } from '@/stores/session'
import { useSettingsStore, type SettingsMode } from '@/stores/settings'

interface ProviderMeta {
  key: ProviderKey
  label: string
  desc: string
}

interface TestState {
  phase: 'idle' | 'loading' | 'success' | 'error'
  latency?: number
  error?: string
}

const PROVIDERS: ProviderMeta[] = [
  { key: 'text', label: '文本模型', desc: '市场洞察、上架文案、合规体检、交叉质检与问答' },
  { key: 'vision', label: '识图模型', desc: '拍照识别产品名称、卖点与规格' },
  { key: 'image', label: '生图模型', desc: '商品主图、细节图与场景图' },
]

const MODE_OPTIONS: { value: SettingsMode; label: string }[] = [
  { value: 'demo', label: '演示模式' },
  { value: 'normal', label: '正常模式' },
]

const store = useSettingsStore()
const session = useSessionStore()
const legacySettings = computed(() => session.status === 'idle' || session.status === 'unavailable')

const bootstrapping = ref(true)
const modeNotice = ref('')
const entryPage = ref<ReturnType<typeof readEntryPreference>>('home')
const entryNotice = ref('')
watch(() => session.user?.id, owner => {
  entryPage.value = owner ? readEntryPreference(owner) : 'home'
  entryNotice.value = ''
}, { immediate: true })

function updateEntry(value: typeof entryPage.value) {
  if (value === entryPage.value || !session.user) return
  if (saveEntryPreference(session.user.id, value)) {
    entryPage.value = value
    entryNotice.value = '已保存登录偏好。'
  } else entryNotice.value = '浏览器未能保存登录偏好。'
}

function emptyForms(): Record<ProviderKey, { baseUrl: string; model: string }> {
  return {
    text: { baseUrl: '', model: '' },
    vision: { baseUrl: '', model: '' },
    image: { baseUrl: '', model: '' },
  }
}

function emptyTests(): Record<ProviderKey, TestState> {
  return {
    text: { phase: 'idle' },
    vision: { phase: 'idle' },
    image: { phase: 'idle' },
  }
}

const forms = reactive(emptyForms())
const showKeys = reactive<Record<ProviderKey, boolean>>({ text: false, vision: false, image: false })
const testState = reactive(emptyTests())

function onKeyInput(key: ProviderKey, event: Event): void {
  store.setApiKey(key, (event.target as HTMLInputElement).value)
}

function successText(state: TestState): string {
  return state.latency === undefined ? '连通成功' : `延迟 ${state.latency}ms`
}

async function load(): Promise<void> {
  bootstrapping.value = true
  await store.load(true)
  if (store.loaded) {
    for (const { key } of PROVIDERS) forms[key].model = store.providers[key].model
  }
  bootstrapping.value = false
}

async function runTest(key: ProviderKey): Promise<void> {
  if (store.managed) return
  const state = testState[key]
  state.phase = 'loading'
  state.latency = undefined
  state.error = undefined
  const result = await store.test(forms[key].baseUrl, store.apiKeys[key], forms[key].model)
  if (result.ok) {
    state.phase = 'success'
    state.latency = result.latency_ms
  } else {
    state.phase = 'error'
    state.error = result.error || '连通失败'
  }
}

function switchMode(mode: SettingsMode): void {
  if (store.mode === mode) return
  store.setMode(mode)
  modeNotice.value = '已切换，刷新页面生效'
}

watch(legacySettings, (legacy) => { if (legacy) void load() }, { immediate: true })
</script>

<style scoped>
.settings { container-type: inline-size; }
.mode.entry-preference { display: grid; gap: var(--sp-3); grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: center; }
.entry-preference .mode-notice { grid-column: 1 / -1; }
@media (max-width: 600px) { .mode.entry-preference { grid-template-columns: minmax(0, 1fr); } }

.settings-action { align-self: center; }
.capability-list {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--sp-2); margin: 0;
}
.capability-list > div { display: grid; gap: 3px; padding: 10px 14px; background: var(--glacier-page); border-radius: 10px; }
.capability-list dt { color: var(--c-ink); font-weight: 650; }
.capability-list dd { margin: 0; color: var(--c-ink-2); font-size: 13px; }
.capability-list .available { color: var(--c-green); }
@container (min-width: 540px) {
  .settings-links.has-account { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@container (min-width: 990px) {
  .settings-links.has-account { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .settings-links.has-account .settings-shortcut { padding-inline: 16px; gap: 9px; }
}
@container (min-width: 720px) {
  .mode.account-mode:has(.capability-list) {
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: center;
  }
}
@container (max-width: 420px) {
  .capability-list { grid-template-columns: 1fr; }
  .capability-list > div { display: flex; align-items: center; justify-content: space-between; }
}

.managed-note {
  margin: 0;
  padding: var(--sp-3) var(--sp-4);
  border: 1px solid var(--c-line);
  border-left: 3px solid var(--c-primary);
  border-radius: var(--r-card);
  background: var(--c-selected);
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.mode,
.provider {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-4);

  min-width: 0;
}

.settings-links {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr));
  gap: var(--bento-gap);
}
.settings-shortcut {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--sp-3);
  padding: var(--bento-padding);
  color: var(--c-ink);
  text-decoration: none;
}
.settings-shortcut > .app-icon { color: var(--c-primary); }
.settings-shortcut p { margin: 0; color: var(--c-ink-2); font-size: 13px; }
.settings-shortcut:focus-visible { outline: none; box-shadow: var(--focus-ring); }

.section-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.section-hint {
  margin: var(--sp-1) 0 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.mode-switch {
  display: inline-flex;
  align-self: flex-start;
  max-width: 100%;
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  overflow: hidden;
}

.mode-option {
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: none;
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  cursor: pointer;
}

.mode-option:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.mode-option--active {
  background: var(--c-primary);
  color: var(--c-card);
  font-weight: 600;
}

.mode-notice {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.provider-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section-m);
  line-height: var(--lh-section-m);
}

.provider-desc {
  margin: var(--sp-1) 0 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.provider-meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-1) var(--sp-4);
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  background: var(--c-bg);
  border-radius: var(--r-control);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.meta-row {
  display: flex;
  gap: var(--sp-2);
  min-width: 0;
}

.meta-row dt {
  color: var(--c-ink-2);
}

.meta-row dd {
  margin: 0;
  color: var(--c-ink);
  overflow-wrap: anywhere;
}

.fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: var(--sp-3);
  min-width: 0;
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  min-width: 0;
}

.field-label {
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.provider-base-url,
.provider-api-key,
.provider-model-input {
  width: 100%;
  min-width: 0;
  min-height: var(--h-control);
  padding: 0 var(--sp-3);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
}

.provider-base-url:focus-visible,
.provider-api-key:focus-visible,
.provider-model-input:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.provider-base-url:disabled,
.provider-api-key:disabled,
.provider-model-input:disabled {
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.key-row {
  display: flex;
  gap: var(--sp-2);
  min-width: 0;
}

.key-row .provider-api-key {
  flex: 1 1 auto;
}

.key-toggle {
  flex: 0 0 auto;
  min-height: var(--h-control);
  padding: 0 var(--sp-3);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  cursor: pointer;
}

.key-toggle:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.key-toggle:disabled {
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.test-btn {
  align-self: flex-start;
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-primary);
  border-radius: var(--r-control);
  background: var(--c-primary);
  color: var(--c-card);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  cursor: pointer;
}

.test-btn:hover:enabled {
  background: var(--c-primary-hover);
}

.test-btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.test-btn:disabled {
  border-color: var(--c-line);
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.test-state {
  min-width: 0;
}

@media (max-width: 767px) {
  .fields {
    grid-template-columns: 1fr;
  }

  .mode-switch {
    align-self: stretch;
    flex-direction: column;
  }
}
</style>
