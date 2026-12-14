<template>
  <section class="forecast">
    <header class="workspace-header page-head">
      <div class="page-title">
        <span class="page-icon"><AppIcon :name="workspaceIcons.forecast" /></span>
        <div>
          <h1>智能选品与销量预测</h1>
          <p>先用市场线索筛选商品，再用自己的成交记录估算销量与备货量。</p>
        </div>
      </div>
      <div class="actions">
        <RouterLink class="action-button" to="/strategies"><AppIcon :name="workspaceIcons.strategies" /> 选品策略</RouterLink>
        <RouterLink class="action-button" to="/warehouse-risk"><AppIcon :name="workspaceIcons.warehouse" /> 仓库补货风险</RouterLink>
      </div>
    </header>

    <nav class="selection-nav" aria-label="智能选品工作区">
      <RouterLink v-for="tab in tabs" :key="tab.view" :to="{ name: 'SalesForecast', query: tab.view ? { view: tab.view } : {} }"
        :aria-current="selectionView === tab.view ? 'page' : undefined">
        <AppIcon :name="tab.icon" /><span>{{ tab.label }}</span>
      </RouterLink>
    </nav>
    <SelectionWorkspace :key="scope ?? 'checking'" v-if="selectionView === 'pool' || selectionView === 'opportunities'" :pool-mode="selectionView === 'pool'" :market="criteria.market"
      :platform="criteria.platform" :category="category" :keyword="keywords[0] ?? keywordDraft" />
    <SelectionCalculators :key="scope ?? 'checking'" v-if="selectionView === 'sku' || selectionView === 'profit'" :profit-mode="selectionView === 'profit'"
      :market="criteria.market" :platform="criteria.platform" :markets="markets" :platforms="[...new Set([...platforms, 'Shopify', 'Etsy'])]" />

    <form v-show="!selectionView" class="panel analysis-form" novalidate @submit.prevent="analyze">
      <header class="panel-head">
        <div><h2>分析条件</h2><p>先选市场与渠道。类目或关键词可留空，查看全部示例方向。</p></div>
        <div class="actions">
          <RouterLink class="action-button research-link" :to="{ name: 'SalesForecast', query: { view: 'opportunities' } }"><AppIcon name="insight" /> 联网市场调研</RouterLink>
          <button class="action-button" type="button" @click="openHistory"><AppIcon name="calendar" /> 历史分析记录</button>
        </div>
      </header>
      <div class="analysis-body">
        <div class="conditions">
          <fieldset>
            <legend><span class="field-step">01</span> 基础分析条件</legend>
            <div class="basic-fields">
              <div class="field">
                <label for="forecast-market">目标市场 <small class="required">*</small></label>
                <FieldSuggestions v-model="criteria.market" input-id="forecast-market" label="目标市场" :options="markets"
                  placeholder="例如 美国" required :maxlength="80" />
              </div>
              <div class="field">
                <label for="forecast-platform">销售渠道 <small class="required">*</small></label>
                <FieldSuggestions v-model="criteria.platform" input-id="forecast-platform" label="销售渠道" :options="platforms"
                  placeholder="如 Amazon" required :maxlength="80" />
              </div>
              <div class="field">
                <label for="forecast-period">预测周期</label>
                <FieldSelect v-model="criteria.horizon_days" input-id="forecast-period" label="预测周期" :options="periods" />
              </div>
            </div>
            <p v-if="catalog.error" class="muted">目录暂未载入，可先使用常用市场和渠道。<button type="button" class="text-action" @click="catalog.load(true)">重试</button></p>
          </fieldset>
          <fieldset>
            <legend><span class="field-step">02</span> 商品研究条件 <small>选填</small></legend>
            <div class="research-fields">
              <div class="field">
                <label for="forecast-category">商品类目</label>
                <FieldSuggestions v-model.trim="category" input-id="forecast-category" label="商品类目" :options="catalog.categories"
                  placeholder="例如 家居生活" :maxlength="120" />
              </div>
              <div class="field">
                <label for="forecast-keyword">研究关键词</label>
                <div class="keyword-entry">
                  <input v-model="keywordDraft" id="forecast-keyword" class="field-control" type="text" maxlength="600"
                    placeholder="输入关键词，可用逗号分隔" @keydown="onKeywordKey" />
                  <button class="action-button" type="button" :disabled="!keywordDraft.trim()" @click="commitKeywords">添加</button>
                </div>
                <ul v-if="keywords.length" class="keywords" aria-label="已添加关键词">
                  <li v-for="(keyword, index) in keywords" :key="keyword">
                    <span>{{ keyword }}</span>
                    <button type="button" :aria-label="'删除关键词 ' + keyword" @click="keywords.splice(index, 1)"><AppIcon name="close" /></button>
                  </li>
                </ul>
                <p v-if="keywordError" class="message-error" role="alert">{{ keywordError }}</p>
              </div>
            </div>
            <div class="quick-categories" role="group" aria-label="常用类目">
              <button v-for="item in quickCategories" :key="item" type="button" :aria-pressed="category === item"
                @click="category = category === item ? '' : item">{{ item }}</button>
            </div>
          </fieldset>
        </div>

        <aside :key="scope ?? 'checking'" class="import-pane" aria-labelledby="forecast-data-title">
          <h3 id="forecast-data-title"><AppIcon name="upload" /> 导入资料</h3>
          <FileDrop ref="fileDrop" :accept="documentFileTypes" title="拖入文件，或选择上传" button-label="选择文件"
            hint="Excel / CSV 等格式。条件资料需含市场、渠道或关键词；成交表需含连续日期和日销量。"
            :disabled="busy || recalculating" :read="importForecastFile" />
          <p v-if="!attachment && !uploading && !uploadFailed" class="muted">等待上传</p>
          <div v-if="attachment" class="file-record">
            <AppIcon :name="attachment.kind === 'sales' ? 'bars' : 'report'" />
            <div>
              <strong>{{ attachment.name }}</strong>
              <small>{{ attachment.count }} 条{{ attachment.kind === 'sales' ? '销量记录' : '分析条件' }} · {{ attachmentStatus }}</small>
            </div>
            <button type="button" class="action-button remove-file" aria-label="移除已上传文件" :disabled="uploading || recalculating"
              @click="removeAttachment"><AppIcon name="trash" /></button>
          </div>
          <ReportAutofill :disabled="busy || uploading" :apply="applyReport" />
          <button class="text-action" type="button" @click="focusField('forecast-market')"><AppIcon name="edit" /> 手动填写</button>
        </aside>
      </div>

      <footer class="form-foot">
        <div>
          <p v-if="formError" class="message-error" role="alert">{{ formError }}</p>
          <p v-else class="muted">类目和关键词分别查询，每次最多 {{ maxKeywords }} 个关键词。</p>
          <p id="analysis-mode" class="mode-hint">演示分析不读取实时销量。查询外部来源请用「联网市场调研」。</p>
        </div>
        <div class="actions form-actions">
          <button class="action-button" type="button" :disabled="busy" @click="showExample"><AppIcon name="book" /> 查看分析示例</button>
          <button v-if="busy" class="action-button" type="button" @click="cancel">取消分析</button>
          <button class="action-button primary" type="submit" aria-describedby="analysis-mode" :disabled="busy || uploading">
            <AppIcon name="spark" /> {{ busy ? '分析进行中…' : '开始 AI 市场分析' }}
          </button>
        </div>
      </footer>
    </form>

    <div v-show="!selectionView" ref="resultsStart" class="result-stack">
      <section v-if="busy" class="panel process" role="status" aria-live="polite">
        <span class="state-icon"><AppIcon name="spark" /></span>
        <div><h2>正在请求市场分析</h2><p>已完成 {{ progress.done }} / {{ progress.total }} 个查询，结果返回后将在这里显示。</p></div>
        <progress :max="progress.total" :value="progress.done || undefined" aria-label="已完成查询数"></progress>
      </section>

      <section v-else-if="!reports.length && !issues.length" class="panel empty-state" aria-labelledby="forecast-empty-title">
        <div class="empty-head">
          <span class="state-icon"><AppIcon name="forecast" /></span>
          <div><h2 id="forecast-empty-title">等待启动市场分析</h2>
            <p>{{ runNotice || '选择目标市场、销售渠道并补充商品研究条件，即可生成市场需求分析。' }}</p></div>
        </div>
        <ol>
          <li><AppIcon name="insight" /><span><small>01</small> 设定目标市场</span></li>
          <li><AppIcon name="box" /><span><small>02</small> 补充商品与市场数据</span></li>
          <li><AppIcon name="spark" /><span><small>03</small> 生成 AI 分析报告</span></li>
        </ol>
      </section>
      <template v-else>
        <section v-if="issues.length" class="panel issued" role="alert">
          <header class="panel-head">
            <h2>{{ reports.length ? '部分条件分析失败' : '分析失败' }}</h2>
            <button v-if="failedInput" class="action-button" type="button" :disabled="uploading" @click="retryIssues"><AppIcon name="refresh" /> 仅重试失败项（{{ issues.length }}）</button>
          </header>
          <p v-if="failedInput" class="muted">将按原条件重试：{{ failedInput.market }} / {{ failedInput.platform }} · 未来 {{ failedInput.horizon_days }} 天。</p>
          <ul><li v-for="issue in issues" :key="issue.query">{{ issue.query || '市场概览' }} · {{ issue.message }}</li></ul>
        </section>
        <div v-if="reports.length > 1" class="result-switch" role="group" aria-label="切换分析条件">
          <button v-for="(entry, index) in reports" :key="entry.input.query" type="button" class="action-button"
            :aria-pressed="activeReport === index" @click="activeReport = index">{{ entry.input.query || '市场概览' }}</button>
        </div>
        <MarketForecastResults v-if="selectedReport" :report="selectedReport" :example="example" @take="openReport" />
      </template>

      <section class="panel sales-panel" aria-labelledby="sales-history-title">
        <header class="panel-head">
          <div><h2 id="sales-history-title"><AppIcon name="forecast" /> 商品销量预测</h2>
            <p>使用已上传的单 SKU 历史成交记录，按 7 日滚动均量区间推算。</p></div>
          <button v-if="attachment?.sales && historyPreview?.horizon_days !== criteria.horizon_days" type="button"
            class="action-button" :disabled="recalculating" @click="refreshHistoryForecast">{{ recalculating ? '正在计算…' : '按当前周期计算' }}</button>
          <button v-else-if="!attachment?.sales" type="button" class="action-button" :disabled="uploading || busy" @click="fileDrop?.focus()">上传历史销量</button>
        </header>
        <p v-if="salesError" class="message-error" role="alert">{{ salesError }}</p>
        <p v-if="historyPreview && historyPreview.horizon_days !== criteria.horizon_days" class="mode-hint" role="status">预测周期已调整。下方仍是 {{ historyPreview.horizon_days }} 天的结果，请按当前周期重新计算。</p>
        <template v-if="historyPreview">
          <div class="sales-scope">
            <div><span>未来 {{ historyPreview.horizon_days }} 天参考区间</span><strong>{{ number.format(historyPreview.units_low) }}–{{ number.format(historyPreview.units_high) }} 件</strong></div>
            <p>来源：{{ attachment?.name }}<br />样本覆盖 {{ historyPreview.observed_from }} 至 {{ historyPreview.observed_to }}。按历史均量外推，季节性与促销变化需另行评估。</p>
          </div>
          <SalesHistoryChart :sales="historyPreview.sales" />
        </template>
        <p v-else-if="!salesError" class="muted">{{ attachment?.kind === 'sales' ? '等待有效销量样本，请核对文件解析提示。' : '暂无销量预测。请上传 14–90 天已结束的连续日销量，含零销量日，最近一天距今不超过 7 天。' }}</p>
      </section>
    </div>

    <dialog ref="historyDialog" class="history-dialog" aria-labelledby="forecast-history-title" @click.self="historyDialog?.close()">
      <div class="history-content">
        <header class="panel-head">
          <div><h2 id="forecast-history-title">历史分析记录</h2><p>当前浏览器为本账号保存的市场分析。</p></div>
          <button class="action-button" type="button" aria-label="关闭历史分析" @click="historyDialog?.close()"><AppIcon name="close" /></button>
        </header>
        <p v-if="historyError" class="message-error" role="alert">{{ historyError }}</p>
        <p v-if="!history.length && !historyError" class="muted">暂无分析记录，完成一次市场分析后即可查看。</p>
        <ol v-else>
          <li v-for="item in history" :key="item.id">
            <div>
              <strong>{{ item.label }}</strong>
              <p>{{ item.input.market }} · {{ item.input.platform }} · {{ dateFormat.format(item.date) }}</p>
              <span class="history-status" :data-status="item.status">{{ statusLabels[item.status] }}{{ item.reports.some(({ data }) => data.demo) ? ' · 含演示结果' : '' }}</span>
            </div>
            <button class="action-button" type="button" :disabled="busy || item.status === 'cancelled'" @click="openRun(item)">
              {{ item.reports.length ? '查看报告' : '查看详情' }}
            </button>
          </li>
        </ol>
      </div>
    </dialog>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { ApiError } from '@/api/client'
