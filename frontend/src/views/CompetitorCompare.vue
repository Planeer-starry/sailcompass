<template>
  <div class="compare-page">
    <header class="workspace-header">
      <div class="workspace-intro">
        <span class="workspace-emblem"><AppIcon name="compare" /></span>
        <div class="workspace-heading">
          <h1>竞品对比</h1>
          <p>从商品链接导入资料或手动录入，比较报价与卖点，再用 AI 归纳差异。</p>
        </div>
      </div>
    </header>

    <div v-if="importing" class="import-context bento-card" role="status">正在读取报告资料…</div>
    <div v-else-if="importError" class="import-context bento-card" role="alert">{{ importError }}</div>
    <section v-else-if="importedInfo" class="import-context bento-card" aria-labelledby="import-context-title">
      <header>
        <AppIcon name="report" />
        <h2 id="import-context-title">已导入{{ sourceReport ? '报告' : '工作台' }}资料</h2>
        <a v-if="sourceReport" class="action-button" :href="'#/report/' + encodeURIComponent(sourceReport.id)">
          查看原报告 <AppIcon name="arrow" />
        </a>
      </header>
      <p>{{ [importedInfo.category, importedInfo.platform, importedInfo.market, ...importedInfo.languages].filter(Boolean).join(' · ') || importedInfo.product }}</p>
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

    <section class="workspace-section" aria-labelledby="compare-input-title">
      <header class="section-head bento-card">
        <div>
          <h2 id="compare-input-title">录入商品资料</h2>
          <p>最多对比 4 个竞品。只有名称必填，同币种报价才计算差价。</p>
        </div>
        <button type="button" class="action-button" @click="showExample">
          <AppIcon name="book" /> 查看示例
        </button>
      </header>

      <ReportAutofill :key="route.fullPath" :available="canFillFromReport" :disabled="importing" :apply="applyReport" />
      <form v-if="!importing" ref="form" novalidate @submit.prevent="compareProducts">
        <FileDrop :accept="documentFileTypes" title="拖入竞品表格或资料"
          hint="第一条是自家商品，后续为竞品。可含商品名称、报价、币种、规格、卖点和链接。"
          :read="importComparisonFile" />
        <div class="product-grid">
          <fieldset
            v-for="(product, index) in products"
            :key="product.id"
            class="product-card bento-card"
            :class="{ 'product-card--own': index === 0 }"
          >
            <legend class="visually-hidden">{{ index === 0 ? '自家商品' : `竞品 ${index}` }}</legend>
            <div class="product-card-head">
              <span class="product-icon"><AppIcon :name="index === 0 ? 'box' : 'compare'" /></span>
              <h3 aria-hidden="true">{{ index === 0 ? '自家商品' : `竞品 ${index}` }}</h3>
              <button v-if="index > 1" type="button" class="action-button remove-button"
                :aria-label="`移除竞品 ${index}`" @click="removeProduct(index)">
                <AppIcon name="close" />
              </button>
            </div>

            <CompetitorLinkImport
              :product="product"
              :own="index === 0"
              :source-error="fieldErrors[product.id]?.source"
              @update-source="product.source = $event"
              @apply="Object.assign(product, $event)"
            />

            <label class="field">
              <span>商品名称 <span class="required">*</span></span>
              <input
                class="field-control"
                v-model="product.name"
                type="text"
                maxlength="100"
                required
                placeholder="例如：500 mL 通勤保温杯"
                :aria-invalid="Boolean(fieldErrors[product.id]?.name)"
                :aria-describedby="fieldErrors[product.id]?.name ? `compare-name-error-${product.id}` : undefined"
              />
              <span v-if="fieldErrors[product.id]?.name" :id="`compare-name-error-${product.id}`" class="field-error">
                {{ fieldErrors[product.id]?.name }}
              </span>
            </label>

            <div class="price-fields">
              <label class="field">
                <span>报价</span>
                <input
                  class="field-control"
                  v-model="product.price"
                  type="text"
                  :inputmode="product.currency === 'JPY' ? 'numeric' : 'decimal'"
                  maxlength="14"
                  placeholder="未录入"
                  :aria-invalid="Boolean(fieldErrors[product.id]?.price)"
                  :aria-describedby="fieldErrors[product.id]?.price ? `compare-price-error-${product.id}` : undefined"
                />
              </label>
              <div class="field">
                <span>币种</span>
                <FieldSelect v-model="product.currency" class="currency-select" label="币种" :options="currencyOptions" />
              </div>
            </div>
            <p v-if="fieldErrors[product.id]?.price" :id="`compare-price-error-${product.id}`" class="field-error">
              {{ fieldErrors[product.id]?.price }}
            </p>

            <label class="field">
              <span>核心规格</span>
              <textarea v-model="product.specs" class="field-control" rows="2" maxlength="240" placeholder="例如：容量、材质、重量"></textarea>
            </label>
            <label class="field">
              <span>主要卖点</span>
              <textarea v-model="product.sellingPoints" class="field-control" rows="2" maxlength="240" placeholder="例如：防漏杯盖、双层隔热"></textarea>
            </label>
            <CompetitorBilingual :product="product" />
          </fieldset>
        </div>

        <div class="form-actions bento-card">
          <div class="add-group">
            <button
              type="button"
              class="action-button"
              :disabled="products.length >= MAX_COMPETITORS + 1"
              @click="addProduct"
            >
              <AppIcon name="plus" /> 添加竞品
            </button>
            <span>{{ products.length - 1 }} / {{ MAX_COMPETITORS }} 个</span>
          </div>
          <button type="submit" class="action-button action-button--primary">
            开始对比 <AppIcon name="arrow" />
          </button>
        </div>
      </form>
    </section>

    <section
      v-if="result"
      class="workspace-section results"
      aria-labelledby="compare-result-title"
    >
      <header class="section-head bento-card">
        <div>
          <h2 id="compare-result-title" ref="resultHeading" tabindex="-1">对比结果</h2>
          <p>{{ result.kind === 'example' ? '以下为虚构商品与报价，用于演示对比。' : '基于已核对的本次资料。请结合站点、规格和采集时间判断。' }}</p>
        </div>
        <span class="result-tag" :class="{ 'result-tag--example': result.kind === 'example' }">
          {{ result.kind === 'example' ? '示例数据' : '本次资料' }}
        </span>
      </header>

      <CompetitorAnalysis
        :comparison="result.comparison"
        :example="result.kind === 'example'"
        :source-report-id="result.kind === 'manual' ? sourceReport?.id : undefined"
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
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { COMPETITOR_CURRENCIES, type ComparisonProduct, type ComparisonRequest } from '@/api/endpoints/competitors'
import { getTask, type Task, type TaskInfo } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import { documentFileTypes, extractFile } from '@/api/endpoints/fileIntake'
import { fileRows, productFileFields } from '@/data/fileFields'
import MarkdownView from '@/components/report/MarkdownView.vue'
import ReportAutofill from '@/components/report/ReportAutofill.vue'
import CompetitorAnalysis from '@/components/workbench/CompetitorAnalysis.vue'
import CompetitorBilingual from '@/components/workbench/CompetitorBilingual.vue'
import CompetitorLinkImport from '@/components/workbench/CompetitorLinkImport.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import { formatPrice, priceInMinorUnits, sourceUrl, type ProductDraft } from '@/data/competitorProducts'
import { fillReportBlanks, reportMatchesProduct, type ReportFillResult } from '@/data/reportAutofill'
import { isSerialWorkflow, LEGACY_STAGE_LABELS, reportStages, STAGE_LABELS } from '@/data/reportWorkflow'
import { usePrefillStore } from '@/stores/prefill'
import { useTaskStore } from '@/stores/task'

