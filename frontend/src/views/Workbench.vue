<template>
  <section class="workbench">
    <header class="page-head">
      <h1 class="title">出海四项报告</h1>
      <p class="desc">
        填好产品资料后生成报告，审阅内容并处理合规风险即可导出。
      </p>
    </header>

    <ol class="workbench-steps" aria-label="报告流程">
      <li aria-current="step"><AppIcon name="edit" /> 填写资料</li>
      <li><AppIcon name="spark" /> 生成报告</li>
      <li><AppIcon name="shield" /> 审阅并导出</li>
    </ol>

    <div class="workbench-layout">
      <div class="workbench-main">
        <section aria-labelledby="fill-method-title">
          <div class="method-head">
            <h2 id="fill-method-title" class="card-title">选择填表方式</h2>
            <button type="button" class="example-button" @click="applyExample">
              <AppIcon name="spark" /> 填入示例
            </button>
          </div>
          <p v-if="exampleNotice" class="example-note" role="status">{{ exampleNotice }}</p>
          <div class="entry-cards" role="group" aria-labelledby="fill-method-title">
            <button
              v-for="entry in FILL_ENTRIES"
              :key="entry.key"
              type="button"
              class="entry-card"
              :class="{ active: mode === entry.key }"
              :aria-pressed="mode === entry.key"
              @click="mode = entry.key"
            >
              <AppIcon class="entry-icon" :name="entry.icon" />
              <span class="entry-title">{{ entry.title }}</span>
              <span class="entry-desc">{{ entry.description }}</span>
            </button>
          </div>
        </section>

        <IntentFill v-if="mode === 'intent'" :model-value="info" @apply="onIntentApply" />
        <PhotoFill v-if="mode === 'photo'" :model-value="info" initial-source="table" @apply="onPhotoApply" />

        <section class="form-card" aria-labelledby="product-form-title">
          <div class="form-head">
            <h2 id="product-form-title" class="card-title">产品资料</h2>
            <button v-if="productReady" type="button" class="example-button" @click="importIntoComparison">
              <AppIcon name="compare" /> 导入竞品对比
            </button>
            <span v-else class="required-note">仅产品名称必填</span>
          </div>
          <div v-if="aiFieldLabels.length" class="ai-banner" role="status">
            <span v-for="label in aiFieldLabels" :key="label" class="ai-chip">
              {{ label }} · AI 推测，请确认
            </span>
          </div>
          <ProductForm v-model="info" :submitting="submitting" @submit="onSubmit" />
          <p v-if="error" class="submit-error" role="alert">{{ error }}</p>
        </section>
      </div>

      <aside class="guide" aria-labelledby="guide-title">
        <div class="guide-status">
          <AppIcon :name="productReady ? 'check' : 'report'" />
          <h2 id="guide-title">资料检查</h2>
          <p>{{ productReady ? '产品名称已填，可以生成报告。' : '填写产品名称后即可生成报告。' }}</p>
        </div>
        <div class="guide-body">
          <div class="guide-progress">
            <span>选填资料</span>
            <strong>{{ optionalFilled }} / 6</strong>
          </div>
          <progress :value="optionalFilled" max="6" aria-label="已填写的选填资料"></progress>
          <dl>
            <div><dt>目标平台</dt><dd>{{ info.platform || '待选择' }}</dd></div>
            <div><dt>目标市场</dt><dd>{{ info.market || '待选择' }}</dd></div>
          </dl>
          <p>补充规格、平台和市场，有助于生成更具体的上架文案和合规建议。</p>
        </div>
      </aside>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '@/api/client'
import { createTask, type TaskInfo } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import IntentFill from '@/components/fill/IntentFill.vue'
import PhotoFill from '@/components/fill/PhotoFill.vue'
import ProductForm from '@/components/workbench/ProductForm.vue'
import { FILL_ENTRIES, type FillMode } from '@/components/workbench/fillEntries'
import { reportSection } from '@/data/dashboard'
import { useCatalogStore } from '@/stores/catalog'
import { usePrefillStore } from '@/stores/prefill'
import { useTaskStore } from '@/stores/task'

type FillField = keyof TaskInfo
const props = defineProps<{ initialMode?: unknown; initialCategory?: unknown; initialSection?: unknown }>()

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
const catalog = useCatalogStore()

const mode = ref<FillMode>('manual')
watch(
  () => props.initialMode,
  (value) => { mode.value = value === 'intent' || value === 'photo' ? value : 'manual' },
  { immediate: true },
)
const info = ref<TaskInfo>({
  product: '',
  selling_points: '',
  params: '',
  category: '',
  platform: '',
  market: '',
  languages: [],
})
watch([() => props.initialCategory, () => catalog.categories], ([category, available]) => {
  if (typeof category === 'string' && available.includes(category) && !info.value.category) {
    info.value.category = category
  }
}, { immediate: true })
const submitting = ref(false)
const error = ref('')
const exampleNotice = ref('')
const productReady = computed(() => Boolean(info.value.product.trim()))
const optionalFilled = computed(() => {
  const { selling_points, params, category, platform, market, languages } = info.value
  return [selling_points, params, category, platform, market].filter((value) => value.trim()).length
    + Number(languages.length > 0)
})

function importIntoComparison(): void {
  prefillStore.comparisonDraft = { ...info.value, languages: [...info.value.languages] }
  void router.push({ name: 'CompetitorCompare', query: { draft: '1' } })
}