import { runSalesForecast, type ForecastCandidate, type ForecastRequest } from '@/api/endpoints/forecast'
import type { Task } from '@/api/endpoints/tasks'
import { previewHistoryForecast, type DailySale } from '@/api/endpoints/warehouse'
import { documentFileTypes, extractFile } from '@/api/endpoints/fileIntake'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import FieldSuggestions from '@/components/common/FieldSuggestions.vue'
import ReportAutofill from '@/components/report/ReportAutofill.vue'
import MarketForecastResults from '@/components/dashboard/MarketForecastResults.vue'
import SalesHistoryChart from '@/components/dashboard/SalesHistoryChart.vue'
import SelectionWorkspace from '@/components/dashboard/SelectionWorkspace.vue'
import SelectionCalculators from '@/components/dashboard/SelectionCalculators.vue'
import { useReportDraftScope } from '@/composables/useReportDraftScope'
import { fileRows, productFileFields } from '@/data/fileFields'
import { selectionMessage } from '@/components/dashboard/selectionFeedback'
import { readSelectionSales, selectionSalesRows } from '@/components/dashboard/selectionSales'
import { fillReportBlanks } from '@/data/reportAutofill'
import { forecastExample, forecastExampleInput, forecastHistoryKey, type ForecastIssue, type ForecastRun, type MarketForecast } from '@/data/forecast'
import { workspaceIcons } from '@/data/workspaceIcons'
import { useCatalogStore } from '@/stores/catalog'
import { usePrefillStore } from '@/stores/prefill'

