<template>
  <section v-if="!session.user" class="selection-panel selection-empty">
    <AppIcon name="insight" />
    <div><h2>{{ profitMode ? '商品利润分析' : '单品销量预测' }}</h2><p class="muted">登录后可使用选品测算工具。</p></div>
    <AccountDrawerTrigger class="action-button action-button--primary">登录账号</AccountDrawerTrigger>
  </section>
  <div v-else-if="!profitMode" class="selection-workspace">
    <form class="selection-panel" @submit.prevent="runForecast">
      <header class="selection-head"><div><h2>单品销量预测</h2><p class="muted">使用单 SKU 日成交估算未来销量。录入 14–90 个已结束的连续销售日，零销量填 0。</p></div>
        <button class="action-button action-button--primary" type="submit" :disabled="forecastBusy">{{ forecastBusy ? '正在计算…' : '生成销量预测' }}</button>
      </header>
      <p v-if="projectId" class="muted" role="status">
        <RouterLink :to="{ name: 'ProductProject', params: { taskId: projectId }, query: { tab: 'market' } }">返回商品项目</RouterLink>
        · {{ projectNotice }}
      </p>
      <div class="calculator-fields">
        <label>商品名称 <input v-model.trim="sku.product" class="field-control" required maxlength="120" /></label>
        <label>商品类目 <input v-model.trim="sku.category" class="field-control" maxlength="80" /></label>
        <label>目标市场 <input v-model.trim="sku.market" class="field-control" list="sku-markets" required maxlength="80" /></label>
        <label>销售平台 <input v-model.trim="sku.platform" class="field-control" list="sku-platforms" required maxlength="80" /></label>
        <label>预测周期 <select v-model.number="sku.horizon" class="field-control"><option v-for="days in periods" :key="days" :value="days">未来 {{ days }} 天</option></select></label>
        <label>商品售价 <input v-model="sku.price" class="field-control" type="number" min="0.01" step="0.01" /></label>
        <label>售价币种 <select v-model="sku.currency" class="field-control"><option value="">未填写</option><option v-for="code in currencyOptions" :key="code.value" :value="code.value">{{ code.label }}</option></select></label>
        <label>历史销量来源 <input v-model.trim="sku.source" class="field-control" required maxlength="200" placeholder="订单台账、渠道报表或文件名" /></label>
      </div>
      <datalist id="sku-markets"><option v-for="market in markets" :key="market" :value="market" /></datalist>
      <datalist id="sku-platforms"><option v-for="platform in platforms" :key="platform" :value="platform" /></datalist>
      <div v-if="stockList.length" class="stock-line">
        <label>复用仓库已保存的销量 <select v-model="warehouseId" class="field-control" @change="applyWarehouse">
          <option value="">手动录入或文件导入</option><option v-for="stock in stockList" :key="stock.id" :value="stock.id">{{ stock.stock.product }} · {{ stock.stock.warehouse }} / {{ stock.stock.sku }}</option>
        </select></label>
        <RouterLink v-if="warehouseEntry" class="action-button" :to="{ name: 'WarehouseRisk', query: { item: warehouseEntry.id } }">库存与补货 · {{ warehouseEntry.overview.available }} 件可用 / 补货周期 {{ warehouseEntry.stock.lead_days }} 天</RouterLink>
      </div>
      <RouterLink v-else class="action-button warehouse-entry" :to="{ name: 'WarehouseRisk' }">录入库存与补货周期</RouterLink>
      <div class="sales-entry">
        <FileDrop :accept="tableFileTypes" title="导入销售记录" hint="Excel / CSV，至少包含日期、日销量列。请使用单商品单渠道的数据。"
          :read="readSalesFile" :disabled="forecastBusy" />
        <label>日销量记录 <textarea v-model="saleText" class="field-control" rows="6" maxlength="10000" :readonly="!!warehouseEntry" required
          placeholder="每行填写 日期,日销量，例如 2026-12-01,0" /></label>
      </div>
      <p v-if="fileNotice" class="muted" role="status">{{ fileNotice }}</p>
      <p v-if="forecastError" class="selection-error" role="alert">{{ forecastError }}</p>
    </form>
    <section v-if="forecasts" class="selection-panel">
      <header class="selection-head"><div><h2>{{ forecasts.product }} · 未来 {{ forecasts.horizon_days }} 天估算</h2>
        <p class="muted">{{ forecasts.market }} / {{ forecasts.platform }} · {{ forecasts.start_on }} 至 {{ forecasts.end_on }} · 成交数据来源 {{ forecasts.source }}</p></div></header>
      <dl class="calculator-metrics">
        <div><dt>预计销量</dt><dd>{{ forecasts.units_estimate }} 件</dd></div>
        <div><dt>历史波动区间</dt><dd>{{ forecasts.units_low }}–{{ forecasts.units_high }} 件</dd></div>
        <div><dt>日预测平均绝对误差</dt><dd>{{ forecasts.mae_daily }} 件 / 日</dd></div>
        <div><dt>连续日样本</dt><dd>{{ forecasts.observations }} 天</dd></div>
      </dl>
      <SalesHistoryChart :sales="forecasts.sales" />
      <p class="muted">模型采用{{ forecasts.model }}。用 {{ forecasts.backtest_days }} 个历史销售日做逐日回测。波动区间按历史滚动均量上下界估算，促销、季节性和缺货需另行评估。</p>
      <p v-if="forecasts.anomalies.length" class="muted">波动异常 {{ forecasts.anomalies.length }} 天，已保留原始销量。请核对 {{ forecasts.anomalies.slice(0, 8).map(({ day }) => day).join('、') }}。</p>
    </section>
    <section v-if="forecasts?.warehouse" class="selection-panel">
      <h2>库存与补货提示</h2>
      <dl class="calculator-metrics">
        <div><dt>可售库存</dt><dd>{{ forecasts.warehouse.available }} 件</dd></div>
        <div><dt>预计库存覆盖</dt><dd>{{ forecasts.warehouse.coverage_days == null ? '待补充' : `${forecasts.warehouse.coverage_days} 天` }}</dd></div>
        <div><dt>建议补货</dt><dd>{{ forecasts.warehouse.suggested_replenishment == null ? '待补充' : `${forecasts.warehouse.suggested_replenishment} 件` }}</dd></div>
        <div v-if="forecasts.warehouse.estimated_stockout_on"><dt>预计缺货日期</dt><dd>{{ forecasts.warehouse.estimated_stockout_on }}</dd></div>
        <div v-if="forecasts.warehouse.order_by"><dt>最晚下单日</dt><dd>{{ forecasts.warehouse.order_by }}</dd></div>
      </dl>
      <p class="muted">依据当前仓库的可售库存、采购到仓周期、安全库存和需求上界计算。</p>
      <ul class="forecast-findings"><li v-for="finding in forecasts.warehouse.findings" :key="finding.code"><strong>{{ finding.title }}</strong> · {{ finding.action }}</li></ul>
    </section>
    <section v-if="warehouseEntry" class="selection-panel">
      <header class="selection-head"><div><h2>该 SKU 的历史预测准确率</h2><p class="muted">使用预测区间内后续录入的真实成交核验。日期完整后才计算误差。</p></div>
        <button type="button" class="action-button" :disabled="historyBusy" @click="refreshAccuracy">{{ historyBusy ? '正在核验…' : '刷新核验结果' }}</button></header>
      <p v-if="historyError" class="selection-error" role="alert">{{ historyError }}</p>
      <div v-if="forecastHistory.length" class="selection-table" tabindex="0" aria-label="历史预测准确率">
        <table><thead><tr><th scope="col">预测区间</th><th scope="col">原预测</th><th scope="col">实际累计</th><th scope="col">误差</th></tr></thead>
          <tbody><tr v-for="entry in forecastHistory" :key="entry.id"><th scope="row">{{ entry.start_on }} 至 {{ entry.end_on }}</th>
            <td>{{ entry.units_estimate }} 件</td><td>{{ entry.actual_units == null ? `已覆盖 ${entry.covered_days} / ${entry.horizon_days} 天` : `${entry.actual_units} 件` }}</td>
            <td>{{ entry.absolute_error == null ? '待核验' : `${entry.absolute_error} 件 · ${entry.within_range ? '在原区间内' : '超出原区间'}` }}</td></tr></tbody></table>
      </div>
      <p v-else-if="!historyBusy && !historyError" class="muted">暂无此仓库 SKU 的预测记录。</p>
    </section>
  </div>

  <div v-else class="selection-workspace">
    <form class="selection-panel" @submit.prevent="activateProfit">
      <header class="selection-head"><div><h2>商品利润分析<span v-if="product"> · {{ product }}</span></h2>
        <p class="muted">按每件变动成本、售价比例费用与一次性固定成本计算。调整售价或单量时自动更新结果。</p></div>
        <button class="action-button action-button--primary" type="submit" :disabled="profitBusy">{{ profitBusy ? '正在测算…' : '测算商品利润' }}</button>
      </header>
      <div class="calculator-fields">
        <label>销售币种 <select v-model="terms.currency" class="field-control"><option v-for="code in currencyOptions" :key="code.value" :value="code.value">{{ code.label }}</option></select></label>
        <label>成本币种 <select v-model="terms.cost_currency" class="field-control"><option v-for="code in currencyOptions" :key="code.value" :value="code.value">{{ code.label }}</option></select></label>
        <label v-if="terms.currency !== terms.cost_currency">汇率 · 1 {{ terms.cost_currency }} 兑 {{ terms.currency }}<input v-model="terms.fx" class="field-control" type="number" min="0.000001" step="0.000001" required /></label>
        <label>商品售价 <input v-model="terms.price" class="field-control" type="number" min="0.01" step="0.01" required /></label>
        <label>计划销量 <input v-model="terms.units" class="field-control" type="number" min="0" max="10000000" step="1" required /></label>
        <label v-for="cost in expenses" :key="cost.key">{{ cost.label }} <input v-model="terms[cost.key]" class="field-control" type="number" min="0" step="0.01" :required="cost.key === 'purchase'" :placeholder="cost.key === 'purchase' ? '' : '0'" /></label>
        <label>平台佣金（%） <input v-model="terms.fee" class="field-control" type="number" min="0" max="99.9999" step="0.0001" required /></label>
        <label>税率（%） <input v-model="terms.tax" class="field-control" type="number" min="0" max="99.9999" step="0.0001" required /></label>
        <label>税费、佣金及汇率依据 <input v-model.trim="terms.source" class="field-control" maxlength="200" placeholder="平台费率页、财务报价或手动输入" required /></label>
        <label>依据日期 <input v-model="terms.as_of" class="field-control" type="date" required /></label>
      </div>
      <p v-if="prefillEvidence" class="muted">已带入 {{ prefillEvidence }} 的总成本与计划售价。若能获得明细，可将总成本拆分到各费用项。</p>
      <details class="weights">
        <summary>价格和销量情景</summary>
        <div class="scenario-rows">
          <div v-for="row in scenarios" :key="row.name">
            <strong>{{ scenarioLabels[row.name] }}</strong>
            <label>售价 <input v-model="row.price" class="field-control" type="number" min="0.01" step="0.01" /></label>
            <label>销量 <input v-model="row.units" class="field-control" type="number" min="0" max="10000000" step="1" /></label>
          </div>
        </div>
      </details>
      <p v-if="profitError" class="selection-error" role="alert">{{ profitError }}</p>
    </form>
    <section v-if="profit" class="selection-panel">
      <header class="selection-head"><div><h2>利润测算结果 · {{ profit.currency }}</h2>
        <p class="muted">{{ profit.source }} · {{ profit.as_of }} · 佣金 {{ profit.fee }}% · 税率 {{ profit.tax }}% · 1 {{ profit.cost_currency }} ≈ {{ profit.fx }} {{ profit.currency }}</p></div></header>
      <dl class="calculator-metrics">
        <div><dt>单件总成本</dt><dd>{{ profit.base.unit_cost }}</dd></div>
        <div><dt>单件毛利</dt><dd>{{ profit.base.unit_margin }}</dd></div>
        <div><dt>毛利率</dt><dd>{{ profit.base.margin_rate }}%</dd></div>
        <div><dt>计划净利润</dt><dd>{{ profit.base.net_profit }}</dd></div>
        <div><dt>盈亏平衡售价</dt><dd>{{ profit.base.breakeven_price ?? '需提供计划销量' }}</dd></div>
        <div><dt>盈亏平衡销量</dt><dd>{{ profit.base.breakeven_units === null ? '当前售价无法平衡' : `${profit.base.breakeven_units} 件` }}</dd></div>
      </dl>
      <div v-if="profit.scenarios.length" class="selection-table" tabindex="0" aria-label="价格情景结果">
        <table><thead><tr><th scope="col">方案</th><th scope="col">售价</th><th scope="col">销量</th><th scope="col">毛利率</th><th scope="col">净利润</th></tr></thead>
          <tbody><tr v-for="row in profit.scenarios" :key="row.name"><th scope="row">{{ scenarioLabels[row.name] }}</th><td>{{ row.price }}</td><td>{{ row.units }}</td><td>{{ row.margin_rate }}%</td><td>{{ row.net_profit }}</td></tr></tbody></table>
      </div>
      <p class="muted">单件毛利 = 售价 − 变动成本 − 佣金和税费。净利润 = 单件毛利 × 销量 − 固定成本。盈亏平衡售价按当前计划销量分摊固定成本。</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { getTask } from '@/api/endpoints/tasks'
