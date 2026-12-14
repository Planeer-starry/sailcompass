<template>
  <div class="compare-page">
    <header class="compare-heading">
      <div class="heading-group">
        <span class="heading-icon"><AppIcon name="compare" /></span>
        <div>
          <h1>竞品分析</h1>
          <p>将自家商品与最多 4 件竞品并排核对，比较标价、规格和主要卖点。</p>
        </div>
      </div>
      <div class="heading-actions">
        <button type="button" class="action-button" :disabled="analysisPending" @click="showExample">
          <AppIcon name="book" /> 查看分析示例
        </button>
        <button type="button" class="action-button" @click="openHistory">
          <AppIcon name="calendar" /> 历史分析
        </button>
      </div>
    </header>

    <nav class="workflow" aria-label="竞品分析流程">
      <ol>
        <li v-for="(step, index) in steps" :key="step.label">
          <button type="button" :aria-current="activeStep === index ? 'step' : undefined" @click="goToStep(index)">
            <span class="step-number">{{ String(index + 1).padStart(2, '0') }}</span>
            <span class="step-label">{{ step.label }}</span>
          </button>
        </li>
      </ol>
    </nav>

    <form ref="form" id="compare-form" novalidate @submit.prevent="compareProducts">
      <section ref="intakeSection" class="compare-panel compare-intake" aria-labelledby="intake-title">
        <header class="section-label">
          <div><h2 id="intake-title">导入商品资料</h2><p>选择一种方式开始，导入后可继续核对和编辑。</p></div>
        </header>
        <div class="intake-methods" role="group" aria-label="商品资料导入方式">
          <button v-for="method in methods" :key="method.id" type="button" class="method-button"
            :aria-pressed="activeMethod === method.id" @click="chooseMethod(method.id)">
            <AppIcon :name="method.icon" /><span>{{ method.label }}</span>
          </button>
        </div>
        <div v-if="activeMethod !== 'manual'" class="intake-body">
          <div v-show="activeMethod === 'link'" class="link-intake">
            <div class="intake-target">
              <label for="compare-import-target">填入商品</label>
              <FieldSelect v-model="importTarget" input-id="compare-import-target" label="填入商品" :options="targetOptions" />
            </div>
            <CompetitorLinkImport :key="targetProduct.id" :product="targetProduct" :own="targetProduct.id === products[0].id"
              :source-error="fieldErrors[targetProduct.id]?.source" flat
              @update-source="targetProduct.source = $event" @apply="applyLinkImport" />
          </div>
          <FileDrop v-show="activeMethod === 'file'" :accept="documentFileTypes" title="拖入竞品表格或资料"
            hint="支持 Excel / CSV 等格式。第一条为自家商品，后续为竞品。"
            :disabled="importing" :read="importComparisonFile" />
          <div v-show="activeMethod === 'report'" class="report-intake">
            <p v-if="importing" role="status">正在读取报告资料…</p>
            <p v-else-if="importError" class="form-error" role="alert">{{ importError }}</p>
            <ReportAutofill :key="route.fullPath" :available="canFillFromReport" :disabled="importing" :apply="applyReport" />
            <p v-if="!canFillFromReport && !importedInfo">自家商品名称、规格和卖点已填写，可直接核对商品资料。</p>
          </div>
        </div>
        <section v-if="importedInfo" class="import-context" aria-label="报告导入信息">
          <div class="context-top">
            <AppIcon name="check" />
            <strong>已导入{{ sourceReport ? '报告' : '工作台' }}资料{{ sourceReport?.demo ? ' · 演示' : '' }}</strong>
            <span>{{ [importedInfo.category, importedInfo.platform, importedInfo.market, ...importedInfo.languages].filter(Boolean).join(' · ') || importedInfo.product }}</span>
            <a v-if="sourceReport" :href="'#/report/' + encodeURIComponent(sourceReport.id)">查看原报告 <AppIcon name="arrow" /></a>
          </div>
          <label v-if="sourceReportId" class="report-option"><input v-model="includeReport" type="checkbox" :disabled="analysisPending" /> 将来源报告内容纳入本次 AI 分析</label>
          <details v-if="overflowFields.length">
            <summary>查看超出对比表字数限制的原始商品资料</summary>
            <dl class="context-section context-fields">
              <div v-for="{ label, value } in overflowFields" :key="label"><dt>{{ label }}</dt><dd>{{ value }}</dd></div>
            </dl>
          </details>
          <details v-if="importedSections.length">
            <summary>查看导入的报告正文</summary>
            <details v-for="{ key, content } in importedSections" :key="key" class="context-section">
              <summary>{{ sectionLabels[key] }}</summary>
              <MarkdownView :content="content" />
            </details>
          </details>
        </section>
      </section>

      <section class="workspace-section" aria-labelledby="compare-input-title">
        <header class="section-label">
          <div>
            <h2 id="compare-input-title">商品资料</h2>
            <p>填写商品名称即可对比。差价按同币种标价计算，请核对规格、包装件数和税运口径。</p>
          </div>
        </header>
        <ul class="readiness" aria-label="商品资料状态">
          <li v-for="(item, index) in products" :key="item.id">
            <span>{{ productLabel(index) }}</span>
            <strong v-if="index === 0">{{ completeness(item) }}%</strong>
            <strong v-else :data-complete="completeness(item) === 100">{{ completeness(item) === 100 ? '资料完整' : '待补充' }}</strong>
          </li>
          <li v-if="products.length <= MAX_COMPETITORS" class="empty-rival"><span>竞品 {{ products.length }}</span><strong>尚未添加</strong></li>
        </ul>
        <div class="product-grid">
          <section ref="ownSection" class="product-column" aria-label="自家商品资料" @focusin="activeStep = 0">
            <ComparisonProductCard v-model="products[0]" title="自家商品" own expanded
              :data-product-id="products[0].id" :errors="fieldErrors[products[0].id]" :can-duplicate="canDuplicate(products[0])"
              @link="openLinkImport(products[0].id)" @duplicate="duplicateProduct(products[0])" />
          </section>
          <section ref="rivalsSection" class="product-column rivals" aria-labelledby="rivals-title" @focusin="activeStep = 1">
            <header class="rivals-head">
              <h3 id="rivals-title">竞品列表 <span>{{ products.length - 1 }} / {{ MAX_COMPETITORS }}</span></h3>
              <button type="button" class="action-button" :disabled="products.length > MAX_COMPETITORS" @click="addProduct()">
                <AppIcon name="plus" /> 添加竞品
              </button>
            </header>
            <p v-if="products.length === 1" class="empty-state">至少添加一件竞品后即可开始分析。</p>
            <ComparisonProductCard v-for="(item, index) in products.slice(1)" :key="item.id" v-model="products[index + 1]"
              :title="productLabel(index + 1)" :expanded="expandedRivals.has(item.id)" :data-product-id="item.id"
              :errors="fieldErrors[item.id]" :can-duplicate="canDuplicate(item)" @toggle="toggleRival(item.id)"
              @link="openLinkImport(item.id)" @duplicate="duplicateProduct(item)" @remove="removeProduct(item.id)" />
          </section>
        </div>
      </section>
    </form>

    <footer ref="actionBar" class="compare-actions" aria-label="竞品分析操作">
      <div class="action-status">
        <span class="action-status-icon"><AppIcon name="compare" /></span>
        <div>
          <strong>已录入 {{ filledCount }} 件商品</strong>
          <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>
          <p v-else-if="saveError" class="form-error" role="alert">{{ saveError }}</p>
          <p v-else-if="saveNotice" role="status">{{ saveNotice }}</p>
          <p v-else>{{ ready ? '资料已就绪，可以开始对比' : '填写自家商品和至少一件竞品的名称' }}</p>
        </div>
      </div>
      <div class="action-buttons">
        <button type="button" class="action-button" :disabled="!scope || !products.some(hasProductDetails)" @click="saveDraft">
          <AppIcon name="draft" /> 保存草稿
        </button>
        <button form="compare-form" type="submit" class="action-button start-analysis"
          :disabled="importing || analysisPending">
          <AppIcon name="spark" /> {{ analysisPending ? '正在分析…' : '开始 AI 竞品分析' }}
        </button>
      </div>
    </footer>


    <section
      v-if="result"
      class="workspace-section results"
      aria-labelledby="compare-result-title"
    >
      <header class="section-label">
        <div>
          <h2 id="compare-result-title" ref="resultHeading" tabindex="-1">对比结果</h2>
          <p>{{ result.kind === 'example' ? '以下为虚构商品与报价，用于演示对比。' : result.hasDemoSource ? '含从演示接口导入的资料，请核对商品原始信息。' : '请结合站点、规格和采集时间判断差异。' }}</p>
        </div>
        <span class="result-tag" :class="{ 'result-tag--example': result.kind === 'example' || result.hasDemoSource }">
          {{ result.kind === 'example' ? '示例数据' : result.hasDemoSource ? '含演示资料' : result.kind === 'history' ? '历史记录' : '本次资料' }}
        </span>
      </header>

      <aside v-if="quoteSummary" class="quote-context" aria-label="标价对比依据">
        <div>
          <h3>同币种标价对比</h3>
          <p>未自动换汇，也未按容量、包装件数或税运差异折算。请先核对原始规格，再判断价格优势。</p>
        </div>
        <dl>
          <div><dt>可计算差价</dt><dd>{{ quoteSummary.matched }} 件</dd></div>
          <div><dt>币种不同</dt><dd>{{ quoteSummary.mixed }} 件</dd></div>
          <div><dt>缺少报价</dt><dd>{{ quoteSummary.missing }} 件</dd></div>
        </dl>
      </aside>

      <CompetitorAnalysis
        :key="result.id"
        ref="analysisPanel"
        :comparison="result.comparison"
        :example="result.kind === 'example'"
        :initial="result.initial"
        :source-report-id="result.sourceReportId"
        v-model:include-report="includeReport"
        @pending="analysisPending = $event"
        @complete="rememberAnalysis"
      />

      <div class="table-scroll bento-card">
        <table class="comparison-table" aria-label="商品对比表">
          <thead>
            <tr>
              <th scope="col">对比维度</th>
              <th v-for="(item, index) in result.items" :key="item.id" scope="col">
                <span>{{ index === 0 ? '自家商品' : `竞品 ${index}` }}</span>
                <strong>{{ item.name }}</strong>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="field in comparisonFields" :key="field.key">
              <th scope="row">{{ field.label }}</th>
              <td v-for="item in result.items" :key="item.id">
                <span v-if="field.key === 'gap'" class="difference" :data-tone="item.gap.tone">{{ item.gap.label }}</span>
                <a
                  v-else-if="field.key === 'sourceUrl' && item.sourceUrl"
                  :href="item.sourceUrl"
                  target="_blank"
                  rel="noopener noreferrer"
                  :aria-label="`查看${item.name}的来源（新窗口）`"
                >查看来源 <AppIcon name="arrow" /></a>
                <span v-else>{{ item[field.key] || '未录入' }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="result-cards">
        <article v-for="(item, index) in result.items" :key="item.id" class="result-card bento-card">
          <header>
            <span>{{ index === 0 ? '自家商品' : `竞品 ${index}` }}</span>
            <h3>{{ item.name }}</h3>
          </header>
          <dl>
            <div v-for="field in comparisonFields" :key="field.key">
              <dt>{{ field.label }}</dt>
              <dd>
                <span v-if="field.key === 'gap'" class="difference" :data-tone="item.gap.tone">{{ item.gap.label }}</span>
                <a
                  v-else-if="field.key === 'sourceUrl' && item.sourceUrl"
                  :href="item.sourceUrl"
                  target="_blank"
                  rel="noopener noreferrer"
                  :aria-label="`查看${item.name}的来源（新窗口）`"
                >查看来源 <AppIcon name="arrow" /></a>
                <span v-else>{{ item[field.key] || '未录入' }}</span>
              </dd>
            </div>
          </dl>
        </article>
      </div>
    </section>
    <dialog ref="historyDialog" class="history-dialog" aria-labelledby="history-title" @click.self="historyDialog?.close()">
      <div class="history-body">
        <header class="section-label">
          <div><h2 id="history-title">历史分析</h2><p>此浏览器为当前账号保留的分析记录与草稿。</p></div>
          <button type="button" class="action-button" aria-label="关闭历史分析" @click="historyDialog?.close()"><AppIcon name="close" /></button>
        </header>
        <div v-if="savedWorkspace.draft?.length" class="history-entry">
          <div><strong>已保存草稿</strong><p>{{ savedWorkspace.draft[0].name || '未命名商品' }}</p></div>
          <button type="button" class="action-button" :disabled="importing || analysisPending" @click="restoreDraft">恢复草稿</button>
        </div>
        <p v-if="!savedWorkspace.history.length" class="empty-state">暂无分析记录。完成一次 AI 分析后会在这里显示。</p>
        <ol v-else class="history-list">
          <li v-for="entry in savedWorkspace.history" :key="entry.date" class="history-entry">
            <div>
              <strong>{{ entry.products[0].name }}</strong>
              <p>{{ historyDate.format(entry.date) }} · {{ entry.products.length - 1 }} 件竞品{{ entry.response.demo || entry.hasDemoSource ? ' · 演示' : '' }}</p>
            </div>
            <button type="button" class="action-button" :disabled="analysisPending" @click="openSavedAnalysis(entry)">查看结果</button>
          </li>
        </ol>
      </div>
    </dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { COMPETITOR_CURRENCIES, type AnalysisResponse, type ComparisonProduct, type ComparisonRequest } from '@/api/endpoints/competitors'
import { getTask, type Task, type TaskInfo } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import ReportAutofill from '@/components/report/ReportAutofill.vue'
import ComparisonProductCard from '@/components/workbench/ComparisonProductCard.vue'
import CompetitorAnalysis from '@/components/workbench/CompetitorAnalysis.vue'
import CompetitorLinkImport from '@/components/workbench/CompetitorLinkImport.vue'
import { useReportDraftScope } from '@/composables/useReportDraftScope'
import { documentFileTypes, extractFile } from '@/api/endpoints/fileIntake'
import { fileRows, productFileFields } from '@/data/fileFields'
import {
  MAX_COMPETITORS, completeness, hasProductDetails, readComparisonWorkspace, validateProduct, writeComparisonWorkspace,
  type CompareProduct, type ComparisonHistory, type ProductErrors,
} from '@/data/comparisonWorkspace'
import { formatPrice, priceInMinorUnits, sourceUrl, type ImportPatch } from '@/data/competitorProducts'
import { fillReportBlanks, reportMatchesProduct, type ReportFillResult } from '@/data/reportAutofill'
import { isSerialWorkflow, LEGACY_STAGE_LABELS, reportStages, STAGE_LABELS } from '@/data/reportWorkflow'
import { usePrefillStore } from '@/stores/prefill'
import { useTaskStore } from '@/stores/task'

interface PriceGap {
  label: string
  tone: 'lower' | 'higher' | 'neutral'
}
interface ComparisonItem {
  id: number
  name: string
  brand: string
  notes: string
  quote: string
  specs: string
  sellingPoints: string
  sourceUrl: string
  gap: PriceGap
}
interface ComparisonResult {
  id: number
  kind: 'manual' | 'example' | 'history'
  items: ComparisonItem[]
  products: CompareProduct[]
  hasDemoSource: boolean
  comparison: ComparisonRequest
  sourceReportId?: string
  initial?: AnalysisResponse
}

const comparisonFields = [
  { key: 'quote', label: '报价' },
  { key: 'gap', label: '自家相对报价' },
  { key: 'brand', label: '品牌' },
  { key: 'specs', label: '核心规格' },
  { key: 'sellingPoints', label: '主要卖点' },
  { key: 'sourceUrl', label: '资料来源' },
  { key: 'notes', label: '备注' },
] as const

const steps = [{ label: '商品资料录入' }, { label: '竞品信息补充' }, { label: 'AI 对比分析' }]
const methods = [
  { id: 'link', label: '商品链接', icon: 'link' },
  { id: 'file', label: 'Excel / CSV 表格', icon: 'upload' },
  { id: 'report', label: '产品分析报告', icon: 'report' },
  { id: 'manual', label: '手动填写', icon: 'edit' },
] as const
type Method = (typeof methods)[number]['id']
let nextId = 0
let nextResultId = 0

function blankProduct(): CompareProduct {
  return { id: ++nextId, name: '', brand: '', price: '', currency: 'USD', specs: '', sellingPoints: '', source: '', notes: '', image: '' }
}

const products = ref<CompareProduct[]>([blankProduct(), blankProduct()])
const expandedRivals = ref(new Set<number>())
const importTarget = ref(products.value[0].id)
const activeMethod = ref<Method>('link')
const activeStep = ref(0)
const targetOptions = computed(() => products.value.map((product, index) => ({ value: product.id, label: productLabel(index) })))
const targetProduct = computed(() => products.value.find(({ id }) => id === importTarget.value) ?? products.value[0])
const canFillFromReport = computed(() => {
  const own = products.value[0]
  return [own.name, own.specs, own.sellingPoints].some((value) => !value.trim())
})
const filledCount = computed(() => products.value.filter(({ name }) => name.trim()).length)
const eligibleProducts = computed(() => [products.value[0], ...products.value.slice(1).filter(hasProductDetails)])
const errors = computed(() => Object.fromEntries(eligibleProducts.value.flatMap((product) => {
  const issues = validateProduct(product)
  return Object.keys(issues).length ? [[product.id, issues] as const] : []
})))
const ready = computed(() => eligibleProducts.value.length >= 2 && !Object.keys(errors.value).length)
const submitted = ref(false)
const fieldErrors = computed<Record<number, ProductErrors>>(() => submitted.value ? errors.value : {})
const result = ref<ComparisonResult | null>(null)
// 数字与下方对比表使用同一份快照，不能拿表单中刚编辑的报价重算旧报告。
const quoteSummary = computed(() => {
  if (!result.value) return null
  const { own_product, competitors } = result.value.comparison
  const summary = { matched: 0, mixed: 0, missing: 0 }
  for (const { quote } of competitors) {
    if (!own_product.quote || !quote) summary.missing++
    else if (own_product.quote.currency !== quote.currency) summary.mixed++
    else summary.matched++
  }
  return summary
})
const form = ref<HTMLFormElement>()
const intakeSection = ref<HTMLElement>()
const ownSection = ref<HTMLElement>()
const rivalsSection = ref<HTMLElement>()
const actionBar = ref<HTMLElement>()
const resultHeading = ref<HTMLElement>()
const analysisPanel = ref<InstanceType<typeof CompetitorAnalysis>>()
const historyDialog = ref<HTMLDialogElement>()
const route = useRoute()
const taskStore = useTaskStore()
const prefillStore = usePrefillStore()
const { scope } = useReportDraftScope()
const importedInfo = ref<TaskInfo | null>(null)
const sourceReport = ref<Task | null>(null)
const includeReport = ref(false)
const sourceReportId = computed(() => sourceReport.value && products.value[0].name.trim()
  && reportMatchesProduct(products.value[0].name, sourceReport.value.info.product.trim().slice(0, 100))
  ? sourceReport.value.id : undefined)
const sectionLabels = computed(() => isSerialWorkflow(sourceReport.value?.workflow_version) ? STAGE_LABELS : LEGACY_STAGE_LABELS)
const importing = ref(false)
const importError = ref('')
const analysisPending = ref(false)
const saveNotice = ref('')
const saveError = ref('')
const historyDate = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'short', timeStyle: 'short' })
const savedWorkspace = ref<ReturnType<typeof readComparisonWorkspace>>({ history: [] })
const formError = computed(() => {
  if (!submitted.value || ready.value) return ''
  const invalid = eligibleProducts.value.find((product) => errors.value[product.id])
  if (invalid) return `${productLabel(products.value.indexOf(invalid))} · ${Object.values(errors.value[invalid.id])[0]}`
  return '至少录入一件竞品的商品名称。'
})
const overflowFields = computed(() => {
  const info = importedInfo.value
  if (!info) return []
  return [
    { label: '商品名称', value: info.product, limit: 100 },
    { label: '核心规格', value: info.params, limit: 240 },
    { label: '主要卖点', value: info.selling_points, limit: 240 },
  ].filter(({ value, limit }) => value?.trim().length > limit)
})
const importedSections = computed(() => {
  const task = sourceReport.value
  return task ? reportStages(task.workflow_version)
    .map((key) => ({ key, content: task.sections[key] ?? '' })).filter(({ content }) => content) : []
})