interface Attachment {
  name: string
  count: number
  kind: 'sales' | 'conditions'
  status: string
  sales?: DailySale[]
}

const periods = ([30, 60, 90] as const).map((value) => ({ value, label: '未来 ' + value + ' 天' }))
const preferredMarkets = ['美国', '英国', '德国', '日本', '加拿大', '澳大利亚']
const preferredPlatforms = ['Amazon', 'TikTok Shop', 'eBay', 'Walmart', '独立站']
const maxKeywords = 5
const criteria = reactive<Omit<ForecastRequest, 'query'>>({ market: '', platform: '', horizon_days: 30 })
const category = ref('')
const keywords = ref<string[]>([])
const keywordDraft = ref('')
const keywordError = ref('')
const formError = ref('')
const runNotice = ref('')
const example = ref(false)
const reports = shallowRef<MarketForecast[]>([])
const issues = shallowRef<ForecastIssue[]>([])
const failedInput = shallowRef<ForecastRequest>()
const activeReport = ref(0)
const selectedReport = computed(() => reports.value[activeReport.value])
const attachment = shallowRef<Attachment>()
const attachmentStatus = computed(() => attachment.value?.kind === 'conditions'
  && (!criteria.market.trim() || !criteria.platform.trim() || keywordError.value)
  ? '等待补充数据' : attachment.value?.status)
