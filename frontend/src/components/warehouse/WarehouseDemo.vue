<template>
  <section class="demo-flow" aria-label="仓库风险答辩演示">
    <div class="bento-card demo-banner">
      <span class="flag">答辩演示</span>
      <p>以下为虚构的仓库、成交和税费记录。预测与风险分析由后端实时计算，演示无需登录或配置模型。</p>
    </div>
    <p v-if="loading === 'catalog'" class="bento-card demo-card" role="status">正在载入答辩样例…</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <button v-if="error && !cases.length" type="button" class="action-button" @click="load">重新载入样例</button>

    <template v-if="current">
      <div class="demo-cases" aria-label="演示场景">
        <button v-for="row in cases" :key="row.id" class="bento-card demo-choice" type="button"
          :aria-pressed="selected === row.id" @click="select(row.id)">
          <strong>{{ row.scenario }}</strong>
          <span>{{ row.stock.product }}</span>
        </button>
      </div>
      <div class="demo-columns">
        <article class="bento-card demo-card">
          <h2><AppIcon name="box" /> 库存与税费台账</h2>
          <p class="muted">{{ current.stock.warehouse }} · {{ current.stock.sku }} · {{ current.stock.market }} / {{ current.stock.platform }}</p>
          <dl class="metrics">
            <div><dt>账面库存</dt><dd>{{ format(current.stock.on_hand) }} 件</dd></div>
            <div><dt>已预留</dt><dd>{{ format(current.stock.reserved) }} 件</dd></div>
            <div><dt>可售库存</dt><dd>{{ format(current.overview.available) }} 件</dd></div>
            <div><dt>补货到仓</dt><dd>{{ current.stock.lead_days }} 天</dd></div>
          </dl>
          <div class="evidence">
            <p>税费状态 <strong>{{ taxLabels[current.stock.tax.status] }}</strong></p>
            <p v-if="current.stock.tax.due_on">截止日 <strong>{{ current.stock.tax.due_on }}</strong></p>
            <p v-if="current.stock.tax.amount">台账金额 <strong>{{ current.stock.tax.amount }} {{ current.stock.tax.currency }}</strong></p>
          </div>
        </article>
        <article v-if="current.forecast" class="bento-card demo-card">
          <h2><AppIcon name="insight" /> 销量分析报告</h2>
          <p class="muted">未来 {{ current.forecast.horizon_days }} 天的销量预计</p>
          <strong class="forecast-number">{{ forecastRange }} 件</strong>
          <p class="muted">按 {{ current.forecast.sales.length }} 天样例成交的 7 日滚动均量推算。</p>
          <details class="evidence">
            <summary>查看最近 7 天样例成交</summary>
            <dl class="sales">
              <div v-for="sale in current.forecast.sales.slice(-7)" :key="sale.day">
                <dt>{{ sale.day.slice(5) }}</dt><dd>{{ sale.units }} 件</dd>
              </div>
            </dl>
          </details>
        </article>
      </div>
      <article class="bento-card demo-card agent" aria-labelledby="demo-warehouse-agent">
        <header class="agent-heading">
          <div>
            <h2 id="demo-warehouse-agent"><AppIcon name="spark" /> 仓库风险 Agent</h2>
            <p class="muted">结合当前 SKU 的库存、销量分析和税费台账。</p>
          </div>
          <button type="button" class="action-button action-button--primary"
            :disabled="loading === 'analysis'" @click="analyze">
            {{ loading === 'analysis' ? '正在分析…' : '运行风险分析' }} <AppIcon name="arrow" />
          </button>
        </header>
        <div v-if="result" class="analysis-result" aria-live="polite">
          <dl class="metrics">
            <div><dt>风险等级</dt><dd><span class="flag" :data-tone="result.level">{{ riskLabels[result.level] }}</span></dd></div>
            <div><dt>库存覆盖</dt><dd>{{ result.coverage_days === null ? '待估算' : format(result.coverage_days) + ' 天' }}</dd></div>
            <div><dt>补货参考</dt><dd>{{ result.suggested_replenishment === null ? '待估算' : format(result.suggested_replenishment) + ' 件' }}</dd></div>
          </dl>
          <ul class="findings">
            <li v-for="item in result.findings" :key="item.code" class="evidence">
              <h3>{{ item.title }}</h3>
              <p class="muted">{{ item.evidence }}</p>
              <p>{{ item.action }}</p>
            </li>
          </ul>
        </div>
      </article>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'
