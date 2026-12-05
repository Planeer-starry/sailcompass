<template>
  <section class="forecast">
    <header class="workspace-header">
      <div class="workspace-heading">
        <h1><AppIcon name="insight" /> 销量预测与选品</h1>
        <p>按市场和渠道筛选下一阶段值得试卖的商品，再查看销量区间、依据和风险。</p>
      </div>
      <div class="actions">
        <RouterLink class="action-button" to="/strategies"><AppIcon name="insight" /> 选品策略</RouterLink>
        <RouterLink class="action-button" to="/warehouse-risk"><AppIcon name="box" /> 按真实销量分析仓库</RouterLink>
      </div>
    </header>

    <form class="criteria panel bento-card" @submit.prevent="analyze">
      <FileDrop :accept="documentFileTypes" title="拖入选品或市场资料"
        hint="带入市场、渠道和关键词，或拖入「日期、销量」表直接预测。"
        :disabled="busy" :read="importForecastFile" />
      <ReportAutofill :available="!criteria.market.trim() || !criteria.platform.trim() || !criteria.query?.trim()"
        :disabled="busy" :apply="applyReport" />
      <div class="fields">
        <div class="forecast-field">
          <span>目标市场</span>
          <FieldSuggestions v-model="criteria.market" input-id="forecast-market" label="目标市场" :options="markets"
            placeholder="例如美国" required :maxlength="80" />
        </div>
        <div class="forecast-field">
          <span>销售渠道</span>
          <FieldSuggestions v-model="criteria.platform" input-id="forecast-platform" label="销售渠道" :options="platforms"
            placeholder="例如 Amazon" required :maxlength="80" />
        </div>
        <div class="forecast-field">
          <span>预测周期</span>
          <FieldSelect v-model="criteria.horizon_days" label="预测周期" :options="periods" />
        </div>
        <label>类目或关键词 <small>可选</small>
          <input v-model.trim="criteria.query" class="field-control" placeholder="例如宠物出行" maxlength="120" />
        </label>
      </div>
      <div class="actions">
        <button class="button primary" type="submit" :disabled="busy">联网分析</button>
        <button v-if="busy" class="button" type="button" @click="cancel">取消分析</button>
        <button v-else class="button" type="button" @click="showExample">查看示例</button>
      </div>
      <p v-if="busy" class="muted" role="status">正在查询可用数据并分析候选商品…</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </form>

    <section v-if="historyPreview" class="panel bento-card" aria-labelledby="history-forecast-title">
      <h2 id="history-forecast-title">按表格历史销量预测</h2>
      <p>未来 {{ historyPreview.horizon_days }} 天预计 {{ historyPreview.units_low }}–{{ historyPreview.units_high }} 件。</p>
      <p class="muted">样本覆盖 {{ historyPreview.observed_from }} 至 {{ historyPreview.observed_to }}。按历史 7 日均量区间推算。</p>
    </section>

    <section v-if="report" class="results" aria-labelledby="forecast-results">
      <header class="result-header">
        <h2 id="forecast-results">候选商品</h2>
        <p v-if="report.data.demo" class="sample">演示结果</p>
        <p class="scope">{{ report.data.scope.market }} · {{ report.data.scope.platform }} · {{ report.input.horizon_days }} 天<span v-if="report.input.query"> · {{ report.input.query }}</span></p>
        <p v-if="report.data.window.from && report.data.window.to" class="muted">预测区间 {{ report.data.window.from }} 至 {{ report.data.window.to }}</p>
        <p v-if="generatedAt" class="muted">生成时间 {{ generatedAt }}</p>
        <p v-if="report.data.summary">{{ report.data.summary }}</p>
      </header>

      <div v-if="report.data.candidates.length" class="candidates">
        <article v-for="candidate in report.data.candidates" :key="candidate.id" class="panel candidate bento-card">
          <header>
            <span class="decision" :class="'decision--' + candidate.decision">{{ decisionLabels[candidate.decision] }}</span>
            <h3>{{ candidate.product }}</h3>
            <p v-if="candidate.category" class="muted">{{ candidate.category }}</p>
          </header>
          <div class="estimate">
            <template v-if="candidate.estimate && estimates[candidate.id]">
              <p class="units">{{ estimates[candidate.id] }} 件</p>
              <p class="muted">单店单商品 · {{ basisLabels[candidate.estimate.basis] }} · {{ confidenceLabels[candidate.estimate.confidence] }}</p>
              <p>{{ candidate.estimate.assumptions }}</p>
            </template>
            <template v-else>
              <p class="units qualitative">暂无销量区间</p>
              <p class="muted">需要成交数据和可验证的估算依据。</p>
            </template>
          </div>
          <dl class="notes">
            <div><dt>推荐依据</dt><dd>{{ candidate.reason }}</dd></div>
            <div><dt>主要风险</dt><dd>{{ candidate.risk }}</dd></div>
            <div><dt>下一步</dt><dd>{{ candidate.next_step }}</dd></div>
          </dl>
          <p v-if="candidateSources(candidate).length" class="references">
            证据
            <button v-for="source in candidateSources(candidate)" :key="source.id" type="button"
              :aria-label="'查看来源 ' + source.title" @click="focusSource(source.index)">{{ source.index }}</button>
          </p>
          <button v-if="!report.data.demo" class="button take-action" type="button" @click="openReport(candidate)">
            带入报告工作台 <AppIcon name="arrow" />
          </button>
        </article>
      </div>
      <p v-else class="panel muted bento-card" role="status">当前条件下暂无有依据的候选商品。可放宽关键词或更换渠道后重试。</p>

      <section v-if="sources.length || report.data.limitations.length" class="panel evidence bento-card" aria-labelledby="forecast-evidence">
        <h3 id="forecast-evidence">数据来源与限制</h3>
        <ol v-if="sources.length">
          <li v-for="source in sources" :id="'forecast-source-' + source.index" :key="source.id" tabindex="-1">
            <a v-if="source.href" :href="source.href" target="_blank" rel="noopener noreferrer">{{ source.title }}</a>
            <span v-else>{{ source.title }}</span>
            <small>{{ sourceLabels[source.kind] }}<span v-if="source.through"> · 数据截至 {{ source.through }}</span></small>
          </li>
        </ol>
        <ul v-if="report.data.limitations.length"><li v-for="(item, index) in report.data.limitations" :key="index">{{ item }}</li></ul>
      </section>
    </section>
    <section v-else-if="!busy && !error" class="panel empty bento-card">
      <h2>销量预测结果</h2>
      <p>留空类目可发现候选方向。只有搜索热度或其他市场信号时，结果会提供趋势参考。</p>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, shallowRef } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ApiError } from '@/api/client'