const MAX_COMPETITORS = 4
const currencies = {
  USD: { symbol: '$', name: '美元' },
  EUR: { symbol: '€', name: '欧元' },
  GBP: { symbol: '£', name: '英镑' },
  JPY: { symbol: '¥', name: '日元' },
  CAD: { symbol: 'C$', name: '加元' },
  AUD: { symbol: 'A$', name: '澳元' },
  CNY: { symbol: '¥', name: '人民币' },
  HKD: { symbol: 'HK$', name: '港币' },
}
const currencyOptions = COMPETITOR_CURRENCIES.map((value) => {
  const { symbol, name } = currencies[value]
  return { value, label: `${symbol} ${value} · ${name}` }
})

interface PriceGap {
  label: string
  tone: 'lower' | 'higher' | 'neutral'
}

interface ComparisonItem {
  id: number
  name: string
  quote: string
  specs: string
  sellingPoints: string
  sourceUrl: string
  gap: PriceGap
}

type ProductErrors = Partial<Record<'name' | 'price' | 'source', string>>

const comparisonFields = [
  { key: 'quote', label: '报价' },
  { key: 'gap', label: '自家相对报价' },
  { key: 'specs', label: '核心规格' },
  { key: 'sellingPoints', label: '主要卖点' },
  { key: 'sourceUrl', label: '资料来源' },
] as const

