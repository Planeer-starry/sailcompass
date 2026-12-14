<template>
  <section class="selection-panel" aria-labelledby="market-research">
    <header class="selection-head">
      <div><h2 id="market-research">联网市场调研</h2>
        <p class="muted">只查询已启用的外部来源。搜索结果是调研线索，不能当作成交量。</p></div>
      <div class="actions">
        <button v-if="activeJob && active(selected)" class="action-button" :disabled="stopping" type="button" @click="cancel">取消任务</button>
        <button v-else-if="selected && ['failed', 'cancelled', 'partial'].includes(selected.status)" class="action-button" type="button"
          :disabled="busy" @click="start(selected.id)">重试此任务</button>
      </div>
    </header>
    <div v-if="historyError" class="selection-warning" role="alert">
      <span><strong>历史调研读取失败</strong> · {{ historyError }}</span>
      <button class="action-button" type="button" :disabled="busy || activeJob" @click="refresh">重试读取历史调研</button>
    </div>
    <div v-if="error" class="selection-warning" role="alert">
      <span>{{ error }}</span>
      <button v-if="unreadJob" class="action-button" type="button" :disabled="busy || stopping"
        @click="open(unreadJob)">重新读取任务</button>
    </div>
    <p v-if="busy" class="muted" role="status">正在读取调研任务…</p>
    <div v-if="history.length" class="history-select">
      <label for="research-history">历史调研</label>
      <select id="research-history" class="field-control" :disabled="busy || stopping" :value="selected?.id || ''" @change="open(($event.target as HTMLSelectElement).value)">
        <option value="" disabled>选择一条调研记录</option>
        <option v-for="entry in history" :key="entry.id" :value="entry.id">
          {{ entry.query.market }} / {{ entry.query.platform }} · {{ entry.query.query || entry.query.category }} · {{ entry.created_at.slice(0, 16).replace('T', ' ') }} · {{ statusLabels[entry.status] }}
        </option>
      </select>
    </div>
    <template v-if="selected">
      <p role="status" :class="{ 'selection-warning': selected.status === 'partial' }"><strong>{{ statusLabels[selected.status] }}</strong><span v-if="selected.status === 'partial'"> · 请先查看哪些来源未返回数据，再判断样本是否足够。</span><span v-if="selected.error"> · {{ selected.error }}</span></p>
      <ol v-if="selected.steps.length" class="research-steps" aria-label="实际执行阶段">
        <li v-for="step in selected.steps" :key="step.stage">{{ stages[step.stage] || step.stage }}</li>
      </ol>
      <details v-if="selected.sources.length" class="weights" open>
        <summary>数据源与采集状态</summary>
        <ul class="source-list"><li v-for="source in selected.sources" :key="source.id"><strong>{{ source.name }}</strong>
          <span>{{ sourceLabels[source.status] || source.status }}<template v-if="source.count"> · {{ source.count }} 条</template></span>
          <small v-if="source.message">{{ source.message }}</small></li></ul>
      </details>
    </template>
    <template v-if="selected?.report">
      <header class="selection-head research-divider"><div><h3>联网选品机会排行榜</h3>
        <p class="muted">{{ selected.report.market }} / {{ selected.report.platform }} · {{ selected.report.window_from }} 至 {{ selected.report.window_to }}</p></div>
        <div class="actions" aria-label="调研报告导出"><button class="action-button" type="button" :disabled="!!exporting" @click="download('pdf')">导出 PDF</button>
          <button class="action-button" type="button" :disabled="!!exporting" @click="download('docx')">导出 Word</button></div>
      </header>
      <p v-if="!selected.report.ranking.length" class="muted">当前结果没有可核验的商品条目。</p>
      <div v-else class="selection-table" tabindex="0" aria-label="滚动浏览联网选品结果">
        <table><thead><tr><th scope="col">商品方向</th><th scope="col">市场 / 平台</th><th scope="col">参考价格</th>
          <th scope="col">同组竞品样本</th><th scope="col">需求趋势</th><th scope="col">综合评分</th><th scope="col">证据覆盖</th><th scope="col">来源</th></tr></thead>
          <tbody><tr v-for="row in selected.report.ranking" :key="row.id">
            <th scope="row"><RouterLink :to="{ name: 'MarketResearchProduct', params: { jobId: selected.id, productId: row.id } }">{{ row.product.product_name }}</RouterLink>
              <small v-if="row.product.brand">{{ row.product.brand }}</small></th>
            <td>{{ row.product.market ?? '待核验' }} / {{ row.product.platform ?? '未验证上架' }}</td>
            <td>{{ row.product.price == null || !row.product.currency ? '暂无可比报价' : `${row.product.currency} ${row.product.price}` }}</td>
            <td>{{ row.sample_competitors ?? '待补充' }}</td><td>{{ trendLabels[row.trend_direction] }}</td>
            <td>{{ row.score ?? '证据不足' }}</td><td>{{ row.coverage }}%</td>
            <td><a :href="row.product.product_url" target="_blank" rel="noopener noreferrer">{{ row.product.source_name }}</a></td>
          </tr></tbody>
        </table>
      </div>
      <details v-if="selected.report.prices.length" class="weights" open><summary>样本价格分布</summary>
        <ul class="source-list"><li v-for="(row, index) in selected.report.prices" :key="index"><strong>{{ row.source_name }} · {{ row.currency }}</strong>
          <span>{{ row.low }}–{{ row.high }} · 中位 {{ row.median }} · {{ row.sample_size }} 条报价</span></li></ul>
      </details>
      <details v-if="comparisonChoices.length" class="weights">
        <summary>比较历史调研</summary>
        <div class="history-select">
          <label for="research-compare">同条件历史记录</label>
          <select id="research-compare" class="field-control" :value="previous?.id || ''" :disabled="loadingComparison"
            @change="compareWith(($event.target as HTMLSelectElement).value)">
            <option value="">选择历史记录</option>
            <option v-for="job in comparisonChoices" :key="job.id" :value="job.id">{{ job.created_at.slice(0, 16).replace('T', ' ') }}</option>
          </select>
        </div>
        <p v-if="previous?.report" class="muted">来源相同且口径匹配时可对照两次样本。独立采集的样本规模会变化。</p>
        <ul v-if="historicalPrices.length" class="source-list"><li v-for="row in historicalPrices" :key="row.key">
          <strong>{{ row.source }} · {{ row.currency }}</strong><span>历史中位 {{ row.oldMedian }}（{{ row.oldCount }} 条）／当前中位 {{ row.newMedian }}（{{ row.newCount }} 条）</span>
        </li></ul>
        <p v-else-if="previous?.report" class="muted">两次调研之间暂无同来源、同平台及币种的报价可对照。</p>
      </details>
      <details v-if="selected.report.links.length" class="weights"><summary>搜索线索 · {{ selected.report.links.length }} 条</summary>
        <ol class="source-list"><li v-for="link in selected.report.links" :key="link.url"><a :href="link.url" target="_blank" rel="noopener noreferrer">{{ link.title }}</a>
          <small>{{ link.source_name }} · {{ link.collected_at.slice(0, 10) }}</small></li></ol>
      </details>
      <details v-if="selected.report.series.length" class="weights"><summary>带日期的市场观测</summary>
        <div v-for="(series, index) in selected.report.series" :key="index" class="series-chart">
          <p class="muted">{{ series.product }} · {{ series.source }} · {{ series.method }}
            <a v-if="series.source_url" :href="series.source_url" target="_blank" rel="noopener noreferrer">查看来源</a></p>
          <SalesHistoryChart :sales="series.points.map(point => ({ day: point.observation_period, units: point.trend_value }))" indexed
            :title="series.kind === 'search_interest' ? '搜索热度指数' : '市场需求指数'" unit="指数 · 0–100" />
        </div>
      </details>
      <p v-else class="muted">暂无带日期的需求序列，当前结果不绘制趋势。</p>
      <div class="research-divider">
        <h3>AI 选品建议</h3>
        <p v-if="!selected.report.advice.length" class="muted">{{ aiLabels[selected.report.ai_status] || '暂无可用建议。' }}</p>
        <ul v-else class="source-list"><li v-for="(advice, index) in selected.report.advice" :key="index"><strong>{{ advice.kind === 'hypothesis' ? 'AI 推测' : 'AI 建议' }}</strong>
          <span>{{ advice.text }}</span><small>依据 {{ advice.evidence.map(caption).join('、') }}</small></li></ul>
      </div>
      <details class="weights"><summary>数据局限性</summary><ul><li v-for="line in selected.report.limitations" :key="line">{{ line }}</li></ul></details>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { ApiError } from '@/api/client'
