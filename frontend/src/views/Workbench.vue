<template>
  <section class="workbench">
    <header class="workspace-header">
      <WorkspaceHeading feature="report" :title="initialSection === 'listing' ? '生成 Listing' : '出海四项报告'">
        <ol class="workbench-steps" aria-label="四步报告流程">
          <li v-for="(stage, index) in REPORT_STAGES" :key="stage">
            <AppIcon :name="STAGE_ICONS[stage]" /> {{ STAGE_LABELS[stage] }}
            <AppIcon v-if="index < REPORT_STAGES.length - 1" class="step-arrow" name="chevron" />
          </li>
        </ol>
      </WorkspaceHeading>
      <div class="workbench-actions">
        <a class="action-button" href="#/drafts"><AppIcon name="draft" /> 草稿箱</a>
        <button type="button" class="action-button use-sample" :disabled="submitting || checkingDraftScope" @click="applyExample">
          <AppIcon name="spark" /> 填入示例
        </button>
      </div>
    </header>

    <div class="workbench-layout">
      <div class="workbench-main">
        <p v-if="exampleNotice" class="example-note" role="status">{{ exampleNotice }}</p>
        <div class="entry-cards bento-card" role="group" aria-label="选择填表方式">
          <button v-for="entry in FILL_ENTRIES" :key="entry.key" type="button"
            class="entry-card" :class="{ active: mode === entry.key }" :aria-pressed="mode === entry.key"
            :title="entry.description" @click="mode = entry.key">
            <AppIcon class="entry-icon" :name="entry.icon" />
            <span class="entry-title">{{ entry.title }}</span>
          </button>
        </div>

        <IntentFill v-if="mode === 'intent'" :model-value="info" :catalog="catalog.data" @apply="onIntentApply" />
        <PhotoFill v-if="mode === 'photo'" :model-value="info" initial-source="table"
          :disabled="submitting || checkingDraftScope" :read-document="importPhotoDocument" @apply="onPhotoApply" />
        <CompetitorLinkImport v-if="mode === 'link'" :key="draftScope ?? undefined" workbench :product="linkedProduct"
          @update-source="productUrl = $event" @apply="applyProductLink" />

        <section class="form-card bento-card" aria-labelledby="product-form-title">
          <div class="form-head">
            <div class="form-heading">
              <h2 id="product-form-title" class="card-title">产品资料</h2>
              <span v-if="!productReady" class="required-note">仅产品名称必填</span>
            </div>
            <button v-if="productReady" type="button" class="example-button" @click="importIntoComparison">
              <AppIcon name="compare" /> 导入竞品对比
            </button>
            <ReportAutofill :key="typeof initialDraft === 'string' ? initialDraft : ''"
              :available="!productReady || optionalFilled < 6"
              :disabled="submitting || checkingDraftScope" :apply="applyReport" />
          </div>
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
          <ProductForm id="report-product-form" v-show="!checkingDraftScope" v-model="info" :submitting="submitting" @submit="onSubmit" @clear="detachDraft">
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
          <div class="guide-header">
            <AppIcon name="compass" />
            <h2 id="guide-title">资料检查</h2>
            <span class="guide-count">{{ filledCount }} / {{ checks.length }}</span>
          </div>
          <progress :value="filledCount" :max="checks.length" aria-label="已填写的产品资料"></progress>
          <p v-if="!productReady">先写产品名称，其他资料可按需补充。</p>
          <p v-else-if="aiFieldLabels.length">有 {{ aiFieldLabels.length }} 项 AI 推测，请先核对。</p>
          <p v-else-if="!info.market || !info.platform">可以生成报告。补充站点和平台，便于核对规则。</p>
          <p v-else>目标：{{ info.platform }} · {{ info.market }}</p>
        </div>
        <ul class="guide-checks">
          <li v-for="check in checks" :key="check.key">
            <button type="button" :data-filled="check.filled" :data-ai="check.ai"
              :aria-label="'定位' + check.label + '，' + check.summary" :title="check.summary"
              :disabled="checkingDraftScope" @click="focusField(check.target)">
              <span class="check-mark">
                <AppIcon v-if="check.ai || check.filled" :name="check.ai ? 'alert' : 'check'" />
              </span>
              <span class="check-label">{{ check.label }}</span>
              <span class="check-summary">{{ check.summary }}</span>
              <AppIcon name="chevron" />
            </button>
          </li>
        </ul>
        <div class="guide-body">
          <button class="generate-shortcut" type="submit" form="report-product-form"
            :disabled="!productReady || submitting || checkingDraftScope">
            {{ submitting ? '生成中…' : '生成报告' }} <AppIcon name="arrow" />
          </button>
          <p>合规检测会核对前三段正文。红黄风险处理后，仍需核对发布判断。</p>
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
const checks = computed(() => (Object.keys(FIELD_LABELS) as FillField[]).map((key) => {
  const raw = info.value[key]
  const value = Array.isArray(raw) ? raw.join('、') : raw.trim()
  const ai = Boolean(value && aiMarked.value[key] !== undefined)
  return {
    key, label: FIELD_LABELS[key], filled: Boolean(value), ai,
    summary: ai ? '待核对' : value || (key === 'product' ? '必填' : '选填'),
    target: key === 'languages' ? '#report-product-form .lang-chip' : '#pf-' + key.replace('_', '-'),
  }
}))
const filledCount = computed(() => checks.value.filter((check) => check.filled).length)
const optionalFilled = computed(() => filledCount.value - Number(productReady.value))