import { estimateProfit, forecastSku, selectionForecastHistory, type ForecastAccuracy, type ProfitEstimate, type ProfitScenario, type SkuForecast } from '@/api/endpoints/selection'
import { extractFile, tableFileTypes } from '@/api/endpoints/fileIntake'
import { listWarehouse, type WarehouseRecord } from '@/api/endpoints/warehouse'
import type { DailySale } from '@/api/endpoints/warehouse'
import FileDrop from '@/components/common/FileDrop.vue'
import AppIcon from '@/components/common/AppIcon.vue'
import AccountDrawerTrigger from '@/components/layout/AccountDrawerTrigger.vue'
import SalesHistoryChart from './SalesHistoryChart.vue'
import { currencyOptions } from '@/data/comparisonWorkspace'
import { readSelectionSales } from './selectionSales'
import { useSessionStore } from '@/stores/session'
import { selectionMessage } from './selectionFeedback'

const props = defineProps<{ profitMode: boolean; market: string; platform: string; markets: string[]; platforms: string[] }>()
const session = useSessionStore()
const route = useRoute()
const periods = [7, 30, 60, 90]
const sku = reactive({ product: '', category: '', market: props.market, platform: props.platform, source: '', price: '', currency: '', horizon: 30 })
const projectId = computed(() => !props.profitMode && typeof route.query.report === 'string' ? route.query.report : '')
const projectNotice = ref('')
watch(projectId, async (id, previous, cleanup) => {
  if (previous) {
    forecastRequest?.abort()
    forecasts.value = undefined
    warehouseId.value = saleText.value = sku.source = sku.product = sku.category = sku.price = sku.currency = ''
  }
  if (!id) return
  const controller = new AbortController()
  cleanup(() => controller.abort())
  projectNotice.value = '正在读取商品资料…'
  try {
    const { task } = await getTask(id, controller.signal)
    if (controller.signal.aborted || task.id !== id) return
    if (!sku.product && !warehouseId.value) {
      sku.product = task.info.product
      sku.category = task.info.category
      sku.market = task.info.market || props.market
      sku.platform = task.info.platform || props.platform
    }
    projectNotice.value = '预测结果将保存到「' + task.info.product + '」项目，请使用该商品的成交记录。'
  } catch { if (!controller.signal.aborted) projectNotice.value = '项目读取失败，请返回项目重试。' }
}, { immediate: true })
const stockList = shallowRef<WarehouseRecord[]>([])
const warehouseId = ref('')
const warehouseEntry = computed(() => stockList.value.find(({ id }) => id === warehouseId.value))
const saleText = ref('')
const fileNotice = ref('')
const forecasts = shallowRef<SkuForecast>()
const forecastBusy = ref(false)
const forecastError = ref('')
let forecastRequest: AbortController | undefined
const forecastHistory = shallowRef<ForecastAccuracy[]>([])
const historyError = ref('')
const historyBusy = ref(false)
let historyRequest: AbortController | undefined
const expenses = [
  { key: 'purchase', label: '商品采购成本' }, { key: 'inland', label: '国内运输 / 件' }, { key: 'international', label: '国际物流 / 件' },
  { key: 'advertising', label: '广告 / 件' }, { key: 'storage', label: '仓储 / 件' }, { key: 'other', label: '其他费用 / 件' }, { key: 'fixed', label: '一次性固定费用' },
] as const
const terms = reactive({ currency: 'USD', cost_currency: 'USD', fx: '', price: '', units: '', purchase: '', inland: '',
  international: '', advertising: '', storage: '', other: '', fixed: '', fee: '', tax: '', source: '', as_of: '' })