let nextId = 0

async function importComparisonFile(file: File, signal: AbortSignal) {
  const source = await extractFile(file, signal)
  if (signal.aborted || importing.value) return
  const rows = fileRows(source, {
    name: productFileFields.product, specs: productFileFields.params, sellingPoints: productFileFields.selling_points,
    price: ['价格', '报价', '单价'], currency: ['货币', '币种'], source: ['链接', '来源链接', 'url'],
  }, (keys) => keys.includes('name'))
  if (!rows.length || rows.some((row) => !row.name)) throw new Error('请提供商品名称列，并检查每条商品记录。')
  if (rows.length > MAX_COMPETITORS + 1) throw new Error('每次最多导入自家商品和 4 个竞品。')
  const next = products.value.map((item) => ({ ...item }))
  for (const [index, row] of rows.entries()) {
    const item = next[index] ?? blankProduct()
    if (!reportMatchesProduct(item.name, row.name!)) {
      throw new Error('附件与当前商品顺序或名称不同，请核对后重新导入。')
    }
    fillReportBlanks(item, {
      name: row.name?.slice(0, 100), specs: row.specs?.slice(0, 240),
      sellingPoints: row.sellingPoints?.slice(0, 240), source: row.source?.slice(0, 2048),
    })
    const currency = COMPETITOR_CURRENCIES.find((value) => value === row.currency?.toUpperCase())
    if (!item.price && row.price) {
      if (!currency) throw new Error('包含报价的商品须填写受支持的币种，例如 USD。')
      item.currency = currency
      item.price = row.price
    }
    next[index] = item
  }
  products.value = next
  result.value = null
  submitted.value = false
  return `已带入 ${rows.length} 件商品资料，请核对后比较。`
}

function blankProduct(): ProductDraft {
  return { id: ++nextId, name: '', price: '', currency: 'USD', specs: '', sellingPoints: '', source: '' }
}

const products = ref<ProductDraft[]>([blankProduct(), blankProduct()])
const canFillFromReport = computed(() => {
  const own = products.value[0]
  return [own.name, own.specs, own.sellingPoints].some((value) => !value.trim())
})
const submitted = ref(false)
const result = ref<{ kind: 'manual' | 'example'; items: ComparisonItem[]; comparison: ComparisonRequest } | null>(null)
const form = ref<HTMLFormElement | null>(null)
const resultHeading = ref<HTMLElement | null>(null)
const route = useRoute()
const taskStore = useTaskStore()
const prefillStore = usePrefillStore()
const importedInfo = ref<TaskInfo | null>(null)
const sourceReport = ref<Task | null>(null)
const sectionLabels = computed(() => isSerialWorkflow(sourceReport.value?.workflow_version) ? STAGE_LABELS : LEGACY_STAGE_LABELS)
const importing = ref(false)
const importError = ref('')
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