function productLabel(index: number): string { return index === 0 ? '自家商品' : `竞品 ${index}` }

function goToStep(index: number): void {
  activeStep.value = index
  const destination = index === 0 ? intakeSection.value : index === 1 ? rivalsSection.value : resultHeading.value ?? actionBar.value
  destination?.scrollIntoView({ block: index === 2 && !result.value ? 'end' : 'start' })
  if (index === 2) (resultHeading.value ?? actionBar.value?.querySelector<HTMLButtonElement>('[type="submit"]'))?.focus({ preventScroll: true })
}

function chooseMethod(method: Method): void {
  activeMethod.value = method
  if (method === 'manual') focusProduct(products.value[0].id)
  else activeStep.value = 0
}

function openLinkImport(id: number): void {
  importTarget.value = id
  activeMethod.value = 'link'
  activeStep.value = 0
  void nextTick(() => {
    intakeSection.value?.scrollIntoView({ block: 'start' })
    intakeSection.value?.querySelector<HTMLInputElement>('input[type="url"]')?.focus({ preventScroll: true })
  })
}

function applyLinkImport(patch: ImportPatch, demo: boolean): void {
  const product = targetProduct.value
  Object.assign(product, patch, { imported: { source: '商品链接', fields: { ...patch, source: product.source }, demo } })
  if (demo) product.containsDemoImport = true
  if (product.id !== products.value[0].id) expandedRivals.value.add(product.id)
}

