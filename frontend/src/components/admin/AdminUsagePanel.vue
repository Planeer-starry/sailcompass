<template>
  <div class="admin-usage">
    <section class="bento-card usage-panel" aria-labelledby="admin-usage-title">
      <header class="usage-head">
        <div><h2 id="admin-usage-title">模型用量与成本</h2><p>按北京时间统计平台模型调用及已核算费用。</p></div>
        <button type="button" class="action-button" :disabled="loading" @click="load"><AppIcon name="refresh" /> 刷新统计</button>
      </header>
      <div class="range-toolbar">
        <div class="periods" role="group" aria-label="统计周期">
          <button v-for="period in periods" :key="period" type="button" :aria-pressed="!range && days === period" @click="selectPeriod(period)">
            {{ period }} 天
          </button>
        </div>
        <form class="date-range" @submit.prevent="applyRange">
          <label><span>起始日期</span><input v-model="from" type="date" class="field-control" required /></label>
          <label><span>截止日期</span><input v-model="to" type="date" class="field-control" required :min="from || undefined" /></label>
          <button type="submit" class="action-button" :disabled="loading">应用日期</button>
        </form>
      </div>
      <div v-if="modelOptions.length || toolOptions.length" class="cost-filters">
        <label class="compact-field">模型
          <select v-model="model" class="field-control"><option :value="undefined">全部模型</option>
            <option v-for="item in modelOptions" :key="item" :value="item">{{ item || '未记录模型' }}</option>
          </select>
        </label>
        <label class="compact-field">工具或业务阶段
          <select v-model="tool" class="field-control"><option :value="undefined">全部阶段</option>
            <option v-for="item in toolOptions" :key="item" :value="item">{{ toolLabel(item) }}</option>
          </select>
        </label>
      </div>
      <div v-if="loading" class="usage-metrics" role="status" aria-label="正在读取模型统计">
        <Skeleton v-for="index in 5" :key="index" height="65px" />
      </div>
      <ErrorState v-else-if="error" :message="error" @retry="load" />
      <template v-else-if="usage">
        <p class="usage-range">{{ usage.range.from }} 至 {{ usage.range.to }}</p>
        <EmptyState v-if="usage.demo" title="当前筛选下暂无真实调用记录" />
        <dl v-else class="usage-metrics">
          <div v-for="card in metrics" :key="card.label" class="bento-inset"><dt>{{ card.label }}</dt><dd>{{ card.value }}</dd></div>
        </dl>
        <p v-if="!usage.demo" class="usage-note">
          金额来自入库计费快照，可能包含费率估算。<span v-if="usage.totals.unpriced_calls"> {{ count(usage.totals.unpriced_calls) }} 次调用未核价。</span>
        </p>
      </template>
    </section>
    <template v-if="usage && !usage.demo && !loading && !error">
      <section class="bento-card usage-panel" aria-labelledby="admin-cost-title">
        <header class="usage-head">
          <div><h2 id="admin-cost-title">每日成本</h2>
            <p>{{ longRange ? '长区间按有调用记录的日期绘制，费用按币种独立统计。' : '按币种独立统计，缺少金额的日期留空。' }}</p>
          </div>
          <label v-if="currencies.length" class="compact-field">成本币种
            <select v-model="currency" class="field-control"><option v-for="item in currencies" :key="item">{{ item }}</option></select>
          </label>
        </header>
        <AdminDailySeries :points="costPoints" :format="costLabel" empty="该周期暂无已核算金额" />
        <details class="usage-details">
          <summary>查看每日明细</summary>
          <div class="usage-table" tabindex="0" role="region" aria-label="每日用量明细">
            <table>
              <thead><tr><th scope="col">日期</th><th scope="col">调用次数</th><th scope="col">输入 Token</th><th scope="col">输出 Token</th><th scope="col">已核算费用</th></tr></thead>
              <tbody><tr v-for="row in usage.by_day" :key="row.date"><th scope="row">{{ row.date }}</th><td>{{ count(row.calls) }}</td>
                <td>{{ count(row.input_tokens) }}</td><td>{{ count(row.output_tokens) }}</td><td>{{ money(row.costs) }}</td></tr></tbody>
            </table>
          </div>
        </details>
      </section>
      <div class="breakdown-grid">
        <section v-for="ranking in rankings" :key="ranking.id" class="bento-card usage-panel" :aria-labelledby="ranking.id">
          <header class="usage-head"><div><h2 :id="ranking.id">{{ ranking.title }}</h2>
            <p>{{ selectedCurrency ? '按 ' + selectedCurrency + ' 金额排序，最多显示 10 项' : '按调用次数排序，最多显示 10 项' }}</p></div></header>
          <EmptyState v-if="!ranking.rows.length" title="暂无明细" />
          <div v-else class="usage-table" tabindex="0" role="region" :aria-label="ranking.title + '明细'">
            <table>
              <thead><tr><th scope="col">名称</th><th scope="col">调用次数</th><th scope="col">已核算费用</th></tr></thead>
              <tbody><tr v-for="row in ranking.rows" :key="row.key">
                <th scope="row">{{ ranking.label(row.key) }}</th><td>{{ count(row.calls) }}</td><td>{{ money(row.costs) }}</td>
              </tr></tbody>
            </table>
          </div>
        </section>
      </div>
      <div class="breakdown-grid">
        <section class="bento-card usage-panel" aria-labelledby="admin-accounts-usage">
          <header class="usage-head"><div><h2 id="admin-accounts-usage">账号用量排行</h2><p>按调用次数列出前 20 个账号</p></div></header>
          <EmptyState v-if="!usage.by_user.length" title="暂无账号用量" />
          <div v-else class="usage-table" tabindex="0" role="region" aria-label="账号用量排行明细">
            <table>
              <thead><tr><th scope="col">账号</th><th scope="col">调用次数</th><th scope="col">已核算费用</th></tr></thead>
              <tbody><tr v-for="row in usage.by_user" :key="row.user_id">
                <th scope="row">{{ row.username ?? row.user_id }}</th><td>{{ count(row.calls) }}</td><td>{{ money(row.costs) }}</td>
              </tr></tbody>
            </table>
          </div>
        </section>
        <section class="bento-card usage-panel" aria-labelledby="admin-capability-usage">
          <header class="usage-head"><div><h2 id="admin-capability-usage">按模型能力</h2><p>调用次数与 Token 上报</p></div>
            <label class="compact-field">能力
              <select v-model="capability" class="field-control"><option value="">全部</option>
                <option v-for="row in usage.by_capability" :key="row.capability" :value="row.capability">{{ labels[row.capability] }}</option>
              </select>
            </label>
          </header>
          <EmptyState v-if="!capabilityRows.length" title="暂无能力用量" />
          <div v-else class="usage-table" tabindex="0" role="region" aria-label="按能力统计的用量">
            <table>
              <thead><tr><th scope="col">能力</th><th scope="col">调用次数</th><th scope="col">输入 Token</th><th scope="col">输出 Token</th></tr></thead>
              <tbody><tr v-for="row in capabilityRows" :key="row.capability">
                <th scope="row">{{ labels[row.capability] }}</th><td>{{ count(row.calls) }}</td>
                <td>{{ count(row.input_tokens) }}</td><td>{{ count(row.output_tokens) }}</td>
              </tr></tbody>
            </table>
          </div>
        </section>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ApiError } from '@/api/client'