const historyPreview = shallowRef<Awaited<ReturnType<typeof previewHistoryForecast>>>()
const uploading = ref(false)
const uploadFailed = ref(false)
const recalculating = ref(false)
const salesError = ref('')
const busy = ref(false)
const progress = reactive({ done: 0, total: 1 })
const history = shallowRef<ForecastRun[]>([])
const historyError = ref('')
const historyDialog = ref<HTMLDialogElement>()
const resultsStart = ref<HTMLElement>()
const fileDrop = ref<InstanceType<typeof FileDrop>>()
const number = new Intl.NumberFormat('zh-CN')
const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'short', timeStyle: 'short' })
const statusLabels = { complete: '已完成', partial: '部分完成', failed: '失败', cancelled: '已取消' }
const catalog = useCatalogStore()
const prefill = usePrefillStore()
const router = useRouter()
const route = useRoute()
const tabs = [
  { view: '', label: '分析工作台', icon: 'tools' },
  { view: 'opportunities', label: 'AI 选品机会', icon: 'bars' },
  { view: 'sku', label: '单品销量预测', icon: 'forecast' },
  { view: 'profit', label: '商品利润分析', icon: 'cost' },
  { view: 'pool', label: '我的选品库', icon: 'draft' },
] as const
const selectionView = computed(() => {
  const view = route.query.view
  return tabs.find(tab => tab.view === view)?.view ?? ''
})
const { scope } = useReportDraftScope()
let request: AbortController | undefined
let historyRequest: AbortController | undefined
let attempt: Pick<ForecastRun, 'id' | 'date' | 'input' | 'label'> | undefined

void catalog.load()
const markets = computed(() => orderedOptions(preferredMarkets, catalog.markets.flatMap(({ items }) => items)))
const platforms = computed(() => orderedOptions(preferredPlatforms, catalog.platforms.flatMap(({ items }) => items)))
const quickCategories = computed(() => ['家居生活', '宠物用品', '户外用品', '美妆个护', '3C电子']
  .filter((item) => catalog.categories.includes(item)))

function orderedOptions(preferred: string[], available: string[]): string[] {
  return available.length ? [...new Set([...preferred.filter((item) => available.includes(item)), ...available])] : preferred
}

function terms(value: string): string[] {
  return value.split(/[,，、;；\n]+/).map((part) => part.trim()).filter(Boolean)
}
function commitKeywords(): boolean {
  const next = [...new Set([...keywords.value, ...terms(keywordDraft.value)])]
  keywordError.value = next.some((item) => item.length > 120) ? '每个关键词最多 120 个字符。'
    : next.length > maxKeywords ? `最多添加 ${maxKeywords} 个关键词，请移除后再添加。` : ''
  if (keywordError.value) return false
  keywords.value = next
  keywordDraft.value = ''
  return true
}
function onKeywordKey(event: KeyboardEvent): void {
  if (event.isComposing) return
  if (event.key === 'Backspace' && !keywordDraft.value) keywords.value.pop()
  if (['Enter', ',', '，'].includes(event.key)) {
    event.preventDefault()
    commitKeywords()
  }
}
watch([keywordDraft, keywords], () => { keywordError.value = '' }, { deep: true })
watch([() => criteria.market, () => criteria.platform, category], () => { formError.value = '' })

function focusField(id: string): void { document.getElementById(id)?.focus() }
function jumpToResults(): void { void nextTick(() => resultsStart.value?.scrollIntoView({ block: 'start' })) }

function errorMessage(cause: unknown, fallback: string): string {
  if (!(cause instanceof ApiError)) return selectionMessage(cause, fallback)
  if (cause.details && typeof cause.details === 'object') {
    const detail = Object.values(cause.details).filter((item): item is string => typeof item === 'string').join('；')
    if (detail) return detail
  }
  if (cause.status === 0) return '网络连接失败，请检查连接后重试。'
  return selectionMessage(cause, fallback)
}

function applyReport({ info }: Task): boolean {
  const changed = fillReportBlanks(criteria, { market: info.market?.slice(0, 80), platform: info.platform?.slice(0, 80) })
  if (category.value || keywords.value.length || keywordDraft.value.trim()) return changed
  if (info.category?.trim()) { category.value = info.category.trim().slice(0, 120); return true }
  if (info.product?.trim()) { keywords.value = [info.product.trim().slice(0, 120)]; return true }
  return changed
}

