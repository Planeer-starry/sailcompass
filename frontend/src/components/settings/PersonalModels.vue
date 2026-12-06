<template>
  <section class="personal-models bento-card" aria-labelledby="personal-models-title">
    <header>
      <h2 id="personal-models-title">个人 API</h2>
      <p>配置你自己的 OpenAI 兼容 API。可以分别设置文本、识图和生图模型。</p>
    </header>
    <p v-if="loading" role="status">正在读取个人模型配置…</p>
    <template v-else-if="!providers">
      <p class="error" role="alert">{{ error }}</p>
      <button type="button" class="control" @click="load">重试</button>
    </template>
    <template v-else>
      <div class="model-tabs" role="group" aria-label="模型能力">
        <button
          v-for="item in AI_CAPABILITIES" :key="item.key" type="button" class="control"
          :aria-pressed="active === item.key" :disabled="busy !== ''"
          @click="select(item.key)"
        >{{ item.label }}</button>
      </div>
      <form class="model-form" @submit.prevent="save">
        <div class="model-status">
          <p>{{ capability.description }}</p>
          <span :class="{ ready: current?.configured }">{{ current?.configured ? '已配置' : '未配置' }}</span>
        </div>
        <label>API 地址
          <input v-model.trim="draft.baseUrl" type="url" autocomplete="off" spellcheck="false" maxlength="2048"
            placeholder="https://api.example.com/v1" required :disabled="busy !== ''" />
        </label>
        <label>模型名称
          <input v-model.trim="draft.model" type="text" autocomplete="off" spellcheck="false" maxlength="160"
            placeholder="服务商提供的模型名" required :disabled="busy !== ''" />
        </label>
        <label>API 密钥
          <input v-model="draft.key" type="password" autocomplete="new-password" spellcheck="false" maxlength="2048"
            :required="keyRequired" :disabled="busy !== ''"
            :placeholder="keyRequired ? '输入 API 密钥' : '留空使用已保存的密钥'" />
        </label>
        <p v-if="current?.configured && addressChanged" class="hint">更改 API 地址时请提供对应的新密钥。</p>
        <p v-if="active === 'image'" class="hint">连通测试查询模型信息，不消耗生图次数。</p>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p v-if="notice" class="notice" role="status">{{ notice }}</p>
        <div class="actions">
          <button class="control primary" type="submit" :disabled="!!busy || !dirty">{{ busy === 'save' ? '正在保存…' : '保存配置' }}</button>
          <button v-if="current?.configured" class="control" type="button" :disabled="!!busy || dirty" @click="test">
            {{ busy === 'test' ? '测试中…' : '测试已保存配置' }}
          </button>
          <button v-if="current?.configured && !confirmRemoval" class="control" type="button" :disabled="!!busy" @click="confirmRemoval = true">移除配置</button>
        </div>
        <div v-if="confirmRemoval" class="remove-confirm">
          <p>移除{{ capability.label }}的配置和密钥？</p>
          <div class="actions">
            <button class="control danger" type="button" :disabled="!!busy" @click="remove">{{ busy === 'remove' ? '正在移除…' : '确认移除' }}</button>
            <button class="control" type="button" :disabled="!!busy" @click="confirmRemoval = false">取消</button>
          </div>
        </div>
      </form>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ApiError } from '@/api/client'
import { AI_CAPABILITIES, type AICapability } from '@/api/endpoints/account'
import {
  deletePersonalModel, getPersonalModels, savePersonalModel, testPersonalModel, type PersonalModelsResponse,
} from '@/api/endpoints/personalModels'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const owner = session.user?.id ?? ''
const controller = new AbortController()
const active = ref<AICapability>('text')
const providers = ref<PersonalModelsResponse['providers']>()
const loading = ref(false)
const busy = ref<'' | 'save' | 'test' | 'remove'>('')
const confirmRemoval = ref(false)
const error = ref('')
const notice = ref('')
const drafts = reactive({
  text: { baseUrl: '', model: '', key: '' },
  vision: { baseUrl: '', model: '', key: '' },
  image: { baseUrl: '', model: '', key: '' },
})
const capability = computed(() => AI_CAPABILITIES.find((item) => item.key === active.value)!)
const current = computed(() => providers.value?.[active.value])
const draft = computed(() => drafts[active.value])
const addressChanged = computed(() => draft.value.baseUrl !== (current.value?.base_url ?? ''))
const keyRequired = computed(() => !current.value?.configured || addressChanged.value)
const dirty = computed(() => addressChanged.value || draft.value.model !== (current.value?.model ?? '') || !!draft.value.key)

function resetDraft(kind: AICapability): void {
  const saved = providers.value?.[kind]
  drafts[kind] = { baseUrl: saved?.base_url ?? '', model: saved?.model ?? '', key: '' }
}

function apply(response: PersonalModelsResponse): void {
  for (const { key } of AI_CAPABILITIES) {
    const model = response?.providers?.[key]
    if (!model || typeof model.base_url !== 'string' || typeof model.model !== 'string' || typeof model.configured !== 'boolean') {
      throw new Error('Invalid personal models')
    }
  }
  if (response.effective_ai) session.updatePersonalAI(owner, response.effective_ai)
  providers.value = response.providers
}