function applyImport(info: TaskInfo, task: Task | null, linkSource = false): ReportFillResult {
  const own = products.value[0]
  const name = info.product.trim().slice(0, 100)
  if (!reportMatchesProduct(own.name, name)) return 'different-product'
  const filled = fillReportBlanks(own, {
    name, specs: info.params?.trim().slice(0, 240), sellingPoints: info.selling_points?.trim().slice(0, 240),
  })
  if (filled || linkSource) {
    importedInfo.value = info
    sourceReport.value = task
    result.value = null
    submitted.value = false
  }
  return filled
}

function applyReport(task: Task): ReportFillResult {
  return applyImport(task.info, task)
}

watch([() => route.query.report, () => route.query.draft], async ([reportId, draft], _, onCleanup) => {
  const request = new AbortController()
  onCleanup(() => request.abort())
  importing.value = false
  importError.value = ''
  sourceReport.value = null
  importedInfo.value = null
  result.value = null
  if (typeof reportId === 'string' && reportId) {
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
    const info = prefillStore.comparisonDraft
    if (info) {
      if (applyImport(info, null, true) === 'different-product') {
        importError.value = '工作台草稿的商品与当前自家商品不同，已保留表单资料。'
      }
    }
    else importError.value = '此页面已失去工作台草稿，可返回工作台重新导入或手动录入。'
  }
}, { immediate: true })

const fieldErrors = computed<Record<number, ProductErrors>>(() => {
  if (!submitted.value) return {}
  const errors: Record<number, ProductErrors> = {}
  for (const product of products.value) {
    const fields: ProductErrors = {}
    if (!product.name.trim()) fields.name = '请输入商品名称。'
    if (product.price.trim() && priceInMinorUnits(product.price, product.currency) === null) {
      fields.price = product.currency === 'JPY' ? '请输入非负整数。' : '请输入非负金额，最多保留两位小数。'
    }
    if (product.source.trim() && !sourceUrl(product.source)) fields.source = '请输入有效的 HTTP 或 HTTPS 链接。'
    if (Object.keys(fields).length) errors[product.id] = fields
  }
  return errors
})

watch(products, () => {
  if (result.value?.kind === 'manual') result.value = null
}, { deep: true, flush: 'sync' })

function addProduct(): void {
  if (products.value.length >= MAX_COMPETITORS + 1) return
  products.value.push(blankProduct())
  focusProductName(products.value.length - 1)
}

function removeProduct(index: number): void {
  products.value.splice(index, 1)
  focusProductName(Math.min(index, products.value.length - 1))
}

function focusProductName(index: number): void {
  void nextTick(() => {
    const fields = form.value?.querySelectorAll<HTMLInputElement>('.product-card input[required]')
    fields?.[index]?.focus()
  })
}

function gapFor(own: ProductDraft, competitor: ProductDraft, sameItem: boolean): PriceGap {
  if (sameItem) return { label: '基准商品', tone: 'neutral' }
  const ownPrice = priceInMinorUnits(own.price, own.currency)
  const rivalPrice = priceInMinorUnits(competitor.price, competitor.currency)
  if (ownPrice === null || rivalPrice === null) return { label: '报价缺失', tone: 'neutral' }
  if (own.currency !== competitor.currency) return { label: '币种不同', tone: 'neutral' }
  const delta = rivalPrice - ownPrice
  if (delta === 0) return { label: '同价', tone: 'neutral' }
  const amount = formatPrice(Math.abs(delta), own.currency)
  return delta > 0 ? { label: `自家低 ${amount}`, tone: 'lower' } : { label: `自家高 ${amount}`, tone: 'higher' }
}

function showResult(kind: 'manual' | 'example', entries: ProductDraft[]): void {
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
  result.value = {
    kind,
    comparison: { own_product: records[0], competitors: records.slice(1) },
    items: entries.map((product, index) => {
      const record = records[index]
      return {
        id: product.id,
        name: record.name,
        quote: record.quote ? formatPrice(record.quote.amount_minor, record.quote.currency) : '',
        specs: record.specs ?? '',
        sellingPoints: record.selling_points ?? '',
        sourceUrl: record.source_url ?? '',
        gap: gapFor(own, product, index === 0),
      }
    }),
  }
  void nextTick(() => {
    resultHeading.value?.focus({ preventScroll: true })
    resultHeading.value?.scrollIntoView({ block: 'start' })
  })
}