const scenarioLabels = { conservative: '保守方案', base: '正常方案', optimistic: '乐观方案' }
const scenarios = reactive((Object.keys(scenarioLabels) as ProfitScenario[]).map((name) => ({ name, price: '', units: '' })))
const prefillEvidence = ref('')
const product = ref('')
const profit = shallowRef<ProfitEstimate>()
const profitBusy = ref(false)
const profitError = ref('')
const autoProfit = ref(false)
let profitRequest: AbortController | undefined
let debounce: ReturnType<typeof setTimeout> | undefined

watch(() => session.user?.id, async (id, _, cleanup) => {
  const controller = new AbortController()
  cleanup(() => controller.abort())
  stockList.value = []
  warehouseId.value = ''
  forecasts.value = undefined
  forecastHistory.value = []
  forecastRequest?.abort()
  profitRequest?.abort()
  profit.value = undefined
  saleText.value = ''
  autoProfit.value = false
  if (!id) return
  try { stockList.value = (await listWarehouse(controller.signal)).filter((item) => item.forecast) }
  catch { /* The independent calculator can still accept uploaded or manual records. */ }
}, { immediate: true })

watch(() => [props.profitMode, route.query.product, route.query.evidence], () => {
  if (!props.profitMode || typeof route.query.product !== 'string') return
  product.value = route.query.product
  prefillEvidence.value = typeof route.query.evidence === 'string' ? route.query.evidence : ''
  if (!prefillEvidence.value) return
  if (currencyOptions.some(({ value }) => value === route.query.currency)) terms.currency = terms.cost_currency = String(route.query.currency)
  terms.price = typeof route.query.price === 'string' ? route.query.price : ''
  terms.purchase = '0'
  terms.other = typeof route.query.cost === 'string' ? route.query.cost : ''
}, { immediate: true })

