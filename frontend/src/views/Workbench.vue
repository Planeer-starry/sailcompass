<template>
  <section class="workbench">
    <header class="workspace-header">
      <WorkspaceHeading feature="report" :title="initialSection === 'listing' ? '生成 Listing' : '出海四项报告'">
        <p>填入商品资料，按目标市场依次生成产品分析、市场洞察和上架文案，再核验合规。</p>
      </WorkspaceHeading>
      <a class="action-button" href="#/drafts"><AppIcon name="draft" /> 草稿箱</a>
    </header>

    <section class="workflow-plan bento-card" aria-labelledby="workflow-plan-title">
      <h2 id="workflow-plan-title" class="card-title">四步报告流程</h2>
      <ol class="workbench-steps">
        <li v-for="(stage, index) in REPORT_STAGES" :key="stage" class="bento-inset">
          <AppIcon :name="STAGE_ICONS[stage]" />
          <strong>{{ STAGE_LABELS[stage] }}</strong>
          <AppIcon v-if="index < REPORT_STAGES.length - 1" class="step-arrow" name="arrow" />
          <small v-else>核验前三步的产出</small>
        </li>
      </ol>
    </section>

    <div class="workbench-layout">
      <div class="workbench-main">
        <section aria-labelledby="fill-method-title">
          <div class="method-head">
            <h2 id="fill-method-title" class="card-title">选择填表方式</h2>
            <button type="button" class="action-button" @click="applyExample">
              <AppIcon name="spark" /> 填入示例
            </button>
          </div>
          <p v-if="exampleNotice" class="example-note" role="status">{{ exampleNotice }}</p>
          <div class="entry-cards" role="group" aria-labelledby="fill-method-title">
            <button
              v-for="entry in FILL_ENTRIES"
              :key="entry.key"
              type="button"
              class="entry-card bento-card"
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

        <IntentFill v-if="mode === 'intent'" :model-value="info" :catalog="catalog.data" @apply="onIntentApply" />
        <PhotoFill v-if="mode === 'photo'" :model-value="info" initial-source="table"
          :disabled="submitting || checkingDraftScope" :read-document="importPhotoDocument" @apply="onPhotoApply" />
        <CompetitorLinkImport v-if="mode === 'link'" :key="draftScope ?? undefined" workbench :product="linkedProduct"
          @update-source="productUrl = $event" @apply="applyProductLink" />

        <section class="form-card bento-card" aria-labelledby="product-form-title">
          <div class="form-head">
            <h2 id="product-form-title" class="card-title">产品资料</h2>
            <button v-if="productReady" type="button" class="example-button" @click="importIntoComparison">
              <AppIcon name="compare" /> 导入竞品对比
            </button>
            <span v-else class="required-note">仅产品名称必填</span>
          </div>
          <ReportAutofill :key="typeof initialDraft === 'string' ? initialDraft : ''"
            :available="!productReady || optionalFilled < 6"
            :disabled="submitting || checkingDraftScope" :apply="applyReport" />
          <FileImportAssistant v-if="mode !== 'photo'" profile="product"
            :scope="JSON.stringify([draftScope, initialDraft])" :disabled="submitting || checkingDraftScope" :apply="importProduct" />
          <div v-if="aiFieldLabels.length" class="ai-banner" role="status">
            <span v-for="label in aiFieldLabels" :key="label" class="ai-chip">
              {{ label }} · AI 推测，请确认
            </span>
          </div>
          <div v-if="checkingDraftScope" class="form-skeleton" role="status" aria-label="正在读取草稿">
            <Skeleton :count="4" width="100%" height="44px" rounded="11px" />
            <Skeleton width="38%" height="44px" rounded="999px" />
          </div>
          <ProductForm v-show="!checkingDraftScope" v-model="info" :submitting="submitting" @submit="onSubmit" @clear="detachDraft">
            <template #actions-extra>
              <button class="example-button" type="button" :disabled="!canSaveDraft || submitting" @click="saveManually">
                <AppIcon name="draft" /> 保存草稿
              </button>
            </template>
          </ProductForm>
          <p v-if="draftError" class="submit-error" role="alert">{{ draftError }}</p>
          <p v-else-if="draftNotice" class="desc" role="status">{{ draftNotice }}</p>
          <p v-else-if="checkingDraftScope" class="desc" role="status">正在确认草稿归属…</p>
          <p v-else class="desc">编辑内容会自动保存到当前浏览器的草稿箱。</p>

        </section>
      </div>

      <aside class="guide bento-card" aria-labelledby="guide-title">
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
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { createTask, type Task, type TaskInfo } from '@/api/endpoints/tasks'
import { newRequestId } from '@/api/client'
import type { ImportPreview, ImportRecord } from '@/api/endpoints/fileIntake'
import AppIcon from '@/components/common/AppIcon.vue'
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import FileImportAssistant from '@/components/common/FileImportAssistant.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import IntentFill from '@/components/fill/IntentFill.vue'
import PhotoFill from '@/components/fill/PhotoFill.vue'
import ReportAutofill from '@/components/report/ReportAutofill.vue'
import ProductForm from '@/components/workbench/ProductForm.vue'
import CompetitorLinkImport from '@/components/workbench/CompetitorLinkImport.vue'
import { FILL_ENTRIES, type FillMode } from '@/components/workbench/fillEntries'
import { registerFormSubmit } from '@/composables/globalHotkeys'
import { useReportDraftScope } from '@/composables/useReportDraftScope'
import { useToast } from '@/composables/useToast'
import { fillReportBlanks, reportCatalogValue, reportLanguages, reportMatchesProduct, type ReportFillResult } from '@/data/reportAutofill'
import { messageFor } from '@/data/errorMessages'
import { importValues } from '@/data/fileImportFields'
import { readProductAttachment } from '@/data/productAttachment'
import type { ImportPatch } from '@/data/competitorProducts'
import { REPORT_STAGES, reportSection, STAGE_ICONS, STAGE_LABELS } from '@/data/reportWorkflow'
import { reportExample } from '@/data/reportExample'
import {
  emptyReportInfo, hasDraftContent, readReportDraft, removeReportDraft, writeReportDraft, type DraftContent, type ReportDraft,
} from '@/data/reportDrafts'
import { useCatalogStore } from '@/stores/catalog'
import { usePrefillStore } from '@/stores/prefill'
import { useTaskStore } from '@/stores/task'