async function importComparisonFile(file: File, signal: AbortSignal): Promise<string | void> {
  const source = await extractFile(file, signal)
  if (signal.aborted || importing.value) return
  if (source.truncated) throw new Error('附件未完整解析，请拆分后重新导入。当前商品资料已保留。')
  const rows = fileRows(source, {
    name: productFileFields.product, specs: productFileFields.params, sellingPoints: productFileFields.selling_points,
    price: ['价格', '报价', '单价'], currency: ['货币', '币种'], source: ['链接', '商品链接', '来源链接', 'url'],
    brand: ['品牌', '品牌名称'], notes: ['备注', '其他商品信息', '其他信息'],
  }, (keys) => keys.includes('name'))
  if (!rows.length || rows.some((row) => !row.name)) throw new Error('请提供商品名称列，并检查每条商品记录。')
  if (rows.length > MAX_COMPETITORS + 1) throw new Error('每次最多导入自家商品和 4 个竞品。')
  const next = products.value.map((item) => ({ ...item }))
  for (const [index, row] of rows.entries()) {
    const item = next[index] ?? blankProduct()
    if (!reportMatchesProduct(item.name, row.name!)) {
      throw new Error('附件与当前商品顺序或名称不同，请核对后重新导入。')
    }
    const fields = {
      name: row.name?.slice(0, 100), specs: row.specs?.slice(0, 240), sellingPoints: row.sellingPoints?.slice(0, 240),
      source: row.source?.slice(0, 2048), brand: row.brand?.slice(0, 80), notes: row.notes?.slice(0, 500),
    }
    fillReportBlanks(item, fields)
    const currency = COMPETITOR_CURRENCIES.find((value) => value === row.currency?.toUpperCase())
    if (!item.price && row.price) {
      if (!currency) throw new Error(`第 ${index + 1} 条记录的报价需要受支持的币种，例如 USD。`)
      if (row.price.length > 14 || priceInMinorUnits(row.price, currency) === null) {
        throw new Error('第 ' + (index + 1) + ' 条记录的报价格式不正确，请核对金额和币种。')
      }
      item.currency = currency
      item.price = row.price
    }
    item.imported = { source: file.name, fields: { ...fields, price: row.price, currency } }
    next[index] = item
  }
  products.value = next
  for (const item of next.slice(1, rows.length)) expandedRivals.value.add(item.id)
  clearResult()
  const incomplete = next.slice(0, rows.length).filter((item) => completeness(item) < 100).length
  return `导入成功 · ${rows.length} 件商品${incomplete ? `，${incomplete} 件资料待补充` : ''}。`
}