import { getAdminUsageBreakdown, type AdminCostRow, type AdminUsageBreakdown, type AdminUsageDays } from '@/api/endpoints/admin'
import type { CostAmount } from '@/api/endpoints/taskUsage'
import AppIcon from '@/components/common/AppIcon.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import AdminDailySeries from './AdminDailySeries.vue'

const periods = [7, 30, 90] as const
const days = ref<AdminUsageDays>(7)
const range = ref<{ from: string; to: string }>()
const from = ref('')
const to = ref('')
const currency = ref('')
const capability = ref('')
const model = ref<string>()
const tool = ref<string>()
const modelOptions = ref<string[]>([])
const toolOptions = ref<string[]>([])
const usage = ref<AdminUsageBreakdown>()
const loading = ref(false)
const error = ref('')
let controller: AbortController | undefined

const integerFormat = new Intl.NumberFormat('zh-CN')
const amountFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 6, minimumFractionDigits: 2 })
const count = (value: number | null): string => value === null ? '未上报' : integerFormat.format(value)
const money = (costs: CostAmount[]): string => costs
  .map(({ currency: unit, amount_micros }) => unit + ' ' + amountFormat.format(amount_micros / 1_000_000))
  .join(' / ') || '暂无金额'

const labels = { text: '文本', vision: '识图', image: '生图', other: '其他' }
const stages: Record<string, string> = {
  product: '产品分析', market: '市场洞察', listing: 'Listing 优化', compliance: '合规检测', quality: '交叉质检',
}
const toolLabel = (key: string) => stages[key] ?? (key || '未归类')
const metrics = computed(() => {
  const totals = usage.value?.totals
  if (!totals) return []
  const images = usage.value?.by_capability.find(row => row.capability === 'image')
  return [
    { label: '模型调用', value: count(totals.calls) },
    { label: '输入 Token', value: count(totals.input_tokens) },
    { label: '输出 Token', value: count(totals.output_tokens) },
    { label: '生图调用', value: count(images?.calls ?? 0) },
    { label: '已核算费用', value: money(totals.costs) },
  ]
})
const currencies = computed(() => [...new Set((usage.value?.totals.costs ?? []).map(item => item.currency))])
const selectedCurrency = computed(() => currencies.value.includes(currency.value) ? currency.value : currencies.value[0] ?? '')
const longRange = computed(() => (usage.value?.range.days ?? 0) > 366)
const costPoints = computed(() => {
  const result = usage.value
  if (!result || !selectedCurrency.value) return []
  const first = Date.parse(result.range.from)
  const last = Date.parse(result.range.to)
  const dayMs = 86_400_000
  const amounts = new Map(result.by_day.map(row => [row.date,
    row.costs.find(item => item.currency === selectedCurrency.value)?.amount_micros]))
  const dates = longRange.value ? [...amounts.keys()] : Array.from({ length: (last - first) / dayMs + 1 }, (_, index) =>
    new Date(first + index * dayMs).toISOString().slice(0, 10))
  return dates.map(date => {
    const amount = amounts.get(date)
    return { date, value: amount === undefined ? null : amount / 1_000_000 }
  })
})
const costLabel = (value: number) => selectedCurrency.value + ' ' + amountFormat.format(value)
const capabilityRows = computed(() => (usage.value?.by_capability ?? []).filter(row => !capability.value || row.capability === capability.value))
function ranked(rows: AdminCostRow[]): AdminCostRow[] {
  const amount = (row: AdminCostRow) => row.costs.find(item => item.currency === selectedCurrency.value)?.amount_micros ?? -1
  return [...rows].sort((a, b) => amount(b) - amount(a) || b.calls - a.calls).slice(0, 10)
}
const rankings = computed(() => [
  { id: 'admin-model-costs', title: '模型成本排行', rows: ranked(usage.value?.by_model ?? []), label: (key: string) => key || '未记录模型' },
  { id: 'admin-tool-costs', title: '工具与阶段成本排行', rows: ranked(usage.value?.by_tool ?? []), label: toolLabel },
])