function applyWarehouse() {
  const item = warehouseEntry.value
  forecastHistory.value = []
  historyError.value = ''
  forecasts.value = undefined
  historyRequest?.abort()
  historyBusy.value = false
  if (!item?.forecast) return
  Object.assign(sku, { product: item.stock.product, market: item.stock.market, platform: item.stock.platform, source: `${item.stock.warehouse} / ${item.stock.sku}` })
  copySales(item.forecast.sales)
  fileNotice.value = `已载入 ${item.forecast.sales.length} 条仓库历史销量。`
  void refreshAccuracy()
}

async function refreshAccuracy() {
  const id = warehouseEntry.value?.id
  if (!id) return
  historyRequest?.abort()
  const controller = new AbortController()
  historyRequest = controller
  historyError.value = ''
  historyBusy.value = true
  try {
    const rows = await selectionForecastHistory(id, controller.signal)
    if (!controller.signal.aborted) forecastHistory.value = rows
  } catch (cause) {
    if (!controller.signal.aborted) historyError.value = selectionMessage(cause, '暂时无法核验历史预测。')
  } finally { if (historyRequest === controller) historyBusy.value = false }
}

// 修改输入后，旧销量区间不能挂在新 SKU、周期或成交记录下。
watch([sku, saleText, warehouseId], () => {
  forecastRequest?.abort()
  forecastBusy.value = false
  forecasts.value = undefined
  forecastError.value = ''
}, { deep: true })

