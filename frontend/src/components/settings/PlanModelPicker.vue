<template>
  <section class="plan-models bento-card" aria-labelledby="plan-models-title">
    <header class="model-heading">
      <span class="model-emblem"><AppIcon name="spark" /></span>
      <div>
        <h2 id="plan-models-title">选择 AI 模型</h2>
        <p>为文本、识图和生图分别选择平台提供的模型。</p>
      </div>
    </header>

    <div v-if="!owner || phase !== 'ready'" class="model-state bento-inset">
      <template v-if="!owner">
        <p v-if="session.status === 'checking' || session.status === 'idle'" role="status">正在确认账号…</p>
        <template v-else>
          <p>登录后可查看账号可用的 AI 模型。</p>
          <RouterLink class="action-button action-button--primary" :to="{ name: 'Account', query: { from: 'plans' } }">
            <AppIcon name="user" /> 前往登录
          </RouterLink>
        </template>
      </template>
      <p v-else-if="phase === 'loading'" role="status">正在读取 AI 模型…</p>
      <p v-else-if="phase === 'locked'">开通专业版后可以选择平台 AI 模型。</p>
      <template v-else>
        <p role="status">{{ phase === 'unavailable' ? '专业版模型选择服务尚未接通。' : '暂时无法读取模型列表。' }}</p>
        <button type="button" class="action-button" @click="load"><AppIcon name="refresh" /> 重试</button>
      </template>
    </div>

    <form v-else-if="catalog" class="model-form" @submit.prevent="save">
      <div class="model-options">
        <div v-for="capability in AI_CAPABILITIES" :key="capability.key" class="model-option bento-inset">
          <label :for="'plan-model-' + capability.key">
            <AppIcon :name="icons[capability.key]" /> {{ capability.label }}
          </label>
          <p :id="'plan-model-hint-' + capability.key">{{ capability.description }}</p>
          <select :id="'plan-model-' + capability.key" v-model="draft[capability.key]"
            :aria-describedby="'plan-model-hint-' + capability.key" :disabled="saving || !catalog.options[capability.key].length">
            <option :value="null">使用默认配置</option>
            <option v-for="option in catalog.options[capability.key]" :key="option.id" :value="option.id">
              {{ option.label }}{{ option.provider_label ? ' · ' + option.provider_label : '' }}
            </option>
          </select>
          <small v-if="!catalog.options[capability.key].length">暂无可选平台模型</small>
        </div>
      </div>
      <div class="model-actions">
        <button type="submit" class="action-button action-button--primary" :disabled="!changed || saving">
          <AppIcon name="check" /> {{ saving ? '正在保存…' : '保存模型选择' }}
        </button>
        <p v-if="notice" class="model-notice" role="status">{{ notice }}</p>
      </div>
    </form>
    <p v-if="error" class="model-error" role="alert">{{ error }}</p>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ApiError } from '@/api/client'
import { AI_CAPABILITIES } from '@/api/endpoints/account'
import { getPlanModels, savePlanModels, type PlanModelCatalog, type PlanModelSelections } from '@/api/endpoints/planModels'
import AppIcon from '@/components/common/AppIcon.vue'
import { useSessionStore } from '@/stores/session'

const { owner } = defineProps<{ owner?: string }>()
const session = useSessionStore()
const controller = new AbortController()
const icons = { text: 'chat', vision: 'camera', image: 'image' } as const
const phase = ref<'loading' | 'ready' | 'locked' | 'unavailable' | 'error'>('loading')
const catalog = ref<PlanModelCatalog>()
const draft = ref<PlanModelSelections>({ text: null, vision: null, image: null })
const error = ref('')
const notice = ref('')
const saving = ref(false)
const changed = computed(() => AI_CAPABILITIES.some(({ key }) => draft.value[key] !== catalog.value?.selections[key]))

function validSelections(selections: PlanModelSelections, options: PlanModelCatalog['options']): boolean {
  return AI_CAPABILITIES.every(({ key }) =>
    selections?.[key] === null || options?.[key]?.some((option) => option.id === selections?.[key]),
  )
}