async function importForecastFile(file: File, signal: AbortSignal): Promise<string | void> {
  uploading.value = true
  uploadFailed.value = false
  attachment.value = undefined
  historyPreview.value = undefined
  salesError.value = ''
  try {
    const source = await extractFile(file, signal)
    if (signal.aborted) return
    const salesRows = selectionSalesRows(source)
    if (salesRows.length) {
      attachment.value = { name: file.name, count: salesRows.length, kind: 'sales', status: '等待补充数据' }
      const ordered = readSelectionSales(source, salesRows)
      attachment.value = { ...attachment.value, sales: ordered }
      const result = await previewHistoryForecast(ordered, criteria.horizon_days, signal)
      if (signal.aborted) return
      historyPreview.value = result
      attachment.value = { ...attachment.value, status: '解析成功' }
      return '销量预测已在下方单独生成。'
    }
    if (source.truncated) throw new Error('分析条件文件未完整读取，请拆分后重新导入。')
    const rows = fileRows(source, {
      market: productFileFields.market, platform: productFileFields.platform,
      category: productFileFields.category, query: [...productFileFields.product, '关键词', 'keyword'],
    }, (keys) => keys.length > 0)
    if (rows.length !== 1) throw new Error('请提供一组市场、渠道、类目或关键词，或提供日期和日销量。')
    const row = rows[0]
    const changed = fillReportBlanks(criteria, { market: row.market?.slice(0, 80), platform: row.platform?.slice(0, 80) })
    let filled = changed
    if (!category.value.trim() && row.category) { category.value = row.category.slice(0, 120); filled = true }
    if (!keywords.value.length && !keywordDraft.value.trim() && row.query) {
      keywordDraft.value = row.query.slice(0, 600)
      filled = commitKeywords() || filled
    }
    attachment.value = { name: file.name, count: rows.length, kind: 'conditions', status: '解析成功' }
    return filled ? '已带入可填写的空白条件，请核对。' : '已读取资料，当前填写内容已保留。'
  } catch (cause) {
    if (!signal.aborted) uploadFailed.value = true
    throw new Error(errorMessage(cause, '解析失败，请核对文件后重试。'))
  } finally {
    if (!signal.aborted) uploading.value = false
  }
}

function removeAttachment(): void {
  attachment.value = undefined
  uploadFailed.value = false
  historyPreview.value = undefined
  salesError.value = ''
  fileDrop.value?.clearFeedback()
}

async function refreshHistoryForecast(): Promise<void> {
  const data = attachment.value
  if (!data?.sales || recalculating.value) return
  const current = new AbortController()
  historyRequest = current
  recalculating.value = true
  salesError.value = ''
  try {
    const result = await previewHistoryForecast(data.sales, criteria.horizon_days, current.signal)
    if (current.signal.aborted) return
    historyPreview.value = result
    attachment.value = { ...data, status: '解析成功' }
    fileDrop.value?.clearFeedback()
  } catch (cause) {
    if (!current.signal.aborted) salesError.value = errorMessage(cause, '销量计算失败，请检查样本。')
  } finally {
    if (historyRequest === current) { historyRequest = undefined; recalculating.value = false }
  }
}

function readHistory(): ForecastRun[] {
  if (!scope.value) return []
  const raw: unknown = JSON.parse(localStorage.getItem(forecastHistoryKey(scope.value)) ?? '[]')
  return Array.isArray(raw) ? raw.filter((item) => item && Array.isArray(item.reports) && Array.isArray(item.issues) && Number.isFinite(item.date)) : []
}

function saveRun(entry: ForecastRun): void {
  if (!scope.value) return
  try {
    const records = [entry, ...readHistory()].slice(0, 16)
    localStorage.setItem(forecastHistoryKey(scope.value), JSON.stringify(records))
    history.value = records
    historyError.value = ''
  } catch {
    historyError.value = '浏览器存储不可用，本次结果仍可在页面查看。'
  }
}

function openHistory(): void {
  history.value = []
  historyError.value = ''
  try { history.value = readHistory() }
  catch { historyError.value = '暂时无法读取本地分析记录。' }
  historyDialog.value?.showModal()
}

function openRun(item: ForecastRun): void {
  historyDialog.value?.close()
  reports.value = item.reports
  issues.value = item.issues
  failedInput.value = item.issues.length ? item.input : undefined
  activeReport.value = 0
  example.value = false
  jumpToResults()
}

function showExample(): void {
  failedInput.value = undefined
  reports.value = [{ input: forecastExampleInput, data: forecastExample }]
  issues.value = []
  activeReport.value = 0
  example.value = true
  jumpToResults()
}

function cancel(): void {
  if (!request) return
  request.abort()
  request = undefined
  busy.value = false
  if (attempt) saveRun({ ...attempt, reports: [], issues: [], status: 'cancelled' })
  attempt = undefined
  runNotice.value = '本次请求已取消，可以调整条件后重新开始。'
}

async function analyze(): Promise<void> {
  if (busy.value || uploading.value) return
  if (!commitKeywords()) { focusField('forecast-keyword'); return }
  const input: ForecastRequest = { ...criteria, market: criteria.market.trim(), platform: criteria.platform.trim(), query: '' }
  if (!input.market || !input.platform) {
    formError.value = '请填写目标市场和销售渠道。'
    focusField(!input.market ? 'forecast-market' : 'forecast-platform')
    return
  }
  const queries = [...new Set([category.value.trim(), ...keywords.value].filter(Boolean))]
  if (!queries.length) queries.push('')
  await runAnalysis(input, queries)
}

function retryIssues() {
  if (busy.value || uploading.value || !failedInput.value || !issues.value.length) return
  void runAnalysis(failedInput.value, issues.value.map(issue => issue.query), reports.value)
}

