<template>
  <section class="selection-workspace">
    <header class="selection-panel selection-head detail-heading">
      <div>
        <div class="detail-kicker">选品机会 / {{ route.query.saved === '1' ? '收藏快照' : '当前观测' }}</div>
        <h1>{{ item?.product || '选品机会详情' }}</h1>
        <p v-if="item" class="muted">{{ item.market }} / {{ item.platform }} · {{ item.category || '未分类' }} · <span class="observation-date">截至 {{ item.observed_at }}</span></p>
      </div>
      <RouterLink class="action-button" :to="{ name: 'SalesForecast', query: { view: route.query.saved === '1' ? 'pool' : 'opportunities' } }">返回选品工作台</RouterLink>
    </header>
    <p v-if="loading" role="status">正在读取选品机会…</p>
    <div v-if="error" class="selection-warning" role="alert">
      <span>{{ error }}</span>
      <button v-if="!item" type="button" class="action-button" @click="reload++">重新读取</button>
    </div>
    <div v-if="item && poolError" class="selection-warning" role="alert">
      <span>{{ poolError }} 当前商品资料仍可查看。</span>
      <button type="button" class="action-button" @click="reload++">刷新收藏状态</button>
    </div>
    <p v-if="notice" class="muted" role="status">{{ notice }}</p>

    <template v-if="item">
      <section class="selection-panel" aria-labelledby="opportunity-evidence">
        <header class="selection-head">
          <h2 id="opportunity-evidence">市场与利润依据</h2>
          <span class="selection-stat">{{ seriesLabels[item.series[0].kind] }} · {{ item.series[0].source }}</span>
        </header>
        <div class="score-overview">
          <div class="score-focus">
            <span>机会评分</span>
            <strong>{{ item.score == null ? '证据不足' : item.score + ' 分' }}</strong>
            <label>指标覆盖 {{ item.coverage }}%<meter min="0" max="100" :value="item.coverage">{{ item.coverage }}%</meter></label>
          </div>
          <dl class="detail-metrics">
            <div><dt>{{ seriesLabels[item.series[0].kind] }}趋势</dt><dd>{{ trendLabels[item.trend] }}<small v-if="item.trend_change != null"> · {{ item.trend_change > 0 ? '+' : '' }}{{ item.trend_change }}%</small></dd></div>
            <div><dt>市场需求指数</dt><dd>{{ item.demand == null ? '待补充' : item.demand + ' / 100' }}</dd></div>
            <div><dt>竞争程度</dt><dd>{{ competitionLabels[item.competition] }}<small v-if="item.competitors != null"> · 样本 {{ item.competitors }} 件</small></dd></div>
            <div><dt>同来源报价</dt><dd>{{ priceLabel(item.price) }}</dd></div>
            <div><dt>毛利率</dt><dd>{{ item.margin == null ? '待补充' : item.margin + '%' }}</dd></div>
            <div><dt>评分来源观测期</dt><dd>{{ item.series[0].from }}<small> 至 {{ item.series[0].to }}</small></dd></div>
          </dl>
        </div>
        <p class="muted">{{ evidenceNote }} 机会评分只用于初筛，不代表预计销量或营收。</p>
        <p v-if="item.price" class="muted">报价观测日期 {{ item.price.day }}。</p>
        <p v-if="item.economics" class="muted">按数据集中 {{ item.economics.currency }} {{ item.economics.sale_price }} 的计划售价、{{ item.economics.unit_cost }} 的单件成本计算。</p>
        <details class="weights">
          <summary>查看评分计算依据</summary>
          <ul class="score-list">
            <li v-for="(label, key) in metricLabels" :key="key">
              <strong>{{ label }} · 权重 {{ query.weights[key] }}%</strong>
              <span>{{ item.scores[key] == null ? '缺少数据' : item.scores[key] + ' 分' }}</span>
              <small>{{ metricMethods[key] }}</small>
            </li>
          </ul>
          <p class="muted">得分按原权重相加，缺项无贡献，权重不重分配。至少两项有数据且权重覆盖达到 50% 才显示综合分。</p>
        </details>
      </section>

      <section class="selection-panel" aria-labelledby="opportunity-trend">
        <header class="selection-head">
          <h2 id="opportunity-trend">需求与成交趋势</h2>
          <FieldSelect v-model="seriesIndex" :options="seriesOptions" label="选择观测序列" />
        </header>
        <template v-if="selectedSeries">
          <p class="muted">{{ selectedSeries.source }} · {{ selectedSeries.from }} 至 {{ selectedSeries.to }} · {{ selectedSeries.points.length }} 条{{ selectedSeries.kind === 'observed_sales' ? '日销量记录' : '指数观测' }}</p>
          <p v-if="seriesIndex" class="muted">已切换图表来源。上方评分仍以「{{ item.series[0].source }}」为准。</p>
          <SalesHistoryChart v-if="selectedSeries.points.length" :sales="chartSales" :indexed="selectedSeries.kind !== 'observed_sales'"
            :title="seriesLabels[selectedSeries.kind]" :unit="selectedSeries.kind === 'observed_sales' ? '件 / 日' : '指数 · 0–100'" />
          <p v-else class="muted">此来源提供了报价或竞品等观测。暂无可绘制的时间序列。</p>
          <p class="muted">{{ selectedSeries.method }}<span v-if="selectedSeries.kind !== 'observed_sales'"> · 资料由当前账号导入，请按所列口径核验。</span>
            <a v-if="selectedSeries.source_url" :href="selectedSeries.source_url" target="_blank" rel="noopener noreferrer">查看来源</a></p>
        </template>
      </section>

      <SelectionMarketCompare :key="item.id" :item="item" :query="query" />
      <section class="selection-panel" aria-labelledby="opportunity-advice">
        <h2 id="opportunity-advice">风险与下一步</h2>
        <ul class="risk-list">
          <li v-if="item.demand === null">市场需求缺少可比的量化指数，可补充同站点、同口径的观测。</li>
          <li v-if="item.competitors === null">尚未掌握可比竞品覆盖。可进入竞品分析，填写已核实的报价、规格及卖点。</li>
          <li v-if="item.margin === null">利润空间待测算，先核对单位成本及计划售价。</li>
          <li v-if="item.trend === 'down'">当前观测序列回落，选品前建议复核样本和季节性影响。</li>
          <li>核对来源日期、平台及价格口径后，再用实际订单或小批试卖验证。</li>
        </ul>
        <div class="actions">
          <button class="action-button" type="button" :disabled="adviceBusy" @click="generateAdvice">{{ adviceBusy ? '正在生成 AI 选品建议…' : '生成 AI 选品建议' }}</button>
        </div>
        <p v-if="adviceError" class="selection-error" role="alert">{{ adviceError }}</p>
        <div v-if="advice" class="advice-result"><strong>AI 建议 · 用于辅助决策</strong><p>{{ advice.text }}</p></div>
        <div class="actions">
          <button class="action-button action-button--primary" type="button" :disabled="saved || pending || poolLoading || !!poolError" @click="favorite">{{ saved ? '已加入我的选品库' : '加入我的选品库' }}</button>
          <button class="action-button" type="button" @click="compare">开始竞品分析</button>
          <button class="action-button" type="button" @click="openReport">带入产品分析报告</button>
          <RouterLink class="action-button" :to="selectionProfit(item)">测算商品利润</RouterLink>
          <RouterLink v-if="item.warehouse_id" class="action-button" :to="{ name: 'WarehouseRisk', query: { item: item.warehouse_id } }">查看库存与补货</RouterLink>
        </div>
        <div class="actions" aria-label="生成选品报告">
          <strong>生成选品报告</strong>
          <button v-for="entry in reportFormats" :key="entry.value" class="action-button" type="button" :disabled="!!exporting"
            @click="downloadReport(entry.value)">{{ exporting === entry.value ? '正在生成…' : entry.label }}</button>
        </div>
      </section>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { exportSelection, getSelectionAdvice, getSelectionPool, queryOpportunities, saveSelection, type Opportunity, type SelectionAdvice, type SelectionExportFormat, type SelectionQuery } from '@/api/endpoints/selection'