function applyImport(info: TaskInfo, task: Task | null, linkSource = false): ReportFillResult {
  const own = products.value[0]
  const name = info.product.trim().slice(0, 100)
  if (!reportMatchesProduct(own.name, name)) return 'different-product'
  const fields = { name, specs: info.params?.trim().slice(0, 240), sellingPoints: info.selling_points?.trim().slice(0, 240) }
  const filled = fillReportBlanks(own, fields)
  if (filled || linkSource) {
    own.imported = { source: task ? '产品分析报告' : '报告工作台', fields, demo: task?.demo }
    if (task?.demo && filled) own.containsDemoImport = true
    importedInfo.value = info
    sourceReport.value = task
    includeReport.value = false
    clearResult()
  }
  return filled
}

function applyReport(task: Task): ReportFillResult { return applyImport(task.info, task) }

watch([() => route.query.report, () => route.query.draft], async ([reportId, draft], _, onCleanup) => {
  const request = new AbortController()
  onCleanup(() => request.abort())
  importing.value = false
  importError.value = ''
  sourceReport.value = null
  importedInfo.value = null
  includeReport.value = false
  clearResult()
  if (typeof reportId === 'string' && reportId) {
    activeMethod.value = 'report'
    importing.value = true
    try {
      const task = taskStore.current?.id === reportId ? taskStore.current : (await getTask(reportId, request.signal)).task
      if (request.signal.aborted) return
      if (task.id !== reportId || !task.info.product.trim()) throw new Error('Missing product')
      if (applyImport(task.info, task, true) === 'different-product') {
        importError.value = '来源报告的商品与当前自家商品不同，已保留表单资料。'
      }
    } catch {
      if (!request.signal.aborted) importError.value = '报告资料读取失败，可返回原报告重试或手动录入。'
    } finally {
      if (!request.signal.aborted) importing.value = false
    }
  } else if (draft === '1') {
    activeMethod.value = 'report'
    const info = prefillStore.comparisonDraft
    if (!info) importError.value = '此页面已失去工作台草稿，可返回工作台重新导入或手动录入。'
    else if (applyImport(info, null, true) === 'different-product') {
      importError.value = '工作台草稿的商品与当前自家商品不同，已保留表单资料。'
    } else if (prefillStore.comparisonCandidates.length && !products.value.slice(1).some(hasProductDetails)) {
      const rivals = prefillStore.comparisonCandidates.slice(0, MAX_COMPETITORS)
        .map((item) => ({ ...blankProduct(), name: item.product.slice(0, 100), specs: item.params.slice(0, 240), sellingPoints: item.selling_points.slice(0, 240) }))
      products.value = [products.value[0], ...rivals]
      prefillStore.comparisonCandidates = []
    }
  }
}, { immediate: true })