import { readSse } from '@/api/sse'
import { cancelResearch, exportResearch, readResearch, researchEvents, researchHistory, retryResearch, startResearch, type ResearchJob } from '@/api/endpoints/marketResearch'
import type { SelectionQuery } from '@/api/endpoints/selection'
import { downloadBlob } from '@/utils/downloadBlob'
import { useSessionStore } from '@/stores/session'
import SalesHistoryChart from './SalesHistoryChart.vue'
import { selectionMessage } from './selectionFeedback'

const props = defineProps<{ criteria: SelectionQuery }>()
const emit = defineEmits<{ busy: [value: boolean] }>()
const route = useRoute()
const session = useSessionStore()
const selected = shallowRef<ResearchJob>()
const history = shallowRef<ResearchJob[]>([])
const error = ref('')
const historyError = ref('')
const unreadJob = ref('')
const busy = ref(false)
const stopping = ref(false)
const exporting = ref<'pdf' | 'docx'>()
const previous = shallowRef<ResearchJob>()
const loadingComparison = ref(false)
const statusLabels = { queued: '等待执行', running: '正在调研', completed: '调研完成', partial: '已生成部分结果', failed: '调研失败', cancelled: '任务已取消' }
const stages: Record<string, string> = { connect: '检查数据源', search: '查询数据源', extract: '清洗商品资料', competitors: '整理竞品样本', demand: '核对需求观测', advice: '生成选品建议' }
const sourceLabels: Record<string, string> = { ready: '等待返回', ok: '已读取', cached: '缓存命中', failed: '采集失败', unconfigured: '未配置', out_of_scope: '不在适用范围', disabled: '已停用', empty: '暂无记录' }
const aiLabels: Record<string, string> = { unconfigured: '当前账号尚无可用文字模型。已保留可核验的研究结果。', insufficient: '模型未返回带有效证据的建议。', unavailable: '模型暂未完成分析，可信观测已保留。' }
const trendLabels = { up: '上升', down: '下降', stable: '稳定', unknown: '待补充' }
let request: AbortController | undefined
let historyReq: AbortController | undefined
let compareReq: AbortController | undefined

