<template>
  <section class="brand-page">
    <header class="workspace-header">
      <div class="workspace-heading">
        <h1><AppIcon name="spark" /> 品牌运营</h1>
        <p>从一个商品出发，制定目标市场的品牌定位、内容栏目和执行计划。</p>
      </div>
      <button class="control hero-action" type="button" :disabled="pending" @click="showExample">{{ exampleVisible ? '关闭示例' : '查看示例' }}</button>
    </header>

    <div class="workspace-split">
      <form class="panel bento-card" @submit.prevent="generate">
        <h2>填写运营资料</h2>
        <ReportAutofill :available="!brief.product || !brief.market || !brief.channel || !brief.notes"
          :preferred-id="sourceId" :disabled="pending" :apply="applyReport" />
        <FileDrop :accept="documentFileTypes" title="拖入品牌或商品资料"
          hint="支持表格、文档和纯文本，带入空白商品字段和运营资料。" :disabled="pending" :read="importBrandFile" />
        <fieldset :disabled="pending">
          <label>商品名称 <span class="required">必填</span>
            <input id="brand-product" v-model.trim="brief.product" required maxlength="120" placeholder="例如 500 mL 通勤保温杯" />
          </label>
          <label>品牌名称
            <input v-model.trim="brief.brand" maxlength="80" placeholder="还没有品牌时可留空" />
          </label>
          <div class="field-grid">
            <label>目标市场
              <input v-model.trim="brief.market" maxlength="80" placeholder="例如 英国" />
            </label>
            <label>运营渠道
              <input v-model.trim="brief.channel" maxlength="100" placeholder="例如 TikTok Shop" />
            </label>
            <div class="choice-field">
              <label for="brand-goal">运营目标</label>
              <FieldSelect v-model="brief.goal" input-id="brand-goal" label="运营目标" :options="brandGoals" :disabled="pending" />
            </div>
            <div class="choice-field">
              <label for="brand-days">计划周期</label>
              <FieldSelect v-model="brief.days" input-id="brand-days" label="计划周期" :options="periodOptions" :disabled="pending" />
            </div>
          </div>
          <label>补充资料
            <textarea v-model.trim="brief.notes" maxlength="800" rows="4" placeholder="商品卖点、预算、内容产能、可用素材等" />
          </label>
        </fieldset>
        <div class="actions">
          <button class="control primary" type="submit" :disabled="pending">{{ pending ? '正在生成…' : '生成运营方案' }}</button>
          <button v-if="pending" class="control" type="button" @click="stop">停止接收</button>
        </div>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p v-if="message" class="hint" role="status">{{ message }}</p>
      </form>

      <section class="panel plan-panel bento-card" aria-labelledby="brand-plan-title">
        <header class="plan-head">
          <h2 id="brand-plan-title" ref="planHeading" tabindex="-1">运营方案</h2>
          <span v-if="visiblePlan?.demo" class="demo">示例方案</span>
          <button v-if="visiblePlan && !pending" class="control" type="button" @click="copyPlan">复制 Markdown</button>
        </header>
        <div v-if="visiblePlan && !pending" class="plan-export">
          <FieldSelect v-model="exportFormat" label="导出格式" :options="exportFormats" :disabled="exporting" />
          <button class="action-button action-button--primary" type="button" :disabled="exporting" @click="exportPlan">
            <AppIcon name="download" /> {{ exporting ? '正在导出…' : '导出方案' }}
          </button>
        </div>
        <p v-if="exportError" class="error" role="alert">{{ exportError }}</p>
        <p v-if="copyMessage" class="hint" role="status">{{ copyMessage }}</p>
        <div v-if="pending" class="preview-pane">
          <p role="status">{{ streamText ? '正在接收方案…' : '品牌运营 Agent 正在整理资料…' }}</p>
          <StreamText v-if="streamText" :content="streamText" />
        </div>
        <template v-else-if="visiblePlan">
          <button v-if="exampleVisible" class="control" type="button" :disabled="pending" @click="fillExample">填入示例资料</button>
          <MarkdownView :content="visiblePlan.plan_markdown" />
          <details v-if="copyFallback" open>
            <summary>查看 Markdown 原文</summary>
            <textarea aria-label="方案 Markdown 原文" :value="visiblePlan.plan_markdown" rows="8" readonly />
          </details>
          <form v-if="!exampleVisible && completed" class="revision" @submit.prevent="revise">
            <label>继续调整这份方案
              <textarea v-model.trim="instruction" maxlength="300" rows="2" placeholder="例如 每周只能拍一条短视频，请调整节奏" />
            </label>
            <button class="control" type="submit" :disabled="pending || !instruction">生成调整版</button>
          </form>
        </template>
        <p v-else-if="!error" class="hint">生成后可在这里查看品牌定位和执行计划。</p>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef } from 'vue'