function focusField(target: string): void {
  const control = document.querySelector<HTMLElement>(target)
  control?.scrollIntoView?.({ block: 'center' })
  control?.focus({ preventScroll: true })
}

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
  if (!reportMatchesProduct(current.product, reportExample.product)
    || (!productReady.value && (current.selling_points.trim() || current.params.trim()))) {
    exampleNotice.value = '已保留原有资料。为避免混入保温杯参数，请先保存草稿并清空资料，再试示例。'
    return
  }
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
  exampleNotice.value = ''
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
    // 创建接口只返回任务摘要；报告页会按 id 加载含正文和风险行的完整快照。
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
.workbench {
  --bench-accent: #15587d;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
}
.workbench .workspace-header { padding: 18px 22px; }
.workbench .workspace-header :deep(.workspace-emblem) { background: var(--c-rail); color: var(--glacier-light); border: 0; }
.workbench-steps {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 9px;
  padding: 0;
  margin: 3px 0 0;
  list-style: none;
  font-size: 13px;
  color: var(--c-ink-2);
}
.workbench-steps li, .workbench-actions, .form-heading {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.workbench-steps .app-icon { color: var(--c-primary); }
.workbench-steps .step-arrow { margin-inline-start: 3px; color: var(--glacier-muted); }
.workbench-steps li:last-child { color: var(--bench-accent); font-weight: 650; }
.workbench-actions { gap: 9px; }
.workbench .action-button, .workbench :deep(.action-button) { border-radius: 10px; }
.workbench .use-sample { background: var(--c-selected); color: var(--bench-accent); border-color: var(--glacier-light); }
.workbench .use-sample:hover { background: var(--glacier-light); }
.workbench-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) clamp(260px, 23vw, 320px);
  align-items: start;
  gap: 16px;
}
.workbench-main { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; min-width: 0; }
.entry-cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 4px; padding: 5px; }
.entry-card {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-width: 0;
  min-height: 48px;
  padding: 8px 4px;
  border: 1px solid transparent;
  border-radius: var(--r-control);
  color: var(--c-ink-2);
  background: transparent;
  font: inherit;
  font-weight: 650;
  cursor: pointer;
}
.entry-card:hover { background: var(--c-bg); }
.entry-card.active { background: var(--c-selected); border-color: var(--glacier-primary); color: var(--bench-accent); }
.entry-icon { font-size: 17px; }
.workbench button:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.form-card { display: flex; flex-direction: column; gap: 15px; padding: clamp(16px, 1.6vw, 24px); }
.form-head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
.form-heading { gap: 12px; margin-inline-end: auto; }
.card-title { margin: 0; font-size: var(--fs-section); line-height: var(--lh-section); }
.required-note, .desc { color: var(--c-ink-2); font-size: 13px; }
.desc { margin: 0; }
.form-head :deep(.report-autofill) { min-width: 0; }
.form-head :deep(.report-autofill:has(.autofill-panel, .autofill-feedback)) { flex-basis: 100%; }
.form-head :deep(.action-button), .example-button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 38px;
  padding-inline: 10px;
  border: 1px solid var(--c-line);
  border-radius: 9px;
  background: var(--c-card);
  color: var(--c-primary);
  font: inherit;
  font-size: 13px;
  font-weight: 650;
  cursor: pointer;
}
.example-button:hover { background: var(--c-selected); }
.example-button:disabled { opacity: .65; cursor: default; }
.example-note { margin: 0; padding: 8px 13px; border-radius: 9px; background: var(--c-selected); color: var(--c-ink); }
.form-card :deep(.field-help) { color: var(--c-ink-2); font-size: 13px; line-height: 1.55; }
.form-card :deep(.control) { background: #fbfdff; }
.form-card :deep(.control:focus-visible) { background: var(--c-card); }
.form-card :deep(.btn-primary) { background: var(--c-rail); color: var(--c-white); }
.form-card :deep(.btn-primary:disabled) { background: var(--c-disabled); color: var(--c-ink-2); }
.guide { position: sticky; top: calc(var(--topbar-h) + 18px); min-width: 0; }
.guide-status {
  padding: 18px;
  border-radius: var(--r-card) var(--r-card) 0 0;
  background: linear-gradient(115deg, #163e5c, #20597b);
  color: var(--c-white);
}
.guide-header { display: flex; align-items: center; gap: 8px; }
.guide-header > .app-icon { color: var(--glacier-light); font-size: 21px; }
.guide-status h2 { margin: 0; font-size: 17px; }
.guide-status p { margin: 0; font-size: 13px; color: var(--c-night-muted); overflow-wrap: anywhere; }
.guide-count { margin-inline-start: auto; font-size: 17px; font-weight: 700; font-variant-numeric: tabular-nums; }
.guide-status progress {
  display: block;
  width: 100%;
  height: 6px;
  appearance: none;
  background: #ffffff37;
  color: var(--glacier-light);
  accent-color: var(--glacier-light);
  margin: 14px 0 10px;
  border: none;
  border-radius: 6px;
  overflow: hidden;
}
.guide-status progress::-webkit-progress-bar { background: transparent; }
.guide-status progress::-webkit-progress-value { background: var(--glacier-light); border-radius: 6px; }
.guide-status progress::-moz-progress-bar { background: var(--glacier-light); border-radius: 6px; }
.guide-checks { margin: 0; padding: 9px 10px; list-style: none; }
.guide-checks button {
  display: grid;
  grid-template-columns: 18px auto minmax(0, 1fr) 13px;
  align-items: center;
  width: 100%;
  min-height: 41px;
  gap: 7px;
  padding: 5px 7px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--c-ink);
  font: inherit;
  text-align: start;
  cursor: pointer;
}
.guide-checks button:hover { background: var(--c-selected); }
.guide-checks button > .app-icon { color: var(--glacier-muted); }
.check-summary { text-align: end; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 12px; color: var(--c-ink-2); }
.check-mark { display: grid; place-items: center; border-radius: 50%; width: 16px; height: 16px; border: 1px solid var(--c-input-line); }
[data-filled="true"] .check-mark { color: var(--c-primary); border-color: transparent; background: var(--c-selected); }
.check-mark .app-icon { stroke-width: 2.4; }
[data-ai="true"] .check-mark, [data-ai="true"] .check-summary { color: var(--c-yellow); }
.guide-body { display: grid; gap: 11px; padding: 15px 17px 17px; border-top: 1px solid var(--c-line); }
.guide-body p { margin: 0; color: var(--c-ink-2); font-size: 13px; line-height: 1.6; }
.generate-shortcut {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border-radius: 10px;
  min-height: var(--h-control);
  border: 0;
  background: var(--c-rail);
  color: var(--c-white);
  font: inherit;
  font-weight: 650;
  cursor: pointer;
}
.generate-shortcut:disabled { background: var(--c-disabled); color: var(--c-ink-2); cursor: not-allowed; }
.generate-shortcut:not(:disabled):hover { background: var(--c-primary-hover); }
@media (max-width: 1023px) {
  .workbench-layout { grid-template-columns: minmax(0, 1fr); }
  .guide { position: static; }
  .generate-shortcut { display: none; }
}
@media (max-height: 690px) {
  .guide { position: static; }
}
@media (prefers-reduced-motion: no-preference) {
  .guide-status progress::-webkit-progress-value { transition: width 220ms var(--ease-arrive); }
  .entry-card, .guide-checks button { transition: background-color var(--motion-fast), border-color var(--motion-fast), color var(--motion-fast); }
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
  .workbench, .workbench-layout, .workbench-main { gap: 12px; }
  .workbench .workspace-header { padding: 15px; gap: 10px; }
  .workbench .workspace-header :deep(.workspace-emblem) { display: none; }
  .workbench .workspace-header :deep(.workspace-heading h1) { font-size: 21px; line-height: 1.4; }
  .workbench-steps { gap: 3px 4px; font-size: 12px; }
  .workbench-steps li { gap: 0; }
  .workbench-steps .app-icon:not(.step-arrow) { display: none; }
  .workbench-steps .step-arrow { margin-inline-start: 2px; }
  .workbench-actions { width: 100%; }
  .workbench-actions > * { flex: 1; font-size: 13px; }
  .entry-cards { gap: 2px; }
  .entry-card { flex-direction: column; font-size: 12px; gap: 4px; min-height: 58px; padding: 6px 1px; }
  .form-card { padding: 14px; gap: 12px; }
  .form-head :deep(.action-button), .example-button { min-height: 44px; }
  .guide-checks button { min-height: 44px; }
}
@media (max-width: 360px) {
  .workbench-steps { font-size: 11px; }
  .entry-card { font-size: 11px; }
  .entry-icon { font-size: 15px; }
}
</style>