watch(products, () => {
  saveNotice.value = ''
  if (result.value?.kind === 'manual') {
    result.value = null
    analysisPending.value = false
  }
}, { deep: true, flush: 'sync' })

function clearResult(): void {
  result.value = null
  analysisPending.value = false
  submitted.value = false
}

function canDuplicate(product: CompareProduct): boolean {
  return products.value.length <= MAX_COMPETITORS && hasProductDetails(product)
}

function addProduct(copy?: CompareProduct): void {
  if (products.value.length > MAX_COMPETITORS) return
  const item = blankProduct()
  if (copy) Object.assign(item, copy, { id: item.id })
  products.value.push(item)
  expandedRivals.value.add(item.id)
  focusProduct(item.id)
}

function duplicateProduct(product: CompareProduct): void { addProduct(product) }

function toggleRival(id: number): void {
  if (!expandedRivals.value.delete(id)) expandedRivals.value.add(id)
}

function removeProduct(id: number): void {
  const index = products.value.findIndex((item) => item.id === id)
  if (index < 1) return
  products.value.splice(index, 1)
  expandedRivals.value.delete(id)
  if (importTarget.value === id) importTarget.value = products.value[0].id
  void nextTick(() => rivalsSection.value?.querySelector<HTMLButtonElement>('header button:not(:disabled)')?.focus({ preventScroll: true }))
}

function focusProduct(id: number, invalid = false): void {
  if (id !== products.value[0].id) expandedRivals.value.add(id)
  void nextTick(() => {
    const selector = invalid ? '[aria-invalid="true"]' : 'input[required]'
    form.value?.querySelector<HTMLElement>(`[data-product-id="${id}"] ${selector}`)?.focus()
  })
}