type FillField = keyof TaskInfo
const props = defineProps<{ initialMode?: unknown; initialCategory?: unknown; initialSection?: unknown; initialDraft?: unknown; initialExample?: boolean }>()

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
const { scope: draftScope, checking: checkingDraftScope } = useReportDraftScope()
const draftNotice = ref('')
const draftError = ref('')
let currentDraft: ReportDraft | null = null
let activeScope: string | null = null
let savedContent = ''
let saveTimer: ReturnType<typeof setTimeout> | undefined
let disposed = false

const mode = ref<FillMode>('manual')
watch(
  () => props.initialMode,
  (value) => { mode.value = value === 'intent' || value === 'photo' || value === 'link' ? value : 'manual' },
  { immediate: true },
)
const info = ref<TaskInfo>(emptyReportInfo())
const productUrl = ref('')
const linkedProduct = computed(() => ({
  name: info.value.product, specs: info.value.params, sellingPoints: info.value.selling_points,
  source: productUrl.value, price: '', currency: 'USD' as const,
}))
watch([() => props.initialCategory, () => catalog.categories], ([category, available]) => {
  if (!props.initialDraft && typeof category === 'string' && available.includes(category) && !info.value.category) {
    info.value.category = category
  }
}, { immediate: true })
const submitting = ref(false)
const toast = useToast()
const exampleNotice = ref('')
const productReady = computed(() => Boolean(info.value.product.trim()))
const canSaveDraft = computed(() => Boolean(draftScope.value && hasDraftContent(info.value)))
const optionalFilled = computed(() => {
  const { selling_points, params, category, platform, market, languages } = info.value
  return [selling_points, params, category, platform, market].filter((value) => value.trim()).length
    + Number(languages.length > 0)
})

function applyProductLink(patch: ImportPatch): void {
  const fields: Partial<TaskInfo> = {}
  if (patch.name) fields.product = patch.name
  if (patch.specs) fields.params = patch.specs
  if (patch.sellingPoints) fields.selling_points = patch.sellingPoints
  markAi(fields, Object.keys(fields) as FillField[])
}

function importProduct(_preview: ImportPreview, record?: ImportRecord): string {
  const { languages, ...source } = importValues(record)
  return applyProductFields({ ...source, languages: languages?.split(/[,，、;；]/).map(value => value.trim()) })
}

async function importPhotoDocument(file: File, signal: AbortSignal) {
  const fields = await readProductAttachment(file, signal)
  if (!signal.aborted && !submitting.value) return applyProductFields(fields)
}