function active(job?: ResearchJob) { return job?.status === 'running' || job?.status === 'queued' }
const activeJob = computed(() => active(selected.value) || history.value.some(active))
const comparisonChoices = computed(() => {
  const current = selected.value
  if (!current?.report) return []
  const keys = ['market', 'platform', 'days', 'query', 'category'] as const
  return history.value.filter(entry => entry.id !== current.id && entry.created_at < current.created_at &&
    (entry.status === 'completed' || entry.status === 'partial') && keys.every(key => entry.query[key] === current.query[key]))
})
const historicalPrices = computed(() => {
  function priceKey(row: NonNullable<ResearchJob['report']>['prices'][number]) {
    return JSON.stringify([row.source_name, row.platform, row.market, row.currency])
  }
  const earlier = new Map(previous.value?.report?.prices.map(row => [priceKey(row), row]))
  return (selected.value?.report?.prices ?? []).flatMap(row => {
    const key = priceKey(row)
    const match = earlier.get(key)
    return match ? [{ key, source: row.source_name, currency: row.currency, oldMedian: match.median,
      oldCount: match.sample_size, newMedian: row.median, newCount: row.sample_size }] : []
  })
})
watch([busy, activeJob], ([waiting, running]) => emit('busy', waiting || running))
watch(() => selected.value?.id, () => { compareReq?.abort(); previous.value = undefined; loadingComparison.value = false })
onBeforeUnmount(() => { request?.abort(); historyReq?.abort(); compareReq?.abort() })

function describe(cause: unknown) {
  return selectionMessage(cause, '调研操作未完成，请重试。')
}

function update(job: ResearchJob) {
  selected.value = job
  history.value = [job, ...history.value.filter(({ id }) => id !== job.id)].sort((a, b) => b.created_at.localeCompare(a.created_at))
}

async function refresh() {
  historyReq?.abort()
  const controller = new AbortController()
  historyReq = controller
  historyError.value = ''
  try {
    const jobs = await researchHistory(controller.signal)
    if (controller.signal.aborted) return
    if (!Array.isArray(jobs)) throw new Error('历史调研数据不完整。')
    history.value = jobs
    const id = typeof route.query.research === 'string' ? route.query.research : jobs.find(active)?.id ?? jobs[0]?.id
    if (id) await open(id)
  } catch (cause) {
    if (!controller.signal.aborted) historyError.value = selectionMessage(cause, '暂时无法读取历史调研。')
  }
}

watch(() => session.user?.id, () => {
  request?.abort()
  historyReq?.abort()
  historyError.value = ''
  unreadJob.value = ''
  busy.value = false
  selected.value = undefined
  history.value = []
  error.value = ''
  if (session.user) void refresh()
}, { immediate: true })

function begin() {
  // 初始历史列表晚于主动查询返回时，不能切回旧任务。
  historyReq?.abort()
  request?.abort()
  error.value = ''
  unreadJob.value = ''
  return (request = new AbortController())
}