import { ApiError } from '@/api/client'
import { exportBrandPlan, generateBrandPlan, type BrandBrief, type BrandPlan, type BrandPlanRequest } from '@/api/endpoints/brandOperations'
import type { ExportFormat } from '@/api/endpoints/export'
import type { Task } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import { documentFileTypes, extractFile } from '@/api/endpoints/fileIntake'
import { fileRows, productFileFields } from '@/data/fileFields'
import FieldSelect from '@/components/common/FieldSelect.vue'
import StreamText from '@/components/common/StreamText.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import ReportAutofill from '@/components/report/ReportAutofill.vue'

async function importBrandFile(file: File, signal: AbortSignal) {
  const source = await extractFile(file, signal)
  if (signal.aborted || pending.value) return
  const rows = fileRows(source, {
    product: productFileFields.product, market: productFileFields.market, channel: [...productFileFields.platform, '运营渠道'],
    brand: ['品牌', '品牌名', '品牌名称'], notes: ['补充资料', '运营资料', '卖点', '预算'],
  }, (keys) => keys.length > 0)
  if (rows.length > 1) throw new Error('文件中有多条运营资料，请只保留要分析的一条。')
  const row = rows[0]
  if (brief.product && row?.product && !reportMatchesProduct(brief.product, row.product)) {
    throw new Error('附件商品与当前商品不同，请核对后再导入。')
  }
  const notes = row?.notes || (!row ? Array.from(source.text).slice(0, 800).join('') : '')
  if (!fillReportBlanks(brief, {
    product: row?.product?.slice(0, 120), market: row?.market?.slice(0, 80),
    channel: row?.channel?.slice(0, 100), brand: row?.brand?.slice(0, 80), notes: notes.slice(0, 800),
  })) throw new Error('没有可填写的空白字段。')
  return notes.length === 800 && source.text.length > 800 ? '已带入前 800 个字，请核对其余资料。' : '运营资料已带入，请核对后生成方案。'
}
import { brandExampleBrief, brandExamplePlan, brandGoals } from '@/data/brandOperations'
import { fillReportBlanks, reportMatchesProduct, type ReportFillResult } from '@/data/reportAutofill'
import { downloadBlob } from '@/utils/downloadBlob'

const props = defineProps<{ report?: unknown }>()
const sourceId = computed(() => typeof props.report === 'string' ? props.report : '')
const periodOptions = ([7, 30, 90] as const).map((value) => ({ value, label: `${value} 天` }))
const exportFormats: readonly { label: string; value: ExportFormat }[] = [
  { label: 'Markdown (.md)', value: 'md' },
  { label: 'Word (.docx)', value: 'docx' },
  { label: 'PDF (.pdf)', value: 'pdf' },
]
const brief = reactive<BrandBrief>({ product: '', brand: '', market: '', channel: '', goal: 'launch', days: 30, notes: '' })
const completed = shallowRef<{ plan: BrandPlan; brief: BrandBrief }>()
const exampleVisible = ref(false)
const visiblePlan = computed(() => exampleVisible.value ? { plan_markdown: brandExamplePlan, demo: true } : completed.value?.plan)
const streamText = ref('')
const instruction = ref('')
const pending = ref(false)
const error = ref('')
const message = ref('')
const copyMessage = ref('')
const copyFallback = ref(false)
const exportFormat = ref<ExportFormat>('md')
const exportError = ref('')
const exporting = ref(false)
const exportController = new AbortController()
const planHeading = ref<HTMLElement>()
let active: AbortController | undefined
onBeforeUnmount(() => {
  active?.abort()
  exportController.abort()
})

function applyReport({ info }: Task): ReportFillResult {
  const product = info.product.trim().slice(0, 120)
  if (!reportMatchesProduct(brief.product, product)) return 'different-product'
  return fillReportBlanks(brief, {
    product,
    market: info.market?.trim().slice(0, 80),
    channel: info.platform?.trim().slice(0, 100),
    notes: [info.selling_points, info.params].filter(Boolean).join('\n').trim().slice(0, 800),
  })
}

function clearMessages(): void {
  error.value = message.value = copyMessage.value = exportError.value = ''
  copyFallback.value = false
}

function focusPlan(): void {
  void nextTick(() => planHeading.value?.focus())
}

function showExample(): void {
  if (pending.value) return
  clearMessages()
  exampleVisible.value = !exampleVisible.value
  if (exampleVisible.value) focusPlan()
}

function fillExample(): void {
  for (const key of ['product', 'brand', 'market', 'channel', 'notes'] as const) brief[key] ||= brandExampleBrief[key]
  message.value = '已用示例补齐空白资料。'
}