import FieldSelect from '@/components/common/FieldSelect.vue'
import SalesHistoryChart from '@/components/dashboard/SalesHistoryChart.vue'
import SelectionMarketCompare from '@/components/dashboard/SelectionMarketCompare.vue'
import { competitionLabels, metricLabels, parseSelectionDays, parseWeights, priceLabel, researchProduct, selectionProfit, seriesLabels, trendLabels } from '@/data/productSelection'
import { usePrefillStore } from '@/stores/prefill'
import { useSessionStore } from '@/stores/session'
import { selectionMessage } from '@/components/dashboard/selectionFeedback'
import { downloadBlob } from '@/utils/downloadBlob'

const route = useRoute()
const router = useRouter()
const prefill = usePrefillStore()
const item = shallowRef<Opportunity>()
const session = useSessionStore()
const reload = ref(0)
const poolError = ref('')
const poolLoading = ref(false)
const saved = ref(false)
const snapshot = shallowRef<SelectionQuery & { id: string }>()
const evidenceNote = computed(() => {
  const kind = item.value?.series[0].kind
  if (kind === 'observed_sales') return '自有成交只反映当前账号的单个 SKU。'
  if (kind === 'search_interest') return '搜索热度是相对指数，不能换算为成交件数。'
  return '市场需求指数按所选来源的观测口径计算。'
})
const pending = ref(false)
const loading = ref(false)
const error = ref('')
const notice = ref('')
const seriesIndex = ref(0)
const exporting = ref<SelectionExportFormat>()
const advice = shallowRef<SelectionAdvice>()
const adviceError = ref('')
const adviceBusy = ref(false)
let adviceRequest: AbortController | undefined
onBeforeUnmount(() => adviceRequest?.abort())
const reportFormats = [{ value: 'pdf', label: 'PDF' }, { value: 'docx', label: 'Word' }, { value: 'xlsx', label: 'Excel' }] as const
const query = computed<SelectionQuery & { id: string }>(() => snapshot.value ?? ({
  id: String(route.params.opportunityId ?? ''),
  market: typeof route.query.market === 'string' ? route.query.market : '',
  platform: typeof route.query.platform === 'string' ? route.query.platform : '',
  days: parseSelectionDays(route.query.days), weights: parseWeights(route.query.weights),
}))
const seriesOptions = computed(() => item.value?.series.map((series, value) => ({
  value, label: seriesLabels[series.kind] + ' · ' + series.source,
})) ?? [])
const selectedSeries = computed(() => item.value?.series[seriesIndex.value])
const chartSales = computed(() => selectedSeries.value?.points.map(({ day, value }) => ({ day, units: value })) ?? [])
const metricMethods = {
  demand: '市场需求观测指数的时间均值。',
  competition: '100 减去可比商品数的两倍，最低 0 分。样本内 0–10 件为低、11–50 件为中。',
  profit: '（计划售价－单位总成本）÷ 计划售价。评分限定在 0–100 分。',
  trend: '使用至少四条同口径观测的前后半段均值；变化达 ±10% 判为上升或下降。',
  coverage: '已有数值的指标权重占可测指标权重的比重。',
}

