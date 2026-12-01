<template>
  <section class="workbench">
    <header class="page-head">
      <p class="kicker">填一次 · 四段一起生成</p>
      <h1 class="title">出海四项报告</h1>
      <p class="desc">
        平台是「在哪个渠道卖」，站点是「卖给哪个国家或地区」。两件事分开选，报告才不会泛泛而谈。
      </p>
    </header>

    <div class="entry-cards" role="group" aria-label="填表方式">
      <button
        v-for="entry in ENTRIES"
        :key="entry.key"
        type="button"
        class="entry-card"
        :class="{ active: mode === entry.key }"
        :aria-pressed="mode === entry.key"
        @click="mode = entry.key"
      >
        <span class="entry-title">{{ entry.title }}</span>
        <span class="entry-desc">{{ entry.desc }}</span>
      </button>
    </div>

    <IntentFill v-if="mode === 'intent'" :model-value="info" @apply="onIntentApply" />
    <PhotoFill v-if="mode === 'photo'" :model-value="info" @apply="onPhotoApply" />

    <div class="form-card">
      <h2 class="card-title">产品资料</h2>
      <div v-if="aiFieldLabels.length" class="ai-banner" role="status">
        <span v-for="label in aiFieldLabels" :key="label" class="ai-chip">
          {{ label }} · AI 推测，请确认
        </span>
      </div>
      <ProductForm v-model="info" :submitting="submitting" @submit="onSubmit" />
      <p v-if="error" class="submit-error" role="alert">{{ error }}</p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '@/api/client'
import { createTask, type TaskInfo } from '@/api/endpoints/tasks'
import IntentFill from '@/components/fill/IntentFill.vue'
import PhotoFill from '@/components/fill/PhotoFill.vue'
import ProductForm from '@/components/workbench/ProductForm.vue'
import { usePrefillStore } from '@/stores/prefill'
import { useTaskStore } from '@/stores/task'

type FillMode = 'manual' | 'intent' | 'photo'
type FillField = keyof TaskInfo

const ENTRIES: { key: FillMode; title: string; desc: string }[] = [
  { key: 'manual', title: '手动填写', desc: '逐项填写产品资料' },
  { key: 'intent', title: '一句话填表', desc: '说一句，自动识别填入' },
  { key: 'photo', title: '拍照填表', desc: '上传产品图，对比确认后写入' },
]

const FIELD_LABELS: Record<FillField, string> = {
  product: '产品名称',
  selling_points: '核心卖点',
  params: '产品参数',
  category: '产品种类',
  platform: '目标平台',
  market: '目标站点',
  languages: '目标语言',
}

const router = useRouter()
const taskStore = useTaskStore()
const prefillStore = usePrefillStore()

const mode = ref<FillMode>('manual')
const info = ref<TaskInfo>({
  product: '',
  selling_points: '',
  params: '',
  category: '',
  platform: '',
  market: '',
  languages: [],
})
const submitting = ref(false)
const error = ref('')

/** AI 写入的字段及其写入值：值被改动即视为用户确认过，摘除黄标。 */
const aiMarked = ref<Partial<Record<FillField, string>>>({})

const aiFieldLabels = computed(() =>
  (Object.keys(aiMarked.value) as FillField[]).map((key) => FIELD_LABELS[key]),
)

function serialize(value: unknown): string {
  return Array.isArray(value) ? value.join('|') : String(value ?? '')
}

function markAi(patch: Partial<TaskInfo>, fields: FillField[]): void {
  const next = { ...info.value, ...patch }
  info.value = next
  const marked = { ...aiMarked.value }
  for (const key of fields) marked[key] = serialize(next[key])
  aiMarked.value = marked
}

watch(info, (next) => {
  const keys = Object.keys(aiMarked.value) as FillField[]
  if (!keys.length) return
  const kept = keys.filter((key) => serialize(next[key]) === aiMarked.value[key])
  if (kept.length === keys.length) return
  const marked: Partial<Record<FillField, string>> = {}
  for (const key of kept) marked[key] = aiMarked.value[key]
  aiMarked.value = marked
})

function onIntentApply(value: TaskInfo, aiFields: FillField[]): void {
  markAi(value, aiFields)
}

function onPhotoApply(fields: Partial<TaskInfo>, aiFields: FillField[]): void {
  markAi(fields, aiFields)
}

async function onSubmit(values: TaskInfo): Promise<void> {
  if (submitting.value) return
  error.value = ''
  submitting.value = true
  try {
    const { task } = await createTask({
      product: values.product.trim(),
      selling_points: values.selling_points.trim() || undefined,
      params: values.params.trim() || undefined,
      category: values.category || undefined,
      platform: values.platform || undefined,
      market: values.market || undefined,
      languages: values.languages.length ? values.languages : undefined,
    })
    taskStore.setTask(task)
    await router.push(`/report/${task.id}`)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '生成失败，请稍后重试'
  } finally {
    submitting.value = false
  }
}

/**
 * Ask 预填：合并到表单、标记为 AI 推测并自动生成；消费后立即清空，避免切回本页时重复生成。
 */
function applyPrefill(): void {
  if (!prefillStore.active) return
  const prefill = prefillStore.get()
  prefillStore.clear()
  if (!prefill || !prefill.product.trim()) return
  const fields = (Object.keys(FIELD_LABELS) as FillField[]).filter((key) => {
    const value = prefill[key]
    return Array.isArray(value) ? value.length > 0 : Boolean(value.trim())
  })
  markAi(prefill, fields)
  void onSubmit(info.value)
}

watch(
  () => prefillStore.active,
  (active) => {
    if (active) applyPrefill()
  },
  { immediate: true },
)
</script>

<style scoped>
.workbench {
  display: flex;
  flex-direction: column;
  gap: var(--sp-6);
  max-width: 860px;
}

.page-head {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.kicker {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-title);
  line-height: var(--lh-title);
}

.desc {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.entry-cards {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--sp-3);
}

.entry-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  padding: var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  text-align: left;
  cursor: pointer;
}

.entry-card:hover {
  border-color: var(--c-input-line);
}

.entry-card.active {
  border-color: var(--c-primary);
  background: var(--c-selected);
}

.entry-card:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.entry-title {
  font-weight: 600;
}

.entry-desc {
  color: var(--c-ink-2);
}

.form-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  padding: var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.card-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.ai-banner {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-yellow-bg);
}

.ai-chip {
  color: var(--c-yellow);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.submit-error {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

@media (max-width: 767px) {
  .entry-cards {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>