async function run(body: BrandPlanRequest): Promise<void> {
  if (pending.value) return
  clearMessages()
  exampleVisible.value = false
  const request = new AbortController()
  active = request
  pending.value = true
  streamText.value = ''
  try {
    const plan = await generateBrandPlan(body, request.signal, (text) => {
      if (active === request) streamText.value = text
    })
    if (active !== request) return
    completed.value = { plan, brief: body.brief }
    instruction.value = ''
    focusPlan()
  } catch (cause) {
    if (active !== request) return
    error.value = cause instanceof ApiError && [404, 501].includes(cause.status)
      ? '当前服务尚未接通品牌运营 Agent。可以先查看示例。'
      : cause instanceof ApiError && cause.status === 429 ? '请求过多，请稍后再试。' : '方案生成失败，请重试。'
  } finally {
    if (active === request) {
      active = undefined
      pending.value = false
      streamText.value = ''
    }
  }
}

function generate(): void {
  if (brief.product.trim()) void run({ brief: { ...brief } })
}

function revise(): void {
  const previous = completed.value
  if (!previous || !instruction.value.trim()) return
  void run({
    brief: { ...previous.brief },
    revision: { instruction: instruction.value.trim(), previous_plan: previous.plan.plan_markdown },
  })
}

function stop(): void {
  active?.abort()
  active = undefined
  pending.value = false
  streamText.value = ''
  message.value = '已停止接收。'
}

async function copyPlan(): Promise<void> {
  if (!visiblePlan.value) return
  try {
    await navigator.clipboard.writeText(visiblePlan.value.plan_markdown)
    copyMessage.value = '已复制方案。'
  } catch {
    copyFallback.value = true
    copyMessage.value = '请在 Markdown 原文中手动复制。'
  }
}

async function exportPlan(): Promise<void> {
  const plan = visiblePlan.value
  if (!plan || pending.value || exporting.value) return
  const format = exportFormat.value
  const source = exampleVisible.value ? '示例' : completed.value?.brief.product ?? ''
  const name = source.replace(/[<>:"/\\|?*]/g, '-').trim().slice(0, 60)
  const filename = `${name ? name + '-' : ''}品牌运营方案.${format}`
  exporting.value = true
  exportError.value = ''
  try {
    const blob = format === 'md'
      ? new Blob([plan.plan_markdown], { type: 'text/markdown;charset=utf-8' })
      : (await exportBrandPlan(plan, source, format, exportController.signal)).blob
    if (exportController.signal.aborted) return
    if (!blob.size) throw new Error('Empty export')
    downloadBlob(blob, filename)
  } catch (cause) {
    if (exportController.signal.aborted) return
    exportError.value = cause instanceof ApiError && [404, 501].includes(cause.status)
      ? 'Word 和 PDF 导出服务尚未接入。可先导出 Markdown。' : '导出失败，请稍后重试。'
  } finally {
    exporting.value = false
  }
}
</script>

<style scoped>
h1,h2,p { margin: 0; overflow-wrap: anywhere; }
h1 { font-size: var(--fs-title); line-height: var(--lh-title); }
h1 .app-icon { color: var(--c-primary); }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
.panel, fieldset, .revision { display: grid; gap: var(--sp-3); min-width: 0; }
.panel { padding: var(--sp-4);  }
fieldset { margin: 0; padding: 0; border: 0; }
.field-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: var(--sp-2); }
label { display: grid; min-width: 0; gap: var(--sp-1); font-weight: 650; }
label:first-child .required { color: var(--c-ink-2); font-size: 12px; font-weight: 500; }
.choice-field { display: grid; gap: var(--sp-1); min-width: 0; }
:is(input,textarea) { width: 100%; min-width: 0; min-height: var(--h-control); padding: var(--sp-2) var(--sp-3); border: 1px solid var(--c-input-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-ink); font: inherit; }
textarea { resize: vertical; }
.actions,.plan-head { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.plan-head h2 { flex: 1 1 110px; }
.plan-export { display: grid; grid-template-columns: minmax(0, 12rem) auto; gap: var(--sp-2); justify-content: start; }
.preview-pane { padding: var(--sp-3); border-radius: var(--r-control); background: var(--c-bg); }
.preview-pane { display: grid; gap: var(--sp-2); }
.control { justify-self: start; min-height: var(--h-control); padding-inline: var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); font: inherit; cursor: pointer; }
.primary { border-color: var(--c-primary); background: var(--c-primary); color: var(--c-card); font-weight: 650; }
.control:hover:not(:disabled) { border-color: var(--c-primary); }
.primary:hover:not(:disabled) { background: var(--c-primary-hover); }
.control:disabled { color: var(--c-ink-2); background: var(--c-disabled); border-color: var(--c-line); cursor: default; }
.error { color: var(--c-red); }
.hint { color: var(--c-ink-2); }
.demo { padding-inline: var(--sp-2); border-radius: var(--r-control); color: var(--c-yellow); background: var(--c-yellow-bg); }
.revision { padding-top: var(--sp-3); border-top: 1px solid var(--c-line); }
:is(input,textarea,button):focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 360px) { .field-grid { grid-template-columns: minmax(0,1fr); } }
</style>