function applyExample(): void {
  if (submitting.value) return
  const current = info.value
  if (productReady.value && optionalFilled.value === 6) {
    exampleNotice.value = '七项资料已填写，无需补入示例。'
    return
  }
  info.value = {
    product: current.product.trim() ? current.product : '316 不锈钢保温杯',
    selling_points: current.selling_points.trim() ? current.selling_points : '双层隔热、防漏杯盖、适合日常通勤',
    params: current.params.trim() ? current.params : '容量 500 mL，重量 280 g，杯身 316 不锈钢',
    category: current.category || '家居生活',
    platform: current.platform || 'Amazon',
    market: current.market || '美国',
    languages: current.languages.length ? current.languages : ['English'],
  }
  exampleNotice.value = '已用保温杯示例补齐空项，请核对后再生成。'
}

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
    const section = reportSection(props.initialSection)
    await router.push(section ? { name: 'ReportSection', params: { taskId: task.id, section } } : `/report/${task.id}`)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '生成失败，请稍后重试'
  } finally {
    submitting.value = false
  }
}

/**
 * 合并一次性预填并标记推测字段。调用方可要求先审阅资料再生成。
 */
function applyPrefill(): void {
  if (!prefillStore.active) return
  const prefill = prefillStore.get()
  const autoSubmit = prefillStore.autoSubmit
  prefillStore.clear()
  if (!prefill || !prefill.product.trim()) return
  const fields = (Object.keys(FIELD_LABELS) as FillField[]).filter((key) => {
    const value = prefill[key]
    return Array.isArray(value) ? value.length > 0 : Boolean(value.trim())
  })
  markAi(prefill, fields)
  if (autoSubmit) void onSubmit(info.value)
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
  max-width: 1260px;
}

.workbench-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 280px;
  align-items: start;
  gap: var(--sp-6);
}

.workbench-main {
  display: grid;
  gap: var(--sp-4);
  min-width: 0;
}

.page-head {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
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

.workbench-steps {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--sp-2) var(--sp-4);
  margin: 0;
  padding: var(--sp-2) 0;
  border-block: 1px solid var(--c-line);
  list-style: none;
  color: var(--c-ink-2);
}

.workbench-steps li {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-2);
  padding: var(--sp-1) var(--sp-2);
}

.workbench-steps [aria-current] {
  border-radius: var(--r-control);
  background: var(--c-selected);
  color: var(--c-primary);
  font-weight: 700;
}

.entry-card {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr);
  align-items: center;
  gap: var(--sp-1) var(--sp-2);
  min-height: var(--h-control);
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
  transition: border-color var(--motion-fast), background var(--motion-fast);
}

.entry-card:hover {
  border-color: var(--c-input-line);
}

.entry-card.active {
  border-color: var(--c-primary);
  background: var(--c-selected);
  color: var(--c-primary);
}

.entry-card:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.entry-title {
  font-weight: 700;
}

.entry-icon {
  color: var(--c-primary);
}

.entry-desc {
  grid-column: 2;
  color: var(--c-ink-2);
}

.form-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  padding: var(--sp-6);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.form-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-1) var(--sp-3);
  padding-bottom: var(--sp-3);
  border-bottom: 1px solid var(--c-line);
}

.required-note {
  color: var(--c-ink-2);
}

.card-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.method-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--sp-2);
  margin-bottom: var(--sp-2);
}

.example-button {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: var(--h-control);
  padding: 0 var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-primary);
  font: inherit;
  font-weight: 700;
  cursor: pointer;
}

.example-button:hover { background: var(--c-selected); }
.example-button:focus-visible { outline: none; box-shadow: var(--focus-ring); }

.example-note {
  margin: 0 0 var(--sp-3);
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-selected);
  color: var(--c-ink);
}

.guide {
  position: sticky;
  top: calc(var(--topbar-h) + 24px);
  overflow: hidden;
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
}

.guide-status {
  padding: 18px;
  background: var(--surface-night);
  color: var(--c-card);
}

.guide-status .app-icon { font-size: 24px; color: var(--c-brass); }
.guide-status h2 { margin: 8px 0 4px; font-size: var(--fs-section); }
.guide-status p { margin: 0; color: var(--c-night-muted); }
.guide-body { padding: 16px; }
.guide-progress { display: flex; justify-content: space-between; gap: 8px; }
.guide-body progress { width: 100%; height: 9px; accent-color: var(--c-primary); }
.guide-body dl { margin: 12px 0; }
.guide-body dl div {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--c-line);
}
.guide-body dd { margin: 0; font-weight: 600; text-align: right; overflow-wrap: anywhere; }
.guide-body dt { flex: none; }
.guide-body p { margin: 0; color: var(--c-ink-2); }

@media (max-width: 1023px) {
  .workbench-layout { grid-template-columns: minmax(0, 1fr); }
  .guide { position: static; }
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
  .workbench {
    gap: var(--sp-4);
  }

  .workbench-steps {
    gap: var(--sp-1);
  }

  .workbench-steps li {
    gap: var(--sp-1);
    padding-inline: var(--sp-1);
  }

  .entry-cards {
    gap: var(--sp-2);
  }

  .entry-card {
    grid-template-columns: 1fr;
    justify-items: center;
    padding-inline: var(--sp-1);
    text-align: center;
  }

  .entry-desc {
    display: none;
  }

  .form-card {
    padding: var(--sp-4);
  }
}
</style>