function applyProductFields(source: Partial<TaskInfo>): string {
  const latest = info.value
  if (!reportMatchesProduct(latest.product, source.product || latest.product)) {
    throw new Error('附件商品与当前草稿不同，请新建报告或清空草稿后再导入。')
  }
  const next = { ...latest }
  const filled = fillReportBlanks(next, {
    product: source.product?.slice(0, 120), selling_points: source.selling_points?.slice(0, 500), params: source.params?.slice(0, 500),
    category: reportCatalogValue(source.category, catalog.categories),
    market: reportCatalogValue(source.market, catalog.markets.flatMap(({ items }) => items)),
    platform: reportCatalogValue(source.platform, catalog.platforms.flatMap(({ items }) => items)),
  })
  const languages = !next.languages.length ? reportLanguages(source.languages, catalog.languages) : []
  if (!filled && !languages.length) throw new Error('没有可填写的空白字段，请核对附件中的商品资料。')
  if (languages.length) next.languages = languages
  info.value = next
  return '资料已带入空白字段，请核对后生成报告。'
}

function applyReport(task: Task): ReportFillResult {
  const source = task.info
  const next = { ...info.value }
  if (!reportMatchesProduct(next.product, source.product)) return 'different-product'
  const filled = fillReportBlanks(next, {
    product: source.product,
    selling_points: source.selling_points,
    params: source.params,
    category: reportCatalogValue(source.category, catalog.categories),
    platform: reportCatalogValue(source.platform, catalog.platforms.flatMap(({ items }) => items)),
    market: reportCatalogValue(source.market, catalog.markets.flatMap(({ items }) => items)),
  })
  const languages = !next.languages.length ? reportLanguages(source.languages, catalog.languages) : []
  if (!filled && !languages.length) return false
  if (languages.length) next.languages = languages
  info.value = next
  return true
}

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
    product: current.product.trim() ? current.product : reportExample.product,
    selling_points: current.selling_points.trim() ? current.selling_points : reportExample.selling_points,
    params: current.params.trim() ? current.params : reportExample.params,
    category: current.category || reportExample.category,
    platform: current.platform || reportExample.platform,
    market: current.market || reportExample.market,
    languages: current.languages.length ? current.languages : [...reportExample.languages],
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

function snapshotDraft(): DraftContent {
  const aiFields = (Object.keys(FIELD_LABELS) as FillField[])
    .filter((field) => aiMarked.value[field] !== undefined && aiMarked.value[field] === serialize(info.value[field]))
  return { info: { ...info.value, languages: [...info.value.languages] }, aiFields }
}

function persistDraft(): void {
  clearTimeout(saveTimer)
  if (!activeScope || !hasDraftContent(info.value)) return
  const content = snapshotDraft()
  const fingerprint = JSON.stringify(content)
  if (savedContent === fingerprint) return
  try {
    const previous = currentDraft
    currentDraft = writeReportDraft(activeScope, content, previous)
    savedContent = fingerprint
    draftError.value = ''
    draftNotice.value = previous && previous.id !== currentDraft.id
      ? '草稿在其他页面更新过，当前内容已另存。'
      : '已自动保存到草稿箱。'
  } catch {
    draftError.value = '浏览器暂时无法保存草稿，当前内容仍可编辑。'
  }
}

function saveManually(): void {
  if (!canSaveDraft.value) return
  persistDraft()
  if (!draftError.value && !draftNotice.value) draftNotice.value = '已保存到草稿箱。'
}

function detachDraft(): void {
  persistDraft()
  productUrl.value = ''
  const kept = currentDraft !== null
  currentDraft = null
  savedContent = ''
  if (!draftError.value) draftNotice.value = kept ? '资料已清空。可在草稿箱继续编辑原稿。' : '资料已清空。'
}

watch([draftScope, () => props.initialDraft], ([scope, id], previous) => {
  persistDraft()
  productUrl.value = ''
  const [, previousId] = previous ?? []
  const accountChanged = activeScope !== null && activeScope !== scope
  activeScope = scope
  currentDraft = null
  savedContent = ''
  draftError.value = draftNotice.value = ''
  if (accountChanged) {
    info.value = emptyReportInfo()
    aiMarked.value = {}
  }
  if (!scope) return
  if (typeof id !== 'string' || !id) {
    if (previousId) {
      info.value = emptyReportInfo()
      aiMarked.value = {}
    }
    persistDraft()
    return
  }
  try {
    const draft = readReportDraft(scope, id)
    if (!draft) {
      info.value = emptyReportInfo()
      aiMarked.value = {}
      draftError.value = '找不到这份草稿，请返回草稿箱查看。'
      return
    }
    currentDraft = draft
    info.value = draft.info
    aiMarked.value = Object.fromEntries(draft.aiFields.map((field) => [field, serialize(draft.info[field])]))
    savedContent = JSON.stringify(snapshotDraft())
    draftNotice.value = '已打开本地草稿，修改会自动保存。'
  } catch {
    draftError.value = '浏览器暂时无法读取草稿。'
  }
}, { immediate: true })