watch([() => route.fullPath, () => session.user?.id, reload], async (_, __, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  loading.value = true
  pending.value = false
  exporting.value = undefined
  snapshot.value = undefined
  poolError.value = ''
  poolLoading.value = true
  item.value = undefined
  error.value = ''
  notice.value = ''
  seriesIndex.value = 0
  saved.value = false
  adviceRequest?.abort()
  advice.value = undefined
  adviceBusy.value = false
  adviceError.value = ''
  const requested = query.value
  const { signal } = controller
  // 收藏故障不阻塞普通详情；打开历史快照时绝不偷偷改取今天的数据。
  const pool = getSelectionPool(signal).then(entries => {
    const entry = entries.find(({ id }) => id === requested.id)
    if (!signal.aborted) saved.value = !!entry
    return entry
  }).catch(cause => {
    if (!signal.aborted) poolError.value = selectionMessage(cause, '无法读取选品库。')
    return undefined
  }).finally(() => {
    if (!signal.aborted) poolLoading.value = false
  })
  try {
    if (route.query.saved === '1') {
      const entry = await pool
      if (signal.aborted) return
      if (!entry) {
        error.value = poolError.value || '此收藏已不可用，请返回选品库核对。'
        return
      }
      snapshot.value = { ...entry.query, id: entry.id }
      item.value = entry.opportunity
      notice.value = '正在查看收藏时的分析快照。'
      return
    }
    const response = await queryOpportunities(requested, signal)
    if (signal.aborted) return
    item.value = response.items[0]
    if (!item.value) error.value = '所选观测期内没有这件商品的记录。'
  } catch (cause) {
    if (!signal.aborted) error.value = selectionMessage(cause, '暂时无法读取机会详情。')
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}, { immediate: true })

async function favorite() {
  const current = item.value
  error.value = ''
  pending.value = true
  try {
    await saveSelection(query.value)
    if (item.value !== current) return
    saved.value = true
    notice.value = '已加入我的选品库。'
  } catch (cause) { if (item.value === current) error.value = selectionMessage(cause, '暂时无法收藏。') }
  finally { if (item.value === current) pending.value = false }
}
async function downloadReport(format: SelectionExportFormat) {
  const current = item.value
  exporting.value = format
  error.value = ''
  try {
    const { blob, filename } = await exportSelection(query.value, format, route.query.saved === '1' && saved.value)
    if (item.value !== current) return
    downloadBlob(blob, filename || `SailCompass-selection.${format}`)
  } catch (cause) { if (item.value === current) error.value = selectionMessage(cause, '报告导出失败。') }
  finally { if (item.value === current) exporting.value = undefined }
}
async function generateAdvice() {
  const request = new AbortController()
  adviceRequest = request
  adviceBusy.value = true
  adviceError.value = ''
  try {
    const result = await getSelectionAdvice(query.value, route.query.saved === '1' && saved.value, request.signal)
    if (!request.signal.aborted) advice.value = result
  } catch (cause) {
    if (!request.signal.aborted) adviceError.value = selectionMessage(cause, '生成 AI 建议失败。')
  } finally { if (!request.signal.aborted) adviceBusy.value = false }
}
function compare() {
  if (!item.value) return
  prefill.comparisonDraft = researchProduct(item.value)
  prefill.comparisonCandidates = []
  void router.push({ name: 'CompetitorCompare', query: { draft: '1' } })
}
function openReport() {
  if (!item.value) return
  prefill.set(researchProduct(item.value), false)
  void router.push({ name: 'Workbench' })
}
</script>

<style scoped>
.advice-result { background: #eef7fc; border-radius: var(--r-control); padding: 11px; }
.advice-result p { white-space: pre-wrap; margin: 4px 0 0; }
</style>

<style src="../components/dashboard/selection.css" scoped></style>
<style scoped>
h1 { font-size: clamp(22px, 2vw, 28px); }
.detail-heading { display: flex; background: linear-gradient(105deg, #fff, #ebf7fe); }
.detail-kicker { color: #246084; font-size: 13px; font-weight: 650; margin-bottom: 5px; }
.score-overview { display: grid; grid-template-columns: minmax(155px,.8fr) minmax(0,3fr); gap: 10px; }
.score-focus { display: grid; align-content: center; min-width: 0; gap: 7px; padding: 18px; border-radius: var(--r-control); color: #fff; background: linear-gradient(140deg,#174264,#17628c); }
.score-focus label { font-size: 13px; }
.score-focus strong { font-size: clamp(20px,2.4vw,30px); font-variant-numeric: tabular-nums; }
.observation-date { white-space: nowrap; }
.score-focus meter { display: block; width: 100%; margin-top: 7px; height: 6px; appearance: none; border: 0; border-radius: 6px; background: #416e89; }
.score-focus meter::-webkit-meter-bar { background: #416e89; border: 0; }
.score-focus meter::-webkit-meter-optimum-value { background: #7bdcd8; border-radius: 6px; }
.score-focus meter::-moz-meter-bar { background: #7bdcd8; border-radius: 6px; }
.selection-stat { white-space: normal; overflow-wrap: anywhere; max-width: 100%; }
.detail-metrics div { min-width: 0; }
.detail-metrics dt { font-size: 13px; }
.detail-metrics dd { font-size: 16px; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.detail-metrics dd small { font-size: 13px; font-weight: 500; }
@media (max-width: 810px) {
  .score-overview { grid-template-columns: minmax(0,1fr); }
  .score-focus { grid-template-columns: auto auto minmax(85px, 1fr); gap: 10px; align-items: center; padding: 13px; }
  .score-focus label { padding-inline-start: 6px; }
}
@media (max-width: 415px) { .score-focus { grid-template-columns: auto 1fr; } .score-focus label { grid-column: 1 / -1; padding: 0; } }
.detail-metrics, .score-list { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.detail-metrics div, .score-list li { padding: 9px; border: 1px solid #dceaf1; border-radius: var(--r-control); background: #f3f8fc; }
.detail-metrics dt { color: var(--c-ink-2); }
.detail-metrics dd { margin-top: 3px; font-weight: 700; }
.score-list { list-style: none; padding: 0; margin: 8px 0; }
.score-list li { display: grid; gap: 3px; }
.risk-list { padding-inline-start: 19px; }
.selection-workspace { --forecast-bg: #f3f8fc; --forecast-border: #dceaf1; }
@media (max-width: 625px) { .detail-metrics, .score-list { grid-template-columns: repeat(2, minmax(0,1fr)); } }
</style>