async function start(retryId?: string) {
  if (activeJob.value || busy.value) return
  if (!retryId && (!props.criteria.market || !props.criteria.platform || !(props.criteria.query || props.criteria.category))) {
    error.value = '请选择市场和销售平台，并填写商品关键词或类目。'
    return
  }
  if (!retryId && (Object.values(props.criteria.weights).some(val => !Number.isInteger(val) || val < 0 || val > 100)
    || Object.values(props.criteria.weights).reduce((sum, value) => sum + value, 0) !== 100)) {
    error.value = '请确认五项评分权重合计 100%，每项为非负整数。'
    return
  }
  const controller = begin()
  busy.value = true
  try {
    const result = retryId ? await retryResearch(retryId, controller.signal) : await startResearch(props.criteria, controller.signal)
    if (controller.signal.aborted) return
    update(result)
    busy.value = false
    if (active(result)) await followJob(result.id, controller.signal)
  } catch (cause) { if (!controller.signal.aborted) error.value = describe(cause) }
  finally { if (request === controller) busy.value = false }
}

async function open(id: string) {
  if (!id) return
  const controller = begin()
  busy.value = true
  if (selected.value?.id !== id) selected.value = undefined
  try {
    const result = await readResearch(id, controller.signal)
    if (controller.signal.aborted) return
    update(result)
    busy.value = false
    if (active(result)) await followJob(id, controller.signal)
  } catch (cause) {
    if (!controller.signal.aborted) {
      unreadJob.value = id
      error.value = selectionMessage(cause, '暂时无法读取调研任务。')
    }
  } finally { if (request === controller) busy.value = false }
}

async function compareWith(id: string) {
  compareReq?.abort()
  const controller = new AbortController()
  compareReq = controller
  previous.value = undefined
  loadingComparison.value = !!id
  if (!id) return
  try {
    const result = await readResearch(id, controller.signal)
    if (!controller.signal.aborted) previous.value = result
  } catch (cause) { if (!controller.signal.aborted) error.value = describe(cause) }
  finally { if (compareReq === controller) loadingComparison.value = false }
}

// 订阅或轮询中断后仅重新读取原任务，不重复发起联网调研。
async function followJob(id: string, signal: AbortSignal) {
  try {
    await watchJob(id, signal)
    if (signal.aborted || !active(selected.value)) return
    unreadJob.value = id
    error.value = '本次等待已结束。调研任务仍在进行，可重新读取进度。'
  } catch (cause) {
    if (!signal.aborted) {
      unreadJob.value = id
      error.value = selectionMessage(cause, '任务进度暂时无法刷新。')
    }
  }
}

async function watchJob(id: string, signal: AbortSignal) {
  try {
    const stream = await researchEvents(id, signal)
    await readSse(stream, (name, payload) => {
      if (name !== 'job' || signal.aborted) return
      update(payload as ResearchJob)
    })
  } catch (cause) { if (!signal.aborted && cause instanceof ApiError && cause.status === 401) throw cause }
  // A proxy can interrupt an SSE connection. Read durable task state until it finishes.
  for (let attempt = 0; attempt < 90 && !signal.aborted; attempt++) {
    const result = await readResearch(id, signal)
    if (signal.aborted) return
    update(result)
    if (!active(result)) return
    await new Promise(resolve => setTimeout(resolve, 2000))
  }
}

async function cancel() {
  if (!selected.value || stopping.value) return
  const id = selected.value.id
  stopping.value = true
  try {
    const result = await cancelResearch(id)
    if (selected.value?.id === id) {
      request?.abort()
      unreadJob.value = ''
      error.value = ''
      update(result)
    }
  } catch (cause) { error.value = describe(cause) }
  finally { stopping.value = false }
}

async function download(format: 'pdf' | 'docx') {
  if (!selected.value) return
  exporting.value = format
  try {
    const response = await exportResearch(selected.value.id, format)
    downloadBlob(response.blob, response.filename || `SailCompass-market-research.${format}`)
  } catch (cause) { error.value = describe(cause) }
  finally { exporting.value = undefined }
}

function caption(id: string) {
  const report = selected.value?.report
  if (id.startsWith('web-')) return report?.links[Number(id.slice(4))]?.title ?? id
  if (id.startsWith('series-')) return report?.series[Number(id.slice(7))]?.source ?? id
  return report?.ranking.find((item) => item.id === id)?.product.product_name ?? id
}

defineExpose({ start })
</script>

<style scoped src="./selection.css"></style>
<style scoped>
.history-select { display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: center; gap: 10px; }
.research-divider, .series-chart { border-top: 1px solid #dceaf1; padding-top: 10px; }
.research-steps { display: flex; flex-wrap: wrap; gap: 6px; list-style: none; padding: 0; }
.research-steps li { padding: 4px 8px; background: #eaf6fc; border-radius: var(--r-control); }
.source-list { display: grid; gap: 7px; padding-left: 18px; margin-top: 7px; }
.source-list span, .source-list small { margin-left: 8px; }
.series-chart { display: grid; gap: 6px; margin-top: 8px; }
.field-control { width: 100%; }
</style>