function copySales(rows: DailySale[]) { saleText.value = rows.map(({ day, units }) => `${day},${units}`).join('\n') }

async function readSalesFile(file: File, signal: AbortSignal) {
  fileNotice.value = ''
  const result = await extractFile(file, signal)
  const sales = readSelectionSales(result)
  if (signal.aborted) return
  warehouseId.value = ''
  copySales(sales)
  sku.source = file.name.slice(0, 200)
  fileNotice.value = `已导入 ${sales.length} 条历史记录。`
}

async function runForecast() {
  const controller = new AbortController()
  forecastRequest?.abort()
  forecastRequest = controller
  forecasts.value = undefined
  forecastError.value = ''
  forecastBusy.value = true
  try {
    const lines = saleText.value.trim().split(/\r?\n/)
    if (/^(日期|day|date)[,，\t]\s*(日?销量|units)$/i.test(lines[0])) lines.shift()
    const sales = lines.filter((line) => line.trim()).map((line, index) => {
      const match = /^(\d{4}-\d{2}-\d{2})\s*[,，\t]\s*(\d{1,8})$/.exec(line.trim())
      if (!match || Number(match[2]) > 10_000_000) throw new Error(`第 ${index + 1} 条记录需要有效日期和整数销量。`)
      return { day: match[1], units: Number(match[2]) }
    })
    const { price, currency, ...scope } = sku
    if (!!price !== !!currency) throw new Error('售价和币种需同时填写。')
    const result = await forecastSku({ ...scope, sale_price: price || null, currency: currency || null, sales,
      warehouse_id: warehouseEntry.value?.id ?? '' }, controller.signal, projectId.value)
    if (!controller.signal.aborted) {
      forecasts.value = result
      if (warehouseEntry.value) void refreshAccuracy()
    }
  } catch (cause) {
    if (!controller.signal.aborted) forecastError.value = selectionMessage(cause, '暂时无法预测。')
  } finally { if (forecastRequest === controller) forecastBusy.value = false }
}

