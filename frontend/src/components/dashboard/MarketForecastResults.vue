<template>
  <section class="market-results" aria-labelledby="market-results-title">
    <header class="result-head">
      <div>
        <h2 id="market-results-title">市场需求分析</h2>
        <p>{{ data.scope.market }} · {{ data.scope.platform }} · 未来 {{ report.input.horizon_days }} 天<span v-if="report.input.query"> · {{ report.input.query }}</span></p>
      </div>
      <span v-if="data.demo" class="demo-tag">{{ example ? '示例报告' : '演示结果' }}</span>
    </header>
    <p v-if="data.demo" class="demo-notice" role="status">
      {{ example ? '此示例展示报告结构。' : '当前服务返回演示候选，缺少已接入的真实市场数据。' }}
    </p>

    <dl v-if="!data.demo && data.candidates.length" class="metric-grid" aria-label="本次结果的证据覆盖">
      <div v-for="metric in metrics" :key="metric.label" class="metric">
        <dt><AppIcon :name="metric.icon" /> {{ metric.label }}</dt>
        <dd><strong>{{ metric.value }}</strong><small>{{ metric.note }}</small></dd>
      </div>
    </dl>
    <div v-if="!data.demo" class="trend-empty">
      <AppIcon name="info" />
      <p><strong>当前结果暂无市场趋势数据</strong><span>搜索热度和市场信号只用于寻找方向。销量区间须有独立的成交依据。</span></p>
    </div>

    <section class="opportunities" aria-labelledby="opportunities-title">
      <div class="result-head">
        <div><h3 id="opportunities-title"><AppIcon name="box" /> 选品机会</h3>
          <p>{{ data.candidates.length }} 个{{ data.demo ? '演示' : '' }}候选方向</p></div>
      </div>
      <div v-if="data.candidates.length" class="candidate-grid">
        <article v-for="candidate in data.candidates" :key="candidate.id" class="result-panel candidate">
          <header>
            <p>{{ candidate.category || '类目待补充' }}</p>
            <span class="decision" :data-decision="candidate.decision">{{ decisionLabels[candidate.decision] }}</span>
            <h4>{{ candidate.product }}</h4>
          </header>
          <p class="candidate-conclusion"><strong>分析依据</strong> {{ candidate.reason || '需要补充调研依据。' }}</p>
          <p v-if="candidate.risk" class="candidate-conclusion"><strong>主要风险</strong> {{ candidate.risk }}</p>
          <p v-if="candidate.next_step" class="candidate-conclusion"><strong>下一步</strong> {{ candidate.next_step }}</p>
          <div v-if="!data.demo" class="candidate-data">
            <span>关联来源</span>
            <button v-for="source in candidateSources(candidate)" :key="source.id" class="evidence-index" type="button"
              :aria-label="'查看来源 ' + source.title" @click="focusSource(source.index)">
              {{ source.index }} · {{ sourceLabels[source.kind] }}
            </button>
            <span v-if="!candidateSources(candidate).length">待补充</span>
          </div>
          <details v-if="candidateEstimate(candidate)" class="estimate">
            <summary>未来 {{ report.input.horizon_days }} 天 · 单店销量参考</summary>
            <p><strong>{{ candidateEstimate(candidate) }} 件</strong> · {{ basisLabels[candidate.estimate!.basis] }} · {{ confidenceLabels[candidate.estimate!.confidence] }}</p>
            <p>{{ candidate.estimate!.assumptions }}</p>
          </details>
          <p v-else-if="!data.demo" class="estimate-reason">{{ estimateReason(candidate) }}</p>
          <button v-if="!data.demo" class="action-button candidate-action" type="button" @click="emit('take', candidate)">
            带入报告工作台 <AppIcon name="arrow" />
          </button>
        </article>
      </div>
      <p v-else class="trend-empty" role="status">{{ data.demo ? '演示库未匹配到此关键词，不代表实际市场没有需求。可转到联网市场调研。' : '当前条件下暂无候选商品。可以放宽关键词后重试。' }}</p>
    </section>

    <section v-if="data.summary" class="result-panel advice" aria-labelledby="forecast-advice-title">
      <h3 id="forecast-advice-title"><AppIcon name="spark" /> {{ data.demo ? '示例说明' : '本次分析概览' }}</h3>
      <p>{{ data.summary }}</p>
    </section>

    <details class="result-panel evidence">
      <summary>数据来源、周期与预测限制</summary>
      <p v-if="data.window.from && data.window.to">分析窗口 {{ data.window.from }} 至 {{ data.window.to }}</p>
      <p v-if="generatedAt">生成时间 {{ generatedAt }}</p>
      <ol v-if="sources.length">
        <li v-for="source in sources" :id="'market-forecast-source-' + source.index" :key="source.id" tabindex="-1">
          <a v-if="source.href" :href="source.href" target="_blank" rel="noopener noreferrer">{{ source.title }}</a>
          <span v-else>{{ source.title }}</span>
          <small>{{ sourceLabels[source.kind] }}<span v-if="source.through"> · 数据截至 {{ source.through }}</span></small>
        </li>
      </ol>
      <p v-else>当前结果暂无可追溯的市场数据源。</p>
      <ul v-if="data.limitations.length"><li v-for="(item, index) in data.limitations" :key="index">{{ item }}</li></ul>
    </details>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'