import { runSalesForecast, type ForecastCandidate, type ForecastRequest, type ForecastResponse } from '@/api/endpoints/forecast'
import type { Task } from '@/api/endpoints/tasks'
import { previewHistoryForecast } from '@/api/endpoints/warehouse'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import { documentFileTypes, extractFile } from '@/api/endpoints/fileIntake'
import { fileRows, productFileFields } from '@/data/fileFields'
import { warehouseFile } from '@/data/warehouseFile'
import FieldSelect from '@/components/common/FieldSelect.vue'
import FieldSuggestions from '@/components/common/FieldSuggestions.vue'
import ReportAutofill from '@/components/report/ReportAutofill.vue'
import { sourceUrl } from '@/data/competitorProducts'
import { fillReportBlanks } from '@/data/reportAutofill'
import { forecastExample, forecastExampleInput } from '@/data/forecast'
import { useCatalogStore } from '@/stores/catalog'
import { usePrefillStore } from '@/stores/prefill'

const decisionLabels = { test: '优先小批试卖', watch: '继续观察', hold: '暂缓上架' }
const basisLabels = { sales_history: '基于历史成交', calibrated_comparables: '基于同类成交校准' }
const confidenceLabels = { low: '低置信', medium: '中置信', high: '高置信' }
const sourceLabels = { observed_sales: '成交记录', search_interest: '搜索热度', market_signal: '市场信号' }
const periods = ([30, 60, 90] as const).map((value) => ({ value, label: '未来 ' + value + ' 天' }))
const criteria = reactive<ForecastRequest>({ market: '', platform: '', horizon_days: 30, query: '' })
const report = shallowRef<{ input: ForecastRequest; data: ForecastResponse }>()
const historyPreview = shallowRef<Awaited<ReturnType<typeof previewHistoryForecast>>>()
const busy = ref(false)
const error = ref('')
const catalog = useCatalogStore()
const prefill = usePrefillStore()
const router = useRouter()
let request: AbortController | undefined