function activateProfit() { autoProfit.value = true; void runProfit() }
watch([terms, scenarios], () => {
  if (!autoProfit.value) return
  clearTimeout(debounce)
  profitRequest?.abort()
  profitBusy.value = false
  profit.value = undefined
  debounce = setTimeout(() => { void runProfit() }, 330)
}, { deep: true })

async function runProfit() {
  clearTimeout(debounce)
  profitRequest?.abort()
  const controller = new AbortController()
  profitRequest = controller
  profitError.value = ''
  profit.value = undefined
  try {
    if ([terms.price, terms.purchase, terms.units, terms.fee, terms.tax, terms.source, terms.as_of].some((entry) => entry === '')) {
      throw new Error('请填写售价、成本、计划销量、税费佣金及日期来源。')
    }
    const cases = scenarios.filter(({ price, units }) => price !== '' || units !== '').map(({ name, price, units }) => {
      if (price === '' || units === '') throw new Error(`${scenarioLabels[name]}需同时填写售价和销量。`)
      return { name, price, units: Number(units) }
    })
    profitBusy.value = true
    const costs = Object.fromEntries(expenses.map(({ key }) => [key, terms[key] || 0]))
    const result = await estimateProfit({ ...terms, ...costs, units: Number(terms.units),
      fx: terms.currency === terms.cost_currency ? null : terms.fx || null, scenarios: cases }, controller.signal)
    if (!controller.signal.aborted) profit.value = result
  } catch (cause) {
    if (!controller.signal.aborted) profitError.value = selectionMessage(cause, '暂时无法测算。')
  } finally { if (profitRequest === controller) profitBusy.value = false }
}

onBeforeUnmount(() => { clearTimeout(debounce); forecastRequest?.abort(); profitRequest?.abort(); historyRequest?.abort() })
</script>

<style scoped src="./selection.css"></style>
<style scoped>
.calculator-fields, .calculator-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(155px, 100%), 1fr)); gap: 10px; }
label { display: grid; gap: 4px; min-width: 0; font-weight: 650; }
.calculator-metrics div { padding: 9px 11px; border: 1px solid #dceaf1; border-radius: var(--r-control); background: #f3f8fc; }
.calculator-metrics dt { font-size: 12px; color: var(--c-ink-2); }
.calculator-metrics dd { font-size: 18px; font-weight: 750; margin-top: 5px; }
.sales-entry, .stock-line { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); align-items: end; gap: 12px; }
.sales-entry { align-items: start; }
.scenario-rows { display: grid; gap: 6px; margin-top: 7px; }
.scenario-rows > div { display: grid; grid-template-columns: minmax(70px, .65fr) 1fr 1fr; gap: 8px; align-items: center; }
.selection-table table { min-width: 440px; }
.forecast-findings { padding-inline-start: 18px; }
.warehouse-entry { justify-self: start; }
@media (max-width: 680px) { .sales-entry, .stock-line { grid-template-columns: minmax(0, 1fr); } }
</style>