import {
  assessWarehouseDemo, listWarehouseDemo, type WarehouseAssessment, type WarehouseDemoRecord,
} from '@/api/endpoints/warehouse'

const cases = ref<WarehouseDemoRecord[]>([])
const selected = ref('')
const result = ref<WarehouseAssessment>()
const loading = ref('')
const error = ref('')
let request: AbortController | undefined

const current = computed(() => cases.value.find(({ id }) => id === selected.value))
const format = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 1 }).format
const riskLabels = { clear: '未触发风险', unknown: '资料待补', warning: '需要关注', high: '高风险' }
const taxLabels = { unknown: '待确认', pending: '待处理', paid: '已缴纳', not_applicable: '不适用' }
const forecastRange = computed(() => {
  const forecast = current.value?.forecast
  if (!forecast) return '—'
  const { units_low: low, units_high: high } = forecast
  return low === high ? format(low) : format(low) + '–' + format(high)
})

function cancel() {
  request?.abort()
  request = undefined
  loading.value = ''
}

async function run<T>(kind: string, fetchData: (signal: AbortSignal) => Promise<T>, apply: (data: T) => void) {
  cancel()
  error.value = ''
  const active = new AbortController()
  request = active
  loading.value = kind
  try {
    const data = await fetchData(active.signal)
    if (request === active) apply(data)
  } catch {
    if (request === active) error.value = kind === 'catalog' ? '样例载入失败，请重新载入。' : '风险分析暂未完成，请重试。'
  } finally {
    if (request === active) {
      request = undefined
      loading.value = ''
    }
  }
}

function load() {
  return run('catalog', listWarehouseDemo, ({ items }) => {
    cases.value = items
    selected.value = items[0]?.id ?? ''
  })
}

function select(id: string) {
  if (selected.value === id) return
  cancel()
  selected.value = id
  result.value = undefined
  error.value = ''
}

function analyze() {
  const id = selected.value
  if (!id) return
  return run('analysis', (signal) => assessWarehouseDemo(id, signal), (data) => { result.value = data })
}

onMounted(load)
onBeforeUnmount(cancel)
</script>

<style scoped>
.demo-flow, .analysis-result, .demo-card { display: grid; gap: var(--sp-3); min-width: 0; align-content: start; }
.demo-flow { gap: var(--workspace-section-gap); }
.demo-banner, .agent-heading { display: flex; gap: var(--sp-3); flex-wrap: wrap; align-items: center; }
.demo-banner, .demo-card { padding: clamp(16px, 2.4vw, 26px); }
.agent-heading { justify-content: space-between; }
.agent-heading p { margin-top: var(--sp-1); }
.demo-cases, .demo-columns, .metrics, .sales { display: grid; gap: var(--sp-3); }
.demo-cases, .metrics { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.demo-columns { grid-template-columns: 1fr 1fr; }
.demo-choice { display: grid; gap: var(--sp-1); padding: var(--sp-3); font: inherit; color: inherit; text-align: start; cursor: pointer; }
.demo-choice[aria-pressed="true"] { border-color: var(--c-primary); background: var(--c-selected); }
.demo-choice span, .muted, dt { color: var(--c-ink-2); }
h2, h3, p, dd, dl, ul { margin: 0; overflow-wrap: anywhere; }
h2 { display: flex; align-items: center; gap: var(--sp-2); font-size: var(--fs-section); }
h2 .app-icon { color: var(--c-primary); }
h3 { margin-bottom: var(--sp-1); font-size: 16px; }
dd { font-weight: 700; }
.flag { display: inline-block; padding: 2px var(--sp-2); border-radius: 6px; background: var(--c-yellow-bg); color: var(--c-yellow); font-weight: 700; }
.flag[data-tone="high"] { background: var(--c-red-bg); color: var(--c-red); }
.forecast-number { color: var(--c-primary); font-size: clamp(30px, 4vw, 45px); line-height: 1; }
.evidence, .metrics { background: var(--c-selected); padding: var(--sp-3); border-radius: var(--r-control); }
.evidence p + p { margin-top: var(--sp-1); }
.sales { grid-template-columns: repeat(auto-fit, minmax(50px, 1fr)); margin-top: var(--sp-2); }
summary { cursor: pointer; }
.findings { list-style: none; padding: 0; display: grid; gap: var(--sp-2); }
.error { color: var(--c-red); }
@media (max-width: 650px) { .demo-columns { grid-template-columns: 1fr; } }
@media (max-width: 440px) { .demo-cases, .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