function gapFor(own: CompareProduct, competitor: CompareProduct, sameItem: boolean): PriceGap {
  if (sameItem) return { label: '基准商品', tone: 'neutral' }
  const ownPrice = priceInMinorUnits(own.price, own.currency)
  const rivalPrice = priceInMinorUnits(competitor.price, competitor.currency)
  if (ownPrice === null || rivalPrice === null) return { label: '报价缺失', tone: 'neutral' }
  if (own.currency !== competitor.currency) return { label: '币种不同', tone: 'neutral' }
  const delta = rivalPrice - ownPrice
  if (!delta) return { label: '同价', tone: 'neutral' }
  const amount = formatPrice(Math.abs(delta), own.currency)
  return delta > 0 ? { label: `自家低 ${amount}`, tone: 'lower' } : { label: `自家高 ${amount}`, tone: 'higher' }
}

async function showResult(kind: ComparisonResult['kind'], entries: CompareProduct[], initial?: AnalysisResponse, hasDemoSource = entries.some((item) => item.containsDemoImport)): Promise<void> {
  const own = entries[0]
  const records = entries.map((product): ComparisonProduct => {
    const price = priceInMinorUnits(product.price, product.currency)
    return {
      name: product.name.trim(),
      quote: price === null ? null : { amount_minor: price, currency: product.currency },
      specs: product.specs.trim() || null,
      selling_points: product.sellingPoints.trim() || null,
      source_url: sourceUrl(product.source) || null,
    }
  })
  const id = ++nextResultId
  result.value = {
    id, kind, initial, hasDemoSource,
    sourceReportId: kind === 'manual' ? sourceReportId.value : undefined,
    comparison: { own_product: records[0], competitors: records.slice(1) },
    products: entries.map((entry) => ({ ...entry, image: '', imported: undefined })),
    items: entries.map((product, index) => {
      const record = records[index]
      return {
        id: product.id, name: record.name, brand: product.brand.trim(), notes: product.notes.trim(),
        quote: record.quote ? formatPrice(record.quote.amount_minor, record.quote.currency) : '',
        specs: record.specs ?? '', sellingPoints: record.selling_points ?? '',
        sourceUrl: record.source_url ?? '', gap: gapFor(own, product, index === 0),
      }
    }),
  }
  await nextTick()
  if (result.value?.id !== id) return
  goToStep(2)
  if (!initial) void analysisPanel.value?.analyze()
}

function compareProducts(): void {
  if (importing.value || analysisPending.value) return
  submitted.value = true
  if (!ready.value) {
    const invalid = eligibleProducts.value.find((product) => errors.value[product.id])
    if (invalid) focusProduct(invalid.id, true)
    else if (products.value.length > 1) focusProduct(products.value[1].id)
    else addProduct()
    return
  }
  void showResult('manual', eligibleProducts.value)
}

function showExample(): void {
  const examples = [
    { name: '轻旅通勤保温杯', price: '24.90', specs: '500 mL，316 不锈钢，280 g', sellingPoints: '可拆洗杯盖，适合通勤' },
    { name: '远行轻量保温杯', price: '29.90', specs: '480 mL，304 不锈钢，240 g', sellingPoints: '轻量杯身，单手开盖' },
    { name: '森屿户外保温杯', price: '23.50', specs: '600 mL，304 不锈钢，330 g', sellingPoints: '大容量，挂扣提手' },
  ]
  void showResult('example', examples.map((product) => ({ ...blankProduct(), ...product })))
}

function loadWorkspace(): void {
  try {
    savedWorkspace.value = scope.value ? readComparisonWorkspace(scope.value) : { history: [] }
  } catch {
    savedWorkspace.value = { history: [] }
    saveError.value = '暂时无法读取此浏览器中的竞品分析记录。'
  }
}

function persistWorkspace(workspace: ReturnType<typeof readComparisonWorkspace>, message: string): void {
  if (!scope.value) return
  try {
    writeComparisonWorkspace(scope.value, workspace)
    savedWorkspace.value = workspace
    saveError.value = ''
    saveNotice.value = message
  } catch {
    saveError.value = '无法保存到此浏览器。请检查浏览器存储空间或权限。'
  }
}

function saveDraft(): void {
  loadWorkspace()
  const draft = JSON.parse(JSON.stringify(products.value)) as CompareProduct[]
  persistWorkspace({ ...savedWorkspace.value, draft }, '草稿已保存，可在「历史分析」中恢复。')
}

function openHistory(): void {
  loadWorkspace()
  historyDialog.value?.showModal()
}

function restoreDraft(): void {
  const draft = savedWorkspace.value.draft
  if (!draft?.length) return
  products.value = draft.slice(0, MAX_COMPETITORS + 1).map((item) => ({ ...item, id: ++nextId }))
  expandedRivals.value.clear()
  importTarget.value = products.value[0].id
  activeMethod.value = 'manual'
  sourceReport.value = null
  importedInfo.value = null
  includeReport.value = false
  importError.value = ''
  clearResult()
  historyDialog.value?.close()
  focusProduct(products.value[0].id)
  saveNotice.value = '已恢复草稿。'
}

function rememberAnalysis(response: AnalysisResponse): void {
  if (!result.value || result.value.kind !== 'manual') return
  loadWorkspace()
  const entry = { date: Date.now(), products: result.value.products, response, hasDemoSource: result.value.hasDemoSource }
  persistWorkspace({ ...savedWorkspace.value, history: [entry, ...savedWorkspace.value.history].slice(0, 12) }, '分析已保存到历史记录。')
}

function openSavedAnalysis(entry: ComparisonHistory): void {
  historyDialog.value?.close()
  void showResult('history', entry.products, entry.response, entry.hasDemoSource)
}
</script>