void catalog.load()
const markets = computed(() => [...new Set(catalog.markets.flatMap(({ items }) => items))])
const platforms = computed(() => [...new Set(catalog.platforms.flatMap(({ items }) => items))])
const sources = computed(() => (report.value?.data.sources ?? []).map((source, index) => {
  const href = sourceUrl(source.url ?? '')
  return { ...source, index: index + 1, href: href.startsWith('https:') ? href : '' }
}))
const generatedAt = computed(() => {
  const date = new Date(report.value?.data.generated_at ?? '')
  return Number.isFinite(date.getTime()) ? date.toLocaleString('zh-CN') : ''
})
const estimates = computed(() => {
  const values: Record<string, string> = Object.create(null)
  const format = new Intl.NumberFormat('zh-CN')
  for (const candidate of report.value?.data.candidates ?? []) {
    const estimate = candidate.estimate
    if (!estimate || !Object.prototype.hasOwnProperty.call(basisLabels, estimate.basis)
      || !Object.prototype.hasOwnProperty.call(confidenceLabels, estimate.confidence)
      || !estimate.assumptions?.trim() || !Number.isSafeInteger(estimate.low)
      || !Number.isSafeInteger(estimate.high) || estimate.low < 0 || estimate.high < estimate.low) continue
    if (report.value?.data.demo || candidateSources(candidate).some((source) => source.kind === 'observed_sales')) {
      values[candidate.id] = `${format.format(estimate.low)}–${format.format(estimate.high)}`
    }
  }
  return values
})

function candidateSources(candidate: ForecastCandidate) {
  return sources.value.filter((source) => candidate.source_ids.includes(source.id))
}

function focusSource(index: number): void {
  document.getElementById('forecast-source-' + index)?.focus()
}

function cancel(): void {
  request?.abort()
  request = undefined
  busy.value = false
}

function showExample(): void {
  error.value = ''
  report.value = { input: forecastExampleInput, data: forecastExample }
}

function applyReport({ info }: Task): boolean {
  const next = { market: criteria.market, platform: criteria.platform, query: criteria.query ?? '' }
  if (!fillReportBlanks(next, {
    market: info.market?.trim().slice(0, 80),
    platform: info.platform?.trim().slice(0, 80),
    query: (info.category?.trim() || info.product.trim()).slice(0, 120),
  })) return false
  Object.assign(criteria, next)
  return true
}

async function importForecastFile(file: File, signal: AbortSignal) {
  const source = await extractFile(file, signal)
  if (signal.aborted || busy.value) return
  const salesRows = fileRows(source, {
    day: ['日期', '销售日期', '成交日期', 'date'],
    units: ['销量', '销售数量', '日销量', '成交量'],
  }, (keys) => keys.includes('day') && keys.includes('units'))
  if (salesRows.length) {
    const { sales } = warehouseFile(source)
    if (new Set(sales.map(({ sku, warehouse }) => JSON.stringify([sku ?? '', warehouse ?? '']))).size > 1) {
      throw new Error('同一次预测只使用一个仓库的单个 SKU。请拆分表格，或到仓库风险按 SKU 分别导入。')
    }
    if (sales.length < 14 || sales.length > 90 || sales.length !== salesRows.length) {
      throw new Error('请填写 14 至 90 天的有效销售日期和整数销量。')
    }
    const ordered = sales.map(({ day, units }) => ({ day, units })).sort((a, b) => a.day.localeCompare(b.day))
    const result = await previewHistoryForecast(ordered, criteria.horizon_days, signal)
    if (signal.aborted) return
    historyPreview.value = result
    return '已按附件里的历史销量计算预测。'
  }
  const rows = fileRows(source, {
    market: productFileFields.market,
    platform: productFileFields.platform,
    query: [...productFileFields.category, ...productFileFields.product, '关键词', 'keyword'],
  }, (keys) => keys.length > 0)
  if (rows.length !== 1) throw new Error('请在文件中保留一组市场、渠道或关键词，或提供日期和日销量。')
  const row = rows[0]
  const next = { market: criteria.market, platform: criteria.platform, query: criteria.query ?? '' }
  if (!fillReportBlanks(next, { market: row.market?.slice(0, 80), platform: row.platform?.slice(0, 80), query: row.query?.slice(0, 120) })) {
    throw new Error('没有可填写的空白条件。')
  }
  Object.assign(criteria, next)
  return '预测条件已带入，请核对后联网分析。'
}