function selectPeriod(period: AdminUsageDays): void {
  if (!range.value && days.value === period) return
  model.value = tool.value = undefined
  days.value = period
  range.value = undefined
}

function applyRange(): void {
  if (!from.value || !to.value || to.value < from.value) return
  model.value = tool.value = undefined
  range.value = { from: from.value, to: to.value }
}

async function load(): Promise<void> {
  controller?.abort()
  const request = new AbortController()
  controller = request
  loading.value = true
  error.value = ''
  try {
    const result = await getAdminUsageBreakdown(days.value, request.signal, range.value, model.value, tool.value)
    if (!result?.range || !Array.isArray(result.totals?.costs) || !Array.isArray(result.by_day)
      || !Array.isArray(result.by_user) || !Array.isArray(result.by_capability)
      || !Array.isArray(result.by_model) || !Array.isArray(result.by_tool)) throw new Error('Invalid admin usage')
    if (request.signal.aborted) return
    usage.value = result
    if (model.value === undefined && tool.value === undefined) {
      modelOptions.value = result.by_model.map(item => item.key).sort()
      toolOptions.value = result.by_tool.map(item => item.key).sort()
    }
    currency.value = selectedCurrency.value
    if (!result.by_capability.some(row => row.capability === capability.value)) capability.value = ''
  } catch (cause) {
    if (request.signal.aborted) return
    const status = cause instanceof ApiError ? cause.status : 0
    error.value = [401, 403].includes(status) ? '请使用有效的管理员会话。'
      : [404, 501].includes(status) ? '平台用量接口尚未接通。' : '模型统计读取失败，请重试。'
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

watch([days, range, model, tool], load, { immediate: true })
onBeforeUnmount(() => controller?.abort())
</script>

<style scoped>
.admin-usage { display: grid; gap: var(--workspace-section-gap); min-width: 0; }
.usage-panel { display: grid; align-content: start; gap: var(--sp-4); min-width: 0; padding: var(--admin-panel-padding); }
.usage-head, .range-toolbar, .date-range, .cost-filters { display: flex; flex-wrap: wrap; align-items: end; gap: 7px 12px; }
.usage-head, .range-toolbar { justify-content: space-between; }
.usage-head { align-items: start; }
h2, p, dl, dd { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: 18px; }
p, dt, label, .usage-note { color: var(--glacier-readable); font-size: 13px; }
.usage-range { font-variant-numeric: tabular-nums; }
.date-range label, .compact-field { display: grid; min-width: 0; gap: 3px; }
.field-control { min-width: 0; max-width: 100%; }
.action-button { border-radius: 8px; }
.periods { display: flex; gap: 2px; padding: 3px; border: 1px solid var(--glacier-line); border-radius: 8px; background: var(--glacier-page); }
.periods button { min-height: 36px; color: var(--glacier-readable); border: 1px solid transparent; border-radius: 5px; background: transparent; padding: 0 9px; font: inherit; font-size: 13px; cursor: pointer; }
.periods button:hover, .periods button[aria-pressed=true] { background: white; border-color: var(--glacier-line); color: var(--glacier-ink); }
.usage-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 150px), 1fr)); gap: 10px; }
.usage-metrics > div { min-width: 0; padding: 12px; --bento-surface: var(--glacier-page); }
.usage-metrics dd { font-size: clamp(17px, 2vw, 23px); font-weight: 750; font-variant-numeric: tabular-nums; }
.usage-details summary { width: fit-content; cursor: pointer; color: var(--c-primary); font-weight: 650; }
.usage-details[open] .usage-table { margin-top: 8px; }
.breakdown-grid { display: grid; gap: var(--bento-gap); grid-template-columns: repeat(2, minmax(0, 1fr)); }
.usage-table { min-width: 0; overflow-x: auto; border: 1px solid var(--glacier-line); border-radius: 10px; }
table { width: 100%; min-width: 330px; border-collapse: collapse; }
thead { background: var(--glacier-page); }
th, td { padding: 9px 12px; border-bottom: 1px solid var(--glacier-line); text-align: start; overflow-wrap: anywhere; }
tbody tr:last-child :is(th, td) { border: 0; }
tbody tr:hover { background: var(--glacier-page); }
@media (max-width: 930px) { .breakdown-grid { grid-template-columns: minmax(0, 1fr); } }
</style>