import type { ForecastCandidate } from '@/api/endpoints/forecast'
import type { MarketForecast } from '@/data/forecast'
import { sourceUrl } from '@/data/competitorProducts'

const props = defineProps<{ report: MarketForecast; example: boolean }>()
const emit = defineEmits<{ take: [candidate: ForecastCandidate] }>()
const data = computed(() => props.report.data)
const decisionLabels = { test: '优先小批试卖', watch: '继续观察', hold: '暂缓上架' }
const basisLabels = { sales_history: '基于历史成交', calibrated_comparables: '基于同类成交校准' }
const confidenceLabels = { low: '低置信', medium: '中置信', high: '高置信' }
const sourceLabels = { observed_sales: '成交记录', search_interest: '搜索热度', market_signal: '市场信号' }
const number = new Intl.NumberFormat('zh-CN')
const sources = computed(() => data.value.sources.map((source, index) => {
  const href = sourceUrl(source.url ?? '')
  return { ...source, index: index + 1, href: href.startsWith('https:') ? href : '' }
}))
const metrics = computed(() => [
  { label: '候选方向', icon: 'box', value: data.value.candidates.length + ' 个', note: '本次返回的商品方向' },
  { label: '关联来源', icon: 'link', value: sources.value.filter(s => data.value.candidates.some(c => c.source_ids.includes(s.id))).length + ' 个',
    note: '按候选引用的来源去重' },
  { label: '可展示销量区间', icon: 'forecast', value: data.value.candidates.filter(c => candidateEstimate(c)).length + ' 个',
    note: '成交依据与区间均完整的方向' },
] as const)
const generatedAt = computed(() => {
  const date = new Date(data.value.generated_at)
  return Number.isFinite(date.getTime()) ? date.toLocaleString('zh-CN') : ''
})
function candidateSources(candidate: ForecastCandidate) {
  return sources.value.filter((source) => candidate.source_ids?.includes(source.id))
}
function candidateEstimate(candidate: ForecastCandidate): string {
  const estimate = candidate.estimate
  if (data.value.demo || !estimate || !Object.prototype.hasOwnProperty.call(basisLabels, estimate.basis)
      || !Object.prototype.hasOwnProperty.call(confidenceLabels, estimate.confidence) || typeof estimate.assumptions !== 'string' || !estimate.assumptions.trim()
      || !Number.isSafeInteger(estimate.low) || !Number.isSafeInteger(estimate.high)
      || estimate.low < 0 || estimate.high < estimate.low
      || !candidateSources(candidate).some((source) => source.kind === 'observed_sales')) return ''
  return number.format(estimate.low) + '–' + number.format(estimate.high)
}
function estimateReason(candidate: ForecastCandidate): string {
  const evidence = candidateSources(candidate)
  if (!evidence.length) return '暂无可回查的成交来源，不展示销量。'
  if (!evidence.some(source => source.kind === 'observed_sales')) return '只有市场线索，不能据此估算销量。'
  return '成交区间或测算依据不完整，暂不展示销量。'
}

function focusSource(index: number): void {
  const item = document.getElementById('market-forecast-source-' + index)
  const section = item?.closest('details')
  if (section) section.open = true
  item?.focus()
}
</script>