// 重试只提交上次失败的条件；已成功的结果与原查询范围保持不变。
async function runAnalysis(input: ForecastRequest, queries: string[], completed?: MarketForecast[]) {
  const current = new AbortController()
  const started = { id: globalThis.crypto?.randomUUID?.() ?? String(Date.now()), date: Date.now(), input,
    label: [...(completed ?? []).map(entry => entry.input.query), ...queries].filter(Boolean).join('、') || '市场概览' }
  attempt = started
  request = current
  formError.value = ''
  runNotice.value = ''
  example.value = false
  if (!completed) {
    reports.value = []
    issues.value = []
    failedInput.value = undefined
    activeReport.value = 0
  }
  busy.value = true
  progress.done = 0
  progress.total = queries.length
  jumpToResults()
  const results = await Promise.all(queries.map(async (query) => {
    const conditions = { ...input, query }
    try {
      const data = await runSalesForecast(conditions, current.signal)
      if (typeof data?.demo !== 'boolean' || !data.scope?.market || !data.scope?.platform || !data.window
          || !Array.isArray(data.candidates) || !Array.isArray(data.sources) || !Array.isArray(data.limitations)
          || data.candidates.some(item => !item?.id || !item.product || !Array.isArray(item.source_ids))
          || data.sources.some(source => !source?.id || !source.title || typeof source.title !== 'string')
          || new Set(data.sources.map(source => source.id)).size !== data.sources.length) {
        throw new Error('服务返回的分析结果不完整。')
      }
      return { report: { input: conditions, data } }
    } catch (cause) {
      return { issue: { query, message: errorMessage(cause, '市场分析暂未完成，请稍后重试。') } }
    } finally {
      if (request === current) progress.done += 1
    }
  }))
  if (request !== current) return
  reports.value = [...(completed ?? []), ...results.flatMap((result) => result.report ? [result.report] : [])]
  issues.value = results.flatMap((result) => result.issue ? [result.issue] : [])
  failedInput.value = issues.value.length ? input : undefined
  saveRun({ ...started, reports: reports.value, issues: issues.value,
    status: issues.value.length ? (reports.value.length ? 'partial' : 'failed') : 'complete' })
  request = undefined
  attempt = undefined
  busy.value = false
}

function openReport(candidate: ForecastCandidate): void {
  const report = selectedReport.value
  if (!report || report.data.demo) return
  const { market, platform } = report.data.scope
  prefill.set({ product: candidate.product, category: candidate.category, market, platform, selling_points: '', params: '', languages: [] }, false)
  void router.push({ name: 'Workbench' })
}

// 会话变化后丢弃旧请求，避免把原账号的结果写到另一个账号的本地记录中。
watch(scope, (_, previous) => {
  if (!previous) return
  request?.abort()
  request = undefined
  attempt = undefined
  historyRequest?.abort()
  uploading.value = false
  busy.value = false
  criteria.market = ''
  criteria.platform = ''
  category.value = ''
  keywordDraft.value = ''
  keywords.value = []
  runNotice.value = ''
  reports.value = []
  issues.value = []
  failedInput.value = undefined
  history.value = []
  historyDialog.value?.close()
  removeAttachment()
})
onBeforeUnmount(() => { request?.abort(); request = undefined; historyRequest?.abort() })
</script>