async function analyze(): Promise<void> {
  if (busy.value) return
  const input = { ...criteria, market: criteria.market.trim(), platform: criteria.platform.trim() }
  if (!input.market || !input.platform) {
    error.value = '请填写目标市场和销售渠道。'
    return
  }
  const current = new AbortController()
  request = current
  busy.value = true
  error.value = ''
  try {
    const data = await runSalesForecast(input, current.signal)
    if (current.signal.aborted) return
    if (typeof data?.demo !== 'boolean' || !data.scope?.market || !data.scope?.platform || !data.window || !Array.isArray(data.candidates)
      || !Array.isArray(data.sources) || !Array.isArray(data.limitations)) throw new Error('Invalid forecast')
    report.value = { input, data }
  } catch (cause) {
    if (current.signal.aborted) return
    error.value = cause instanceof ApiError && [404, 501].includes(cause.status)
      ? '联网预测服务尚未接通，可以查看演示结果。'
      : '暂时无法完成联网分析，请稍后重试。'
  } finally {
    if (request === current) {
      request = undefined
      busy.value = false
    }
  }
}

function openReport(candidate: ForecastCandidate): void {
  if (!report.value || report.value.data.demo) return
  const { market, platform } = report.value.data.scope
  prefill.set({
    product: candidate.product, category: candidate.category, market, platform, selling_points: '', params: '', languages: [],
  }, false)
  void router.push({ name: 'Workbench' })
}

onBeforeUnmount(cancel)
</script>

<style scoped>
.results { display: grid; gap: var(--workspace-section-gap); min-width: 0; }
h1, h2, h3, p, dl, dd, ul, ol { margin: 0; overflow-wrap: anywhere; }
h1 { display: flex; align-items: center; gap: var(--sp-2); font-size: var(--fs-title); line-height: var(--lh-title); }
h1 .app-icon { color: var(--c-brass); }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
h3 { font-size: 19px; }
.panel { display: grid; align-content: start; gap: var(--sp-3); min-width: 0; padding: clamp(16px, 2.4vw, 24px);  }
.fields { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--sp-3); }
.fields > * { min-width: 0; font-weight: 650; }
.forecast-field { display: grid; gap: var(--sp-1); }
label small { color: var(--c-ink-2); font-weight: 400; }
.fields > label .field-control { display: block; margin-top: var(--sp-1); }
.actions { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.button { display: inline-flex; align-items: center; justify-self: start; gap: var(--sp-2); min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); font: inherit; font-weight: 650; cursor: pointer; }
.button:hover { background: var(--c-selected); }
.button.primary { border-color: var(--c-primary); background: var(--c-primary); color: var(--c-card); }
.button.primary:hover { background: var(--c-primary-hover); }
.button:disabled { opacity: .72; cursor: default; }
.muted { color: var(--c-ink-2); }
.error { color: var(--c-red); }
.empty { justify-items: center; padding-block: clamp(36px, 7vw, 70px); text-align: center; color: var(--c-ink-2); }
.result-header, .notes { display: grid; gap: var(--sp-2); }
.scope { font-weight: 650; }
.sample, .decision { justify-self: start; display: inline-block; padding: 2px var(--sp-2); border-radius: 6px; background: var(--c-yellow-bg); color: var(--c-yellow); font-weight: 700; }
.decision { margin-bottom: var(--sp-2); }
.decision--test { background: var(--c-green-bg); color: var(--c-green); }
.decision--hold { background: var(--c-red-bg); color: var(--c-red); }
.candidates { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--sp-3); align-items: start; }
.estimate { display: grid; gap: var(--sp-1); padding: var(--sp-3); border-radius: var(--r-control); background: var(--c-selected); }
.units { color: var(--c-primary); font-size: 24px; font-weight: 750; font-variant-numeric: tabular-nums; }
.qualitative { font-size: 17px; }
.notes dt { font-weight: 700; }
.notes dd { color: var(--c-ink-2); }
.references { display: flex; flex-wrap: wrap; align-items: center; gap: var(--sp-2); }
.references button { display: grid; place-items: center; min-width: var(--h-control); min-height: var(--h-control); border: 1px solid var(--c-selected-line); border-radius: var(--r-control); color: var(--c-primary); background: var(--c-selected); cursor: pointer; }
.evidence a { color: var(--c-primary); }
.evidence ol, .evidence ul { padding-inline-start: var(--sp-6); }
.evidence ol { display: grid; gap: var(--sp-2); }
.evidence li { scroll-margin-top: var(--sp-4); }
.evidence small { display: block; color: var(--c-ink-2); }
:is(a, button, input, select, li):focus-visible, .evidence li:focus { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 900px) { .fields { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 620px) { .fields, .candidates { grid-template-columns: minmax(0, 1fr); } }
</style>