<style scoped>
.compare-page {
  --compare-primary: #55a9e8;
  --compare-deep: #358fbf;
  --compare-ink: #17364a;
  --compare-border: #dceaf1;
  --compare-light: #eaf6fc;
  --compare-page: #f3f8fb;
  --compare-bottom: 12px;
  display: grid;
  gap: clamp(14px, 2vw, 24px);
  min-width: 0;
  color: var(--compare-ink);
}
.compare-heading, .heading-group, .heading-actions, .section-label, .rivals-head {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.compare-heading, .section-label, .rivals-head { justify-content: space-between; flex-wrap: wrap; }
.heading-actions { gap: 8px; flex-wrap: wrap; }
.compare-heading {
  padding: clamp(15px,1.8vw,24px); background: linear-gradient(112deg,#fff,#e9f6fd);
  border: 1px solid var(--compare-border); border-radius: var(--r-card); box-shadow: var(--glacier-panel-shadow);
}
.quote-context {
  display: flex; align-items: center; flex-wrap: wrap; gap: 15px; padding: 16px 18px; min-width: 0;
  background: linear-gradient(105deg,#f1faff,#fff); border-radius: var(--r-card); border: 1px solid var(--compare-border);
}
.quote-context > div { flex: 1 1 290px; min-width: 0; }
.quote-context :is(h3,p,dl,dd) { margin: 0; }
.quote-context p { color: var(--c-ink-2); font-size: 13px; margin-top: 4px; }
.quote-context dl { flex: 1 1 335px; display: grid; gap: 5px; grid-template-columns: repeat(3,minmax(0,1fr)); }
.quote-context dl div { padding-inline-start: 12px; border-inline-start: 1px solid #bad8e8; }
.quote-context dt { color: var(--c-ink-2); font-size: 13px; }
.quote-context dd { font-weight: 700; font-size: 20px; font-variant-numeric: tabular-nums; }
@media (max-width: 500px) {
  .heading-group { align-items: start; }
  .heading-actions { width: 100%; }
  .heading-actions .action-button { flex: 1 1 auto; padding-inline: 7px; }
  .quote-context { padding: 12px; }
  .quote-context dl div { padding-inline-start: 6px; }
  .quote-context dt { font-size: 12px; }
}
.heading-icon {
  width: 46px; height: 46px; flex: none; display: grid; place-items: center;
  background: var(--compare-light); color: #22698c; border: 1px solid var(--compare-border); border-radius: 13px;
}
.heading-icon .app-icon { width: 23px; height: 23px; }
.compare-heading h1 { margin: 0; color: var(--compare-ink); font-size: clamp(23px, 2.3vw, 30px); line-height: 1.2; }
.compare-heading p, .section-label p { margin: 5px 0 0; color: var(--c-ink-2); overflow-wrap: anywhere; }
.section-label h2 { margin: 0; font-size: clamp(16px, 1.5vw, 19px); scroll-margin-top: calc(var(--topbar-h) + 16px); }
.results .section-label h2 { scroll-margin-top: 14px; }
.workflow { padding: 7px 12px; border-radius: var(--r-card); background: #fff; border: 1px solid var(--compare-border); }
.workflow ol { display: flex; align-items: center; gap: 10px; margin: 0; padding: 0; list-style: none; }
.workflow li { display: flex; flex: 1; align-items: center; gap: 10px; min-width: 0; }
.workflow li:last-child { flex: 0 0 auto; }
.workflow li:not(:last-child)::after { content: ''; flex: 1; min-width: 4px; height: 1px; background: var(--compare-border); }
.workflow button {
  display: flex; align-items: center; gap: 8px; min-width: 0; text-align: start; min-height: 38px;
  border: 0; border-radius: 9px; padding: 4px 8px 4px 4px; background: transparent; color: var(--c-ink-2); font: inherit; cursor: pointer;
}
.workflow button[aria-current='step'], .workflow button:hover { background: var(--compare-light); color: var(--compare-ink); }
.step-number {
  display: grid; place-items: center; flex: none; width: 28px; height: 28px; border-radius: 8px;
  color: #245773; background: var(--compare-page); font-size: 11px; font-weight: 750; font-variant-numeric: tabular-nums;
}
.workflow button[aria-current='step'] .step-number { background: #155f89; color: #fff; }
.step-label { font-size: 13px; font-weight: 650; line-height: 1.3; }
#compare-form, .workspace-section { display: grid; min-width: 0; gap: 14px; }
#compare-form { gap: clamp(14px, 2vw, 24px); }
.compare-panel {
  min-width: 0; display: grid; gap: 12px; padding: clamp(12px, 1.4vw, 18px);
  border: 1px solid var(--compare-border); border-radius: var(--r-card); background: #fff;
}
.compare-intake, .product-column { scroll-margin-top: calc(var(--topbar-h) + 14px); }
.intake-methods { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px; }
.method-button {
  min-width: 0; min-height: var(--h-control); display: flex; align-items: center; gap: 8px;
  padding: 6px 11px; border: 1px solid var(--compare-border); border-radius: var(--r-control);
  color: var(--compare-ink); background: #fff; font: inherit; font-weight: 600; text-align: start; cursor: pointer;
}
.method-button .app-icon { flex: none; color: #22698c; }
.method-button span { overflow-wrap: anywhere; }
.method-button[aria-pressed='true'], .method-button:hover { border-color: #9dcee5; background: var(--compare-light); }
.intake-body, .import-context { padding-top: 10px; border-top: 1px solid var(--compare-border); min-width: 0; }
.link-intake { display: grid; grid-template-columns: minmax(128px, 175px) minmax(0, 1fr); align-items: start; gap: 12px; }
.intake-target { display: grid; gap: 4px; font-weight: 650; }
.report-intake p, .import-context p, .history-entry p { margin: 0; color: var(--c-ink-2); }
.import-context { display: grid; gap: 6px; overflow-wrap: anywhere; }
.context-top, .context-top a, .report-option { display: flex; gap: 7px; align-items: center; flex-wrap: wrap; }
.context-top > .app-icon { color: var(--c-green); }
.context-top span, .import-context summary { color: var(--c-ink-2); }
.context-top a { color: var(--c-primary); }
.import-context summary { line-height: 30px; cursor: pointer; }
.context-section { margin-inline-start: var(--sp-3); }
.context-fields dt { font-weight: 700; }
.context-fields dd { margin: 0 0 var(--sp-2); white-space: pre-wrap; }
.readiness { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin: 0; padding: 0; list-style: none; }
.readiness li { display: flex; align-items: center; gap: 7px; padding: 4px 9px; border: 1px solid var(--compare-border); border-radius: 8px; background: #fff; font-size: 12px; }
.readiness strong { color: #3180a8; white-space: nowrap; }
.readiness strong[data-complete='true'] { color: var(--c-green); }
.readiness .empty-rival { background: transparent; border-style: dashed; }
.readiness .empty-rival strong { color: var(--c-ink-2); }
.product-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; align-items: start; min-width: 0; }
.product-column { display: grid; gap: 9px; min-width: 0; }
.rivals-head { gap: 8px; }
.rivals-head h3 { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; font-size: 15px; margin: 0; }
.rivals-head h3 span { color: var(--c-ink-2); font-size: 12px; font-variant-numeric: tabular-nums; }
.empty-state { margin: 0; color: var(--c-ink-2); padding: 14px; background: var(--compare-page); border-radius: var(--r-control); }
.compare-actions {
  display: flex; align-items: center; justify-content: space-between; gap: 10px; min-width: 0;
  position: sticky; z-index: 8; bottom: var(--compare-bottom);
  padding: 9px 13px; border: 1px solid #c9e1ed; border-radius: var(--r-card); background: #fff;
  box-shadow: 0 4px 22px rgb(23 54 74 / 11%);
}
.action-status { display: flex; align-items: center; min-width: 0; gap: 10px; overflow-wrap: anywhere; }
.action-status-icon { width: 34px; height: 34px; display: grid; place-items: center; flex: none; border-radius: 9px; background: var(--compare-light); color: var(--compare-deep); }
.action-status p { font-size: 12px; margin: 1px 0 0; color: var(--c-ink-2); }
.form-error, .action-status .form-error, .report-intake .form-error { color: var(--c-red); }
.action-buttons { display: flex; gap: 8px; flex: none; }
.start-analysis { background: var(--compare-primary); border-color: var(--compare-primary); color: var(--compare-ink); font-weight: 750; }
.start-analysis:hover:not(:disabled) { background: #77beed; border-color: var(--compare-deep); color: var(--compare-ink); }
.history-dialog {
  width: min(530px, calc(100% - 24px)); max-height: 85dvh; padding: 0;
  background: #fff; color: var(--compare-ink); border: 1px solid var(--compare-border); border-radius: var(--r-card);
  box-shadow: var(--shadow-panel);
}
.history-dialog::backdrop { background: #17364a80; }
.history-body { display: grid; gap: 13px; padding: 16px; }
.history-list { list-style: none; margin: 0; padding: 0; }
.history-entry { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 9px 0; border-top: 1px solid var(--compare-border); overflow-wrap: anywhere; }
.history-entry button { flex: none; }
@media (max-width: 1023px) { .compare-page { --compare-bottom: calc(68px + env(safe-area-inset-bottom)); } }
@media (max-width: 820px) { .product-grid { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 590px) {
  .intake-methods { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .link-intake { grid-template-columns: minmax(0, 1fr); gap: 8px; }
  .compare-actions { flex-direction: column; align-items: stretch; gap: 5px; padding: 8px; }
  .action-status-icon { display: none; }
  .action-buttons { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 6px; }
  .action-buttons button { padding-inline: 7px; }
  .workflow { padding: 5px; }
  .workflow ol, .workflow li { gap: 4px; }
  .workflow button { gap: 4px; padding-inline: 3px; }
  .step-number { width: 20px; height: 23px; }
  .step-label { font-size: 12px; }
}

.result-tag {
  padding: 2px var(--sp-2);
  border-radius: 7px;
  background: var(--c-selected);
  color: var(--c-primary);
  font-weight: 700;
  white-space: nowrap;
}

.result-tag--example {
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
}

.table-scroll {
  overflow-x: auto;
}

.comparison-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
}

.comparison-table th,
.comparison-table td {
  min-width: 112px;
  padding: var(--sp-3);
  overflow-wrap: anywhere;
  vertical-align: top;
}

.comparison-table thead {
  background: var(--c-selected);
}

.comparison-table thead span,
.result-card header > span {
  display: block;
  color: var(--c-primary);
  font-weight: 650;
}

.comparison-table thead strong {
  display: block;
  margin-top: var(--sp-1);
}

.comparison-table tbody th,
.comparison-table tbody td {
  border-top: 1px solid var(--c-line);
  white-space: pre-wrap;
}

.difference {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 6px;
  background: var(--c-bg);
  color: var(--c-ink-2);
  font-weight: 600;
}

.difference[data-tone='lower'] {
  background: var(--c-green-bg);
  color: var(--c-green);
}

.difference[data-tone='higher'] {
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
}

.results a {
  color: var(--c-primary);
  overflow-wrap: anywhere;
}

.result-cards {
  display: none;
}

.compare-page :is(button, input, select, textarea, a, h2):focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

@media (max-width: 767px) {
  .table-scroll { display: none; }


  .result-cards {
    display: grid;
    gap: var(--sp-3);
  }

  .result-card {
    overflow: hidden;
  }

  .result-card header {
    padding: var(--sp-3);
    background: var(--c-selected);
  }

  .result-card h3 {
    margin: var(--sp-1) 0 0;
    overflow-wrap: anywhere;
  }

  .result-card dl { margin: 0; padding: 0 var(--sp-3); }

  .result-card dl > div {
    display: grid;
    grid-template-columns: minmax(86px, 34%) minmax(0, 1fr);
    gap: var(--sp-2);
    padding: var(--sp-2) 0;
  }

  .result-card dl > div + div { border-top: 1px solid var(--c-line); }
  .result-card dt { font-weight: 650; }
  .result-card dd { margin: 0; overflow-wrap: anywhere; white-space: pre-wrap; }
}
</style>