async function load(): Promise<void> {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const response = await getPersonalModels(controller.signal)
    if (controller.signal.aborted) return
    apply(response)
    for (const { key } of AI_CAPABILITIES) resetDraft(key)
  } catch (cause) {
    if (controller.signal.aborted) return
    error.value = cause instanceof ApiError && [404, 501].includes(cause.status)
      ? '当前服务尚未接通个人 API 配置。' : '个人 API 配置读取失败，请重试。'
  } finally {
    loading.value = false
  }
}

function select(kind: AICapability): void {
  active.value = kind
  confirmRemoval.value = false
  error.value = notice.value = ''
}

function validBase(value: string): boolean {
  try {
    const url = new URL(value)
    return url.protocol === 'https:' && !!url.hostname && !url.username && !url.password && !url.search && !url.hash
  } catch {
    return false
  }
}

async function save(): Promise<void> {
  if (busy.value || !dirty.value) return
  const kind = active.value
  const { baseUrl, model, key } = draft.value
  const secret = key.trim()
  error.value = notice.value = ''
  confirmRemoval.value = false
  if (!validBase(baseUrl) || !model || (keyRequired.value && !secret)) {
    error.value = '请填写有效的 HTTPS API 地址、模型名和所需的密钥。'
    return
  }
  busy.value = 'save'
  try {
    const response = await savePersonalModel(kind, {
      base_url: baseUrl, model, ...(secret ? { api_key: secret } : {}),
    }, controller.signal)
    if (controller.signal.aborted) return
    apply(response)
    resetDraft(kind)
    notice.value = '配置已保存。'
  } catch (cause) {
    if (!controller.signal.aborted) {
      error.value = cause instanceof ApiError && [400, 422].includes(cause.status)
        ? cause.message : '无法保存，请核对 API 地址和配置后重试。'
    }
  } finally {
    busy.value = ''
  }
}

async function test(): Promise<void> {
  if (busy.value || dirty.value || !current.value?.configured) return
  busy.value = 'test'
  error.value = notice.value = ''
  try {
    const response = await testPersonalModel(active.value, controller.signal)
    if (!controller.signal.aborted && response.ok) {
      notice.value = typeof response.latency_ms === 'number' ? `连通成功，耗时 ${response.latency_ms} ms。` : '连通成功。'
    } else if (!controller.signal.aborted) {
      error.value = '连通失败，请检查模型和密钥是否有效。'
    }
  } catch {
    if (!controller.signal.aborted) error.value = '连通失败，请检查模型和密钥是否有效。'
  } finally {
    busy.value = ''
  }
}

async function remove(): Promise<void> {
  if (busy.value || !confirmRemoval.value || !current.value?.configured) return
  const kind = active.value
  busy.value = 'remove'
  error.value = notice.value = ''
  try {
    const response = await deletePersonalModel(kind, controller.signal)
    if (controller.signal.aborted) return
    apply(response)
    resetDraft(kind)
    confirmRemoval.value = false
    notice.value = '已移除配置。'
  } catch {
    if (!controller.signal.aborted) error.value = '移除失败，请重试。'
  } finally {
    busy.value = ''
  }
}

onMounted(load)
onBeforeUnmount(() => {
  controller.abort()
  for (const { key } of AI_CAPABILITIES) drafts[key].key = ''
})
</script>

<style scoped>
.personal-models, .model-form { display: grid; gap: var(--sp-3); min-width: 0; }
.personal-models { padding: var(--sp-4);  }
.personal-models header { display: grid; gap: var(--sp-1); }
h2, p { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
header p, .hint, .model-status p { color: var(--c-ink-2); }
.model-tabs, .actions, .model-status { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.model-status { justify-content: space-between; }
.model-status span { padding-inline: var(--sp-2); border-radius: var(--r-control); background: var(--c-bg); color: var(--c-ink-2); }
.model-status .ready, .notice { background: var(--c-green-bg); color: var(--c-green); }
.error { background: var(--c-red-bg); color: var(--c-red); }
.notice, .error, .remove-confirm { padding: var(--sp-2) var(--sp-3); border-radius: var(--r-control); }
.remove-confirm { display: grid; gap: var(--sp-2); background: var(--c-bg); }
label { display: grid; gap: var(--sp-1); font-weight: 650; }
input { min-height: var(--h-control); min-width: 0; width: 100%; padding-inline: var(--sp-3); border: 1px solid var(--c-input-line); border-radius: var(--r-control); color: var(--c-ink); background: var(--c-card); font: inherit; }
.control { justify-self: start; min-height: var(--h-control); padding-inline: var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-ink); font: inherit; cursor: pointer; }
.control:hover:not(:disabled) { border-color: var(--c-primary); }
.control[aria-pressed="true"] { color: var(--c-primary); background: var(--c-selected); border-color: var(--c-primary); font-weight: 650; }
.control.primary { color: var(--c-card); background: var(--c-primary); border-color: var(--c-primary); }
.control.danger { color: var(--c-red); }
.control:disabled { background: var(--c-disabled); color: var(--c-ink-2); border-color: var(--c-line); cursor: default; }
.control:focus-visible, input:focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