<style scoped>
.market-results, .opportunities { display: grid; gap: 13px; min-width: 0; }
h2, h3, h4, p, dl, dd { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: 21px; }
h3 { display: flex; gap: 8px; align-items: center; font-size: 16px; }
h3 .app-icon, dt .app-icon { color: var(--forecast-deep); }
h4 { font-size: 14px; }
.result-head { display: flex; justify-content: space-between; align-items: start; gap: 10px; flex-wrap: wrap; }
.result-head p, .candidate header p { margin-top: 3px; color: var(--c-ink-2); }
.demo-tag, .decision { border-radius: 20px; padding: 3px 9px; background: #fff2df; color: #7d4b0f; font-size: 12px; font-weight: 700; }
.demo-notice { padding: 8px 11px; border-inline-start: 3px solid var(--forecast-warning); background: #fffbf3; color: #70450b; }
.metric-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 9px; }
.metric, .result-panel { min-width: 0; padding: clamp(12px, 1.5vw, 18px); border: 1px solid var(--forecast-border); border-radius: var(--r-card); background: #fff; }
.metric dt { display: flex; gap: 6px; align-items: center; font-weight: 650; }
.metric dt .app-icon { flex: none; }
.metric dd { display: grid; gap: 2px; margin-top: 7px; }
.metric strong { font-size: 24px; font-variant-numeric: tabular-nums; color: var(--forecast-ink); }
.metric small, .evidence small { color: var(--c-ink-2); }
.trend-empty { display: flex; align-items: center; gap: 12px; margin-top: 10px; padding: 12px; border-radius: var(--r-control); background: var(--forecast-bg); color: var(--c-ink-2); }
.trend-empty > .app-icon { flex: none; width: 24px; height: 24px; color: var(--forecast-deep); }
.trend-empty p, .candidate-conclusion { display: grid; gap: 3px; }
.trend-empty strong { color: var(--forecast-ink); }
.candidate-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.candidate { display: grid; gap: 13px; align-content: start; box-shadow: var(--glacier-panel-shadow); }
.candidate:only-child { grid-column: 1 / -1; }
.candidate header { border-bottom: 1px solid var(--forecast-border); padding-bottom: 10px; }
.candidate header { display: flex; flex-wrap: wrap; align-items: start; justify-content: space-between; gap: 5px 8px; }
.candidate h4 { width: 100%; font-size: 16px; }
.decision[data-decision='test'] { border-inline-start: 2px solid var(--forecast-success); color: #176650; background: #e7f7ef; }
.decision[data-decision='hold'] { border-inline-start: 2px solid var(--forecast-risk); color: #8c2929; background: #fceeee; }
.candidate-data { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; border-top: 1px solid var(--forecast-border); padding-top: 12px; color: var(--c-ink-2); }
.estimate-reason { color: #75501c; font-size: 13px; }
.estimate { padding: 11px 14px; background: var(--glacier-wash); border-radius: var(--r-control); }
.estimate p { margin-top: 6px; }
.candidate-conclusion { color: var(--c-ink-2); }
.candidate-conclusion strong { color: var(--forecast-ink); }
.candidate-action { justify-self: start; }
.evidence-index { min-width: 36px; min-height: 36px; margin-inline-end: 4px; border: 1px solid var(--forecast-border); border-radius: 6px; background: var(--forecast-bg); color: var(--forecast-ink); cursor: pointer; }
.advice p { margin-top: 6px; color: var(--c-ink-2); }
.evidence :is(ol, ul) { margin: 6px 0 0; padding-inline-start: 19px; overflow-wrap: anywhere; }
.evidence summary, .estimate summary { cursor: pointer; font-weight: 650; }
.evidence p, .evidence > ol, .evidence > ul { margin-top: 8px; color: var(--c-ink-2); }
.evidence a, .estimate { color: var(--forecast-ink); }
.evidence small { display: block; }
.evidence li { scroll-margin-top: calc(var(--topbar-h) + 12px); }
@media (max-width: 630px) {
  .metric { padding: 9px; }
  .metric dt { font-size: 12px; }
  .metric dd strong { font-size: 18px; }
  .metric dt .app-icon, .metric small { display: none; }
  .candidate-grid { grid-template-columns: minmax(0, 1fr); }
}
</style>