watch([info, aiMarked], () => {
  clearTimeout(saveTimer)
  if (activeScope && hasDraftContent(info.value)) saveTimer = setTimeout(persistDraft, 450)
}, { deep: true })

window.addEventListener('pagehide', persistDraft)
onBeforeUnmount(() => {
  disposed = true
  persistDraft()
  window.removeEventListener('pagehide', persistDraft)
})

function onIntentApply(value: TaskInfo, aiFields: FillField[]): void {
  markAi(value, aiFields)
}

function onPhotoApply(fields: Partial<TaskInfo>, aiFields: FillField[]): void {
  markAi(fields, aiFields)
}

let pendingSubmission: { scope: string | null; signature: string; key: string } | undefined

async function onSubmit(values: TaskInfo): Promise<void> {
  if (submitting.value) return

  submitting.value = true
  persistDraft()
  const submittedContent = JSON.stringify(snapshotDraft())
  const submittedDraft = savedContent === submittedContent ? currentDraft : null
  const submittedScope = activeScope
  try {
    const body = {
      product: values.product.trim(),
      selling_points: values.selling_points.trim() || undefined,
      params: values.params.trim() || undefined,
      category: values.category || undefined,
      platform: values.platform || undefined,
      market: values.market || undefined,
      languages: values.languages.length ? values.languages : undefined,
    }
    const signature = JSON.stringify(body)
    if (pendingSubmission?.signature !== signature || pendingSubmission.scope !== submittedScope) {
      pendingSubmission = { scope: submittedScope, signature, key: newRequestId() }
    }
    const { task } = await createTask(body, pendingSubmission.key)
    if (!task?.id) throw new Error('Missing report task ID')
    pendingSubmission = undefined
    if (submittedDraft && submittedScope) {
      try {
        removeReportDraft(submittedScope, submittedDraft)
      } catch {
        // 草稿清理失败时保留原稿，已接受的报告仍可打开。
      }
    }
    if (disposed) return
    if (submittedContent === JSON.stringify(snapshotDraft())) savedContent = submittedContent
    taskStore.setTask(task)
    const section = reportSection(props.initialSection)
    await router.push(section ? { name: 'ReportSection', params: { taskId: task.id, section } } : `/report/${task.id}`)
  } catch (err) {
    toast.error(messageFor(err, '生成失败，请稍后重试'))
  } finally {
    submitting.value = false
  }
}

// Cmd/Ctrl + Enter 提交当前表单：草稿归属确认完成后才允许提交。
onBeforeUnmount(registerFormSubmit(() => {
  if (checkingDraftScope.value) return
  if (!productReady.value) {
    toast.info('请先填写产品名称，再生成报告。')
    return
  }
  if (!submitting.value) void onSubmit(info.value)
}))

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

watch([() => props.initialExample, draftScope], ([showExample, scope]) => {
  if (showExample && scope && !props.initialDraft) applyExample()
}, { immediate: true })
</script>

<style scoped>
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


.entry-cards {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--bento-gap);
}

.workflow-plan { display: grid; gap: var(--sp-3); padding: var(--bento-padding); --bento-surface: var(--surface-feature-card); }

.workbench-steps {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.workbench-steps li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--sp-2);
  min-height: var(--h-control);
  padding: var(--sp-2) var(--sp-3);
  color: var(--c-ink);
  --bento-surface: var(--surface-emblem);
}

.workbench-steps .app-icon { color: var(--c-primary); }
.workbench-steps li:last-child { --bento-surface: var(--surface-night); color: var(--c-white); }
.workbench-steps small { grid-column: 2 / -1; color: var(--c-ink-2); }
.workbench-steps li:last-child :is(.app-icon, small) { color: var(--c-night-muted); }

.entry-card {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr);
  align-items: center;
  gap: var(--sp-1) var(--sp-2);
  min-height: var(--h-control);
  padding: var(--sp-3);
  --bento-surface: var(--surface-feature-card);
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
  --bento-surface: var(--surface-feature-card);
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
.example-button:disabled { opacity: .65; cursor: default; }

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
}

.guide-status {
  padding: 18px;
  background: var(--surface-emblem);
  color: var(--c-ink);
}

.guide-status .app-icon { font-size: 24px; color: var(--c-primary); }
.guide-status h2 { margin: 8px 0 4px; font-size: var(--fs-section); }
.guide-status p { margin: 0; color: var(--c-ink-2); }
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
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .workbench-steps li {
    padding-inline: var(--sp-2);
  }

  .workbench-steps .step-arrow { display: none; }

  .entry-cards {
    gap: var(--sp-2);
    grid-template-columns: repeat(2, minmax(0, 1fr));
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