async function load(): Promise<void> {
  if (!owner) return
  phase.value = 'loading'
  error.value = ''
  notice.value = ''
  try {
    const result = await getPlanModels(controller.signal)
    if (typeof result?.can_select !== 'boolean') throw new Error('Invalid model access')
    if (controller.signal.aborted) return
    if (!result.can_select) {
      phase.value = 'locked'
      return
    }
    if (!AI_CAPABILITIES.every(({ key }) => Array.isArray(result.options?.[key])
      && result.options[key].every((model) => typeof model?.id === 'string' && !!model.id && typeof model.label === 'string'))
      || !validSelections(result.selections, result.options)) throw new Error('Invalid model catalog')
    catalog.value = result
    draft.value = { ...result.selections }
    phase.value = 'ready'
  } catch (cause) {
    if (controller.signal.aborted) return
    const status = cause instanceof ApiError ? cause.status : 0
    phase.value = [404, 501].includes(status) ? 'unavailable' : status === 403 ? 'locked' : 'error'
  }
}

async function save(): Promise<void> {
  if (!owner || session.user?.id !== owner || phase.value !== 'ready' || !catalog.value || !changed.value || saving.value) return
  const options = catalog.value.options
  saving.value = true
  error.value = ''
  notice.value = ''
  try {
    const result = await savePlanModels(draft.value, controller.signal)
    if (!validSelections(result?.selections, options)) throw new Error('Invalid saved model selections')
    if (controller.signal.aborted) return
    catalog.value = { ...catalog.value, selections: result.selections }
    draft.value = { ...result.selections }
    notice.value = '已保存 AI 模型选择。'
  } catch (cause) {
    if (controller.signal.aborted) return
    const status = cause instanceof ApiError ? cause.status : 0
    if (status === 403) phase.value = 'locked'
    if ([404, 501].includes(status)) phase.value = 'unavailable'
    if ([409, 422].includes(status)) {
      await load()
      error.value = '可用模型配置已变化，请重新选择。'
    } else {
      error.value = status === 401 ? '登录状态已失效，请重新登录。'
        : status === 403 ? '当前账号没有模型选择权限。' : '未能确认保存，请稍后再试。'
    }
  } finally {
    saving.value = false
  }
}

onMounted(load)
onBeforeUnmount(() => controller.abort())
</script>

<style scoped>
.plan-models { display: grid; gap: var(--sp-4); padding: var(--bento-padding); }
h2, p { margin: 0; }
h2 { color: var(--c-ink); font-size: var(--fs-section); line-height: var(--lh-section); }
p, small { color: var(--c-ink-2); }
.model-heading, .model-state, .model-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-3); }
.model-emblem { display: grid; place-items: center; flex: none; width: 44px; aspect-ratio: 1; border-radius: 13px; background: var(--c-selected); color: var(--c-primary); font-size: 19px; }
.model-state { justify-content: space-between; padding: var(--sp-3); }
.model-form { display: grid; gap: var(--sp-3); }
.model-options { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr)); gap: var(--sp-3); }
.model-option { display: grid; align-content: start; min-width: 0; gap: var(--sp-2); padding: var(--sp-3); }
.model-option label { display: flex; align-items: center; gap: var(--sp-2); color: var(--c-ink); font-weight: 700; }
.model-option .app-icon { color: var(--c-primary); }
.model-option p { font-size: 13px; }
.model-option select { width: 100%; min-width: 0; min-height: var(--h-control); padding: 0 var(--sp-2); border: 1px solid var(--c-input-line); border-radius: var(--r-control); background: var(--surface-glass); color: var(--c-ink); font: inherit; }
.model-option select:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.model-error { color: var(--c-red); }
.model-notice { color: var(--c-green); }
@media (prefers-reduced-motion: no-preference) {
  .plan-models { animation: panel-arrival var(--motion-enter); }
}
</style>
