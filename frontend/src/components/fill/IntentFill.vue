<template>
  <section class="intent-fill bento-card" :class="{ 'is-busy': parsing }">
    <h3 class="fill-title">一句话填表</h3>
    <p class="fill-hint">用一句话说明要卖什么、卖给谁，识别后只填入识别出的字段，其余保留原值。</p>

    <div class="intent-row">
      <input
        v-model="text"
        class="control"
        type="text"
        aria-label="用一句话描述产品和目标市场"
        placeholder="例如：卖 12 小时保温的不锈钢杯到美国亚马逊"
        @keyup.enter="onParse"
      />
      <button type="button" class="btn-primary" :disabled="parsing || !text.trim()" @click="onParse">
        {{ parsing ? '解析中…' : '解析并填入' }}
      </button>
    </div>

    <p v-if="error" class="fill-error" role="alert">{{ error }}</p>

    <p v-if="result?.note" class="fill-note">{{ result.note }}</p>

    <p v-if="inferredLabels.length" class="fill-inferred" role="status" aria-live="polite">
      🤖 已按语义推断：{{ inferredLabels.join('、') }}
    </p>

    <p v-if="missingLabels.length" class="fill-missing" role="status" aria-live="polite">
      还需要补充：{{ missingLabels.join('、') }}
    </p>

    <p v-if="isConsult" class="fill-consult">
      <span>这句话更像咨询而不是填表。</span>
      <a class="action-button" href="#/ask">去自由问答 <AppIcon name="arrow" /></a>
    </p>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { ApiError } from '@/api/client'
import { parseIntent, type IntentResult } from '@/api/endpoints/intent'
import type { TaskInfo } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'

const MAX_LANGUAGES = 3

type FillField = keyof TaskInfo

const FIELD_LABELS: Record<FillField, string> = {
  product: '产品名称',
  selling_points: '核心卖点',
  params: '产品参数',
  category: '产品种类',
  platform: '目标平台',
  market: '目标站点',
  languages: '目标语言',
}

const props = defineProps<{ modelValue: TaskInfo }>()
const emit = defineEmits<{
  (e: 'apply', value: TaskInfo, aiFields: FillField[]): void
}>()

const text = ref('')
const parsing = ref(false)
const error = ref('')
const result = ref<IntentResult | null>(null)

const isConsult = computed(() => result.value?.intent === 'consult')

const inferredLabels = computed(() => {
  const labels = (result.value?.inferred ?? []).map(labelOf).filter((label): label is string => !!label)
  return [...new Set(labels)]
})

const missingLabels = computed(() => {
  if (!result.value || isConsult.value) return []
  const missing = (Object.keys(FIELD_LABELS) as FillField[]).filter(
    (key) => !hasValue(result.value!, key),
  )
  return missing.map((key) => FIELD_LABELS[key])
})

function labelOf(name: string): string | null {
  if (name in FIELD_LABELS) return FIELD_LABELS[name as FillField]
  const hit = Object.values(FIELD_LABELS).find((label) => label === name)
  return hit ?? null
}

function hasValue(res: IntentResult, key: FillField): boolean {
  if (key === 'languages') return (res.languages ?? []).filter(Boolean).length > 0
  const value = res[key]
  return typeof value === 'string' && value.trim().length > 0
}

function buildPatch(res: IntentResult): { patch: Partial<TaskInfo>; fields: FillField[] } {
  const patch: Partial<TaskInfo> = {}
  const fields: FillField[] = []
  const str = (key: 'product' | 'selling_points' | 'params' | 'category' | 'platform' | 'market') => {
    const value = (res[key] ?? '').trim()
    if (!value) return
    patch[key] = value
    fields.push(key)
  }
  str('product')
  str('selling_points')
  str('params')
  str('category')
  str('platform')
  str('market')

  const languages = (res.languages ?? []).filter(Boolean).slice(0, MAX_LANGUAGES)
  if (languages.length) {
    patch.languages = languages
    fields.push('languages')
  }
  return { patch, fields }
}

async function onParse(): Promise<void> {
  const value = text.value.trim()
  if (!value || parsing.value) return
  parsing.value = true
  error.value = ''
  try {
    const res = await parseIntent(value)
    result.value = res
    if (res.intent === 'consult') return
    const { patch, fields } = buildPatch(res)
    if (fields.length) emit('apply', { ...props.modelValue, ...patch }, fields)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '解析失败，请稍后重试'
  } finally {
    parsing.value = false
  }
}
</script>

<style scoped>
.intent-fill {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-4);
}

.is-busy {
  opacity: 0.75;
}

.fill-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.fill-hint {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.intent-row {
  display: flex;
  gap: var(--sp-3);
}

.control {
  flex: 1 1 auto;
  min-width: 0;
  min-height: var(--h-control);
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.control:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.btn-primary {
  flex: 0 0 auto;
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

.btn-primary:hover:not(:disabled) {
  background: var(--c-primary-hover);
}

.btn-primary:disabled {
  border-color: var(--c-disabled);
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.btn-primary:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.fill-error,
.fill-consult {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.fill-note,
.fill-inferred,
.fill-missing {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.fill-inferred {
  color: var(--c-primary);
}

.fill-consult {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

@media (max-width: 767px) {
  .intent-row {
    flex-direction: column;
  }
}
</style>