<style scoped>
.forecast {
  --forecast-primary: #55a9e8;
  --forecast-ink: #173b55;
  --forecast-deep: #358fbf;
  --forecast-bg: #f3f8fc;
  --forecast-border: #dceaf1;
  --forecast-success: #37a987;
  --forecast-warning: #e9a94b;
  --forecast-risk: #df6464;
  display: grid;
  gap: clamp(13px, 1.8vw, 21px);
  min-width: 0;
  color: var(--forecast-ink);
}
h1, h2, h3, p, ol, ul { margin: 0; overflow-wrap: anywhere; }
h1 { font-size: clamp(23px, 2.5vw, 31px); line-height: 1.22; letter-spacing: -.02em; }
h2 { font-size: clamp(17px, 1.57vw, 20px); line-height: 1.32; }
h3 { font-size: 15px; }
p { color: var(--c-ink-2); }
.page-head, .page-title, .actions, .panel-head, .form-foot, .empty-head {
  display: flex; gap: 8px 12px; align-items: center; min-width: 0;
}
.page-head, .panel-head, .form-foot { justify-content: space-between; flex-wrap: wrap; }
.forecast .page-head { min-height: 0; padding: 0; border: 0; border-radius: 0; background: transparent; box-shadow: none; }
.page-title { flex: 1 1 420px; }
.page-title p, .panel-head p { margin-top: 4px; }
.actions { flex-wrap: wrap; gap: 7px; }
.page-icon, .state-icon {
  display: grid; place-items: center; flex: none; width: 44px; height: 44px;
  border-radius: 12px; border: 1px solid var(--forecast-border); background: #eaf6fc; color: #256f9a;
}
.page-icon .app-icon, .state-icon .app-icon { width: 22px; height: 22px; }
.panel {
  display: grid; gap: 11px; min-width: 0; padding: clamp(12px, 1.35vw, 18px);
  background: #fff; border: 1px solid var(--forecast-border); border-radius: var(--r-card);
}
.analysis-body, .result-stack, .conditions { display: grid; min-width: 0; gap: 12px; }
.analysis-body { border-block: 1px solid var(--forecast-border); padding-block: 12px; }
fieldset { margin: 0; padding: 0; border: 0; min-width: 0; }
legend { padding: 0; margin: 0 0 6px; color: var(--forecast-ink); font-weight: 700; }
legend small { margin-inline-start: 5px; color: var(--c-ink-2); font-weight: 400; }
.basic-fields, .research-fields, .keyword-entry { display: grid; min-width: 0; gap: 7px; align-items: start; }
.basic-fields { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.research-fields { grid-template-columns: minmax(0, 1fr) minmax(0, 1.55fr); }
.keyword-entry { grid-template-columns: minmax(0, 1fr) auto; }
.field { display: grid; gap: 4px; min-width: 0; color: var(--forecast-ink); font-size: 13px; font-weight: 650; }
.field-control, :deep(.field-control) { min-width: 0; }
.field-control, :deep(.select-trigger), :deep(.suggestion-field) { font-weight: 400; border-color: var(--forecast-border); background: #f9fcfe; }
:deep(.select-trigger > span) { overflow-wrap: anywhere; }
.quick-categories, .keywords { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; padding: 0; margin-top: 7px; list-style: none; }
.quick-categories button, .keywords li {
  display: inline-flex; align-items: center; gap: 5px; min-height: 28px; max-width: 100%;
  padding: 2px 8px; border: 1px solid var(--forecast-border); border-radius: 7px;
  background: var(--forecast-bg); color: var(--forecast-ink); font: inherit; font-size: 12px;
}
.quick-categories button, .keywords button { cursor: pointer; }
.quick-categories button:is(:hover, [aria-pressed='true']) { border-color: #87c1df; background: #e7f4fc; }
.keywords li { padding-inline-end: 2px; overflow-wrap: anywhere; }
.keywords button { display: grid; place-items: center; min-width: 24px; min-height: 24px; padding: 0; border: 0; border-radius: 4px; background: transparent; color: var(--forecast-ink); }
.keywords button:hover { background: #daeef8; }
.keywords button .app-icon { width: 13px; height: 13px; }
.import-pane { display: grid; gap: 7px; min-width: 0; align-content: start; padding: 10px 12px; border: 1px solid var(--forecast-border); border-radius: var(--r-control); background: var(--forecast-bg); }
.import-pane :deep(.file-intake) { border: 0; padding: 0; background: transparent; }
.import-pane :deep(.file-intake-row) { gap: 7px; grid-template-columns: minmax(0, 1fr); }
.import-pane :deep(.file-intake-row > .app-icon) { display: none; }
.import-pane :deep(.file-intake-actions) { justify-content: start; }
.import-pane :deep(.file-intake-copy) { min-width: 0; }
.import-pane :deep(.file-intake-status) { margin-top: 2px; }
.file-record { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 6px; padding-top: 6px; border-top: 1px solid var(--forecast-border); overflow-wrap: anywhere; }
.file-record > .app-icon { color: var(--forecast-deep); }
.file-record div { min-width: 0; display: grid; }
.file-record small, .muted, .form-foot p { color: var(--c-ink-2); font-size: 12px; }
.remove-file { width: 34px; min-height: 34px; padding: 0; }
.text-action { display: inline-flex; justify-self: start; align-items: center; gap: 5px; padding: 3px 0; border: 0; background: transparent; color: #22648a; cursor: pointer; font: inherit; }
.text-action:hover { text-decoration: underline; }
.form-foot p { max-width: 55ch; }
.primary { background: var(--forecast-primary); border-color: var(--forecast-primary); color: var(--forecast-ink); font-weight: 750; }
.primary:hover:not(:disabled) { background: #77bcea; color: var(--forecast-ink); border-color: var(--forecast-deep); }
.message-error, .form-foot .message-error, .required { color: #a63232; }
.result-stack { scroll-margin-top: calc(var(--topbar-h) + 12px); }
.empty-state ol { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 7px; padding: 0; list-style: none; }
.empty-state li { display: flex; align-items: center; gap: 6px; padding: 7px 9px; border: 1px solid var(--forecast-border); border-radius: 8px; font-size: 13px; }
.empty-state li .app-icon { flex: none; color: var(--forecast-deep); }
.empty-state li small { color: var(--c-ink-2); font-variant-numeric: tabular-nums; }
.empty-head p, .process p { margin-top: 3px; }
.process { grid-template-columns: auto minmax(0, 1fr); align-items: center; }
.process progress { grid-column: 2; width: 100%; height: 8px; accent-color: var(--forecast-deep); }
.issued { border-inline-start: 3px solid var(--forecast-risk); }
.issued ul { padding-inline-start: 20px; }
.result-switch { display: flex; gap: 6px; flex-wrap: wrap; min-width: 0; }
.result-switch button { overflow-wrap: anywhere; max-width: 100%; white-space: normal; text-align: start; }
.result-switch button[aria-pressed='true'] { background: #e6f4fc; border-color: #9acbe5; }
.sales-panel h2 { display: flex; gap: 6px; align-items: center; }
.sales-panel h2 .app-icon { color: var(--forecast-deep); }
.sales-scope { display: flex; align-items: center; flex-wrap: wrap; gap: 7px 20px; border-block: 1px solid var(--forecast-border); padding-block: 10px; }
.sales-scope div { display: grid; gap: 3px; flex: 1 0 auto; }
.sales-scope strong { color: var(--forecast-ink); font-size: clamp(21px, 2.6vw, 29px); font-variant-numeric: tabular-nums; }
.sales-scope p, .sales-scope span { color: var(--c-ink-2); font-size: 12px; }
.history-dialog { width: min(590px, calc(100% - 24px)); max-height: 86dvh; padding: 0; border: 1px solid var(--forecast-border); border-radius: var(--r-card); background: #fff; color: var(--forecast-ink); }
.history-dialog::backdrop { background: #173b5588; }
.history-content { display: grid; gap: 10px; padding: 15px; }
.history-content ol { list-style: none; padding: 0; }
.history-content li { display: flex; justify-content: space-between; align-items: center; border-top: 1px solid var(--forecast-border); gap: 7px; padding: 8px 0; overflow-wrap: anywhere; }
.history-content li button { flex: none; }
.history-content li p { font-size: 12px; }
.history-status { color: var(--c-ink-2); font-size: 12px; }
.history-status[data-status='complete'] { color: #186b55; }
.history-status[data-status='failed'] { color: #a63232; }
@media (min-width: 1150px) { .analysis-body { grid-template-columns: minmax(0, 2.1fr) minmax(0, 1fr); gap: 14px; } }
@media (max-width: 580px) {
  .page-title { align-items: start; }
  .basic-fields { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .research-fields { grid-template-columns: minmax(0, 1fr); }
  .form-actions { width: 100%; }
  .form-actions .primary { flex: 1 1 auto; }
  .empty-state li { align-items: start; padding-inline: 6px; }
  .empty-state li small { display: block; }
}
</style>

<style scoped>
/* 用同一条分段导航串联市场发现、实销与利润；选中的标签只对应当前 query。 */
.forecast .page-head {
  padding: clamp(15px, 1.8vw, 24px); border: 1px solid var(--forecast-border);
  border-radius: var(--r-card); background: linear-gradient(112deg, #fff, #e9f6fd);
  box-shadow: var(--glacier-panel-shadow);
}
.page-head .page-icon { width: 50px; height: 50px; background: #d9f0fb; color: #155e83; border-color: #c7e5f4; }
.selection-nav {
  display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 5px; padding: 5px;
  border: 1px solid #d2e6f1; border-radius: 15px; background: #e7f3fa;
}
.selection-nav a {
  display: flex; align-items: center; justify-content: center; gap: 7px; padding: 8px 5px;
  text-decoration: none; font-weight: 650; min-width: 0; min-height: 43px; border-radius: 10px;
  color: #365f77; transition: background var(--glacier-interaction);
}
.selection-nav a:hover { background: #f7fcff; }
.selection-nav a[aria-current="page"] { background: #185e85; color: white; box-shadow: 0 2px 5px rgb(17 70 104 / 10%); }
.selection-nav a:focus-visible { box-shadow: var(--focus-ring); outline: none; }
.analysis-form { gap: 16px; box-shadow: var(--glacier-panel-shadow); }
.analysis-form .conditions { align-content: center; gap: 19px; }
.field-step { display: inline-block; color: #22688d; margin-right: 3px; font-size: 12px; font-variant-numeric: tabular-nums; }
.analysis-body { gap: 18px; padding-block: 17px; }
.analysis-form .import-pane { padding: 14px; gap: 9px; background: #f1f9fd; }
.analysis-form .import-pane h3 { display: flex; align-items: center; gap: 7px; }
.analysis-form :is(.basic-fields,.research-fields) { gap: 10px; }
.analysis-form .field-control, .analysis-form :deep(.suggestion-field), .analysis-form :deep(.select-trigger) { border-color: #bed5e3; }
.analysis-form .quick-categories button { min-height: 32px; padding-inline: 10px; border-radius: 16px; }
.analysis-form .research-link { color: #165b82; background: var(--glacier-wash); }
.analysis-form .primary:not(:disabled) { background: #155f89; color: #fff; border-color: #155f89; }
.analysis-form .primary:hover:not(:disabled) { background: #104e71; }
.form-foot p.mode-hint, .mode-hint { font-size: 13px; color: #75501c; max-width: none; }
.result-stack .issued { background: #fffafa; }
@media (max-width: 990px) {
  .selection-nav a { font-size: 13px; gap: 4px; }
  .selection-nav .app-icon { display: none; }
}
@media (max-width: 620px) {
  .selection-nav { grid-template-columns: repeat(3,minmax(0,1fr)); }
  .selection-nav a { white-space: normal; text-align: center; line-height: 1.35; font-size: 13px; padding: 6px 2px; }
  .analysis-form .conditions { gap: 15px; }
  .analysis-form .panel-head .actions, .page-head .actions { width: 100%; }
  .analysis-form .panel-head .action-button, .page-head .action-button { flex: 1 1 auto; padding-inline: 8px; }
  .page-head .page-icon { width: 38px; height: 38px; }
  .analysis-form .form-foot .action-button { padding-inline: 9px; }
}
</style>