function compareProducts(): void {
  submitted.value = true
  if (Object.keys(fieldErrors.value).length) {
    void nextTick(() => form.value?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus())
    return
  }
  showResult('manual', products.value)
}

function showExample(): void {
  showResult('example', [
    { id: -1, name: '轻旅通勤保温杯', price: '24.90', currency: 'USD', specs: '500 mL，316 不锈钢，280 g', sellingPoints: '可拆洗杯盖，适合通勤', source: '' },
    { id: -2, name: '远行轻量保温杯', price: '29.90', currency: 'USD', specs: '480 mL，304 不锈钢，240 g', sellingPoints: '轻量杯身，单手开盖', source: '' },
    { id: -3, name: '森屿户外保温杯', price: '23.50', currency: 'USD', specs: '600 mL，304 不锈钢，330 g', sellingPoints: '大容量，挂扣提手', source: '' },
  ])
}
</script>

<style scoped>
.import-context {
  display: grid;
  gap: var(--sp-2);
  min-width: 0;
  padding: var(--sp-3) var(--sp-4);
  overflow-wrap: anywhere;
}

.import-context header {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--sp-2);
  color: var(--c-primary);
}

.import-context h2 { margin: 0; font-size: 16px; }
.import-context p { margin: 0; color: var(--c-ink-2); }
.import-context .action-button { margin-inline-start: auto; }
.import-context summary { line-height: var(--h-control); cursor: pointer; }
.context-section { margin-inline-start: var(--sp-3); }
.context-fields dt { font-weight: 700; }
.context-fields dd { margin: 0 0 var(--sp-2); white-space: pre-wrap; }

.workspace-section {
  display: grid;
  gap: var(--bento-gap);
  min-width: 0;
}

.section-head, .form-actions { padding: var(--sp-3) var(--bento-padding); }

.section-head,
.form-actions,
.add-group {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--sp-2) var(--sp-3);
}

.section-head h2 {
  margin: 0;
  max-width: max-content;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
  scroll-margin-top: var(--sp-4);
}

.section-head p {
  margin: 3px 0 0;
  color: var(--c-ink-2);
}

.product-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, max(22rem, calc((100% - var(--bento-gap)) / 2))), 1fr));
  gap: var(--bento-gap);
}

.product-card {
  position: relative;
  display: grid;
  align-content: start;
  gap: var(--sp-3);
  margin: 0;
  padding: var(--bento-padding);
}

.product-card--own { --bento-surface: var(--surface-day); }
.product-card-head { display: flex; align-items: center; gap: var(--sp-2); min-height: var(--h-control); }
.product-card-head h3 { flex: 1; margin: 0; font-size: var(--fs-section); }
.product-icon { display: grid; place-items: center; width: 38px; height: 38px; border-radius: var(--r-control); background: var(--c-selected); color: var(--c-primary); font-size: 17px; }

.field {
  display: grid;
  gap: var(--sp-1);
  min-width: 0;
}

.field > span:first-child {
  font-weight: 650;
}

.field > .field-control {
  scroll-margin-top: var(--sp-4);
}

.price-fields {
  display: grid;
  grid-template-columns: minmax(0, 1fr) min(52%, 148px);
  gap: var(--sp-3);
}

.price-fields :deep(.currency-select > span) {
  white-space: normal;
  overflow-wrap: anywhere;
}

.required,
.field-error {
  color: var(--c-red);
}

.field-error {
  margin: 0;
}

.field [aria-invalid='true'] {
  border-color: var(--c-red);
}

.remove-button {
  width: var(--h-control);
  padding: 0;
  color: var(--c-ink-2);
}

.form-actions {
  margin-top: var(--bento-gap);
}

.add-group > span {
  color: var(--c-ink-2);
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
  .form-actions > button[type="submit"] { width: 100%; }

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
