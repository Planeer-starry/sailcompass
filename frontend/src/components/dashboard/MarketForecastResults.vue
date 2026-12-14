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

    <dl class="metric-grid" aria-label="核心指标">
      <div v-for="metric in metrics" :key="metric.label" class="metric">
        <dt><AppIcon :name="metric.icon" /> {{ metric.label }}</dt>
        <dd><strong>{{ metric.value }}</strong><small>{{ metric.note }}</small></dd>
      </div>
    </dl>

    <section class="result-panel" aria-labelledby="market-trend-title">
      <div class="result-head">
        <div><h3 id="market-trend-title"><AppIcon name="bars" /> 市场趋势</h3>
          <p>真实历史时间序列</p></div>
      </div>
      <div class="trend-empty">
        <AppIcon name="forecast" />
        <p><strong>当前结果暂无市场趋势数据</strong><span>市场信号与搜索热度可辅助判断需求。逐日走势需有连续的来源数据。</span></p>
      </div>
    </section>

    <section class="opportunities" aria-labelledby="opportunities-title">
      <div class="result-head">
        <div><h3 id="opportunities-title"><AppIcon name="box" /> 选品机会</h3>
          <p>{{ data.candidates.length }} 个候选方向</p></div>
      </div>
      <div v-if="data.candidates.length" class="candidate-grid">
        <article v-for="candidate in data.candidates" :key="candidate.id" class="result-panel candidate">
          <header>
            <p>{{ candidate.category || '类目待补充' }}</p>
            <span class="decision" :data-decision="candidate.decision">{{ decisionLabels[candidate.decision] }}</span>
            <h4>{{ candidate.product }}</h4>
          </header>
          <dl class="candidate-data">
            <div><dt>需求情况</dt><dd>暂无量化数据</dd></div>
            <div><dt>竞争程度</dt><dd>待调研</dd></div>
            <div><dt>价格区间</dt><dd>暂无报价</dd></div>
            <div><dt>数据来源</dt><dd>
              <template v-if="candidateSources(candidate).length">
                <button v-for="source in candidateSources(candidate)" :key="source.id" class="evidence-index" type="button"
                  :aria-label="'查看来源 ' + source.title" @click="focusSource(source.index)">{{ source.index }}</button>
              </template>
              <template v-else>暂无来源</template>
            </dd></div>
          </dl>
          <p class="candidate-conclusion"><strong>分析结论</strong> {{ candidate.reason || '待补充' }}</p>
          <details v-if="candidateEstimate(candidate)" class="estimate">
            <summary>有成交依据的单店销量参考</summary>
            <p><strong>{{ candidateEstimate(candidate) }} 件</strong> · {{ basisLabels[candidate.estimate!.basis] }} · {{ confidenceLabels[candidate.estimate!.confidence] }}</p>
            <p>{{ candidate.estimate!.assumptions }}</p>
          </details>
          <button v-if="!data.demo" class="action-button candidate-action" type="button" @click="emit('take', candidate)">
            带入报告工作台 <AppIcon name="arrow" />
          </button>
        </article>
      </div>
      <p v-else class="trend-empty">当前条件下暂无候选商品。可以放宽关键词后重试。</p>
    </section>

    <section class="result-panel advice" aria-labelledby="forecast-advice-title">
      <div class="result-head"><div><h3 id="forecast-advice-title"><AppIcon name="spark" /> {{ data.demo ? '建议示例' : 'AI 分析建议' }}</h3>
        <p>{{ data.summary || '暂无分析总览' }}</p></div></div>
      <div class="advice-columns">
        <section><h4>关注方向与市场机会</h4>
          <ul v-if="directions.length"><li v-for="candidate in directions" :key="candidate.id"><strong>{{ candidate.product }}</strong><p>{{ candidate.reason }}</p></li></ul>
          <p v-else>暂无选品机会建议。</p>
        </section>
        <section><h4>竞争风险</h4>
          <ul v-if="risks.length"><li v-for="risk in risks" :key="risk">{{ risk }}</li></ul>
          <p v-else>暂无已识别风险。</p>
        </section>
        <section><h4>进一步调研</h4>
          <ul v-if="nextSteps.length"><li v-for="step in nextSteps" :key="step">{{ step }}</li></ul>
          <p v-else>暂无具体调研建议。</p>
        </section>
      </div>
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
  { label: '市场需求指标', icon: 'bars', value: '—', note: '暂无量化需求指标' },
  { label: '关键词热度', icon: 'search', value: '—', note: '暂无可比热度数值' },
  { label: '竞争程度', icon: 'compare', value: '—', note: '暂无竞争强度指标' },
  { label: '数据覆盖情况', icon: 'report', value: data.value.demo ? '—' : sources.value.length + ' 个',
    note: sources.value.length ? '本次结果列出的来源' : '暂无可追溯来源' },
] as const)
const directions = computed(() => data.value.candidates.filter(({ decision }) => decision !== 'hold'))
const risks = computed(() => [...new Set(data.value.candidates.map(({ risk }) => risk).filter(Boolean))])
const nextSteps = computed(() => [...new Set(data.value.candidates.map(({ next_step }) => next_step).filter(Boolean))])
const generatedAt = computed(() => {
  const date = new Date(data.value.generated_at)
  return Number.isFinite(date.getTime()) ? date.toLocaleString('zh-CN') : ''
})
function candidateSources(candidate: ForecastCandidate) {
  return sources.value.filter((source) => candidate.source_ids.includes(source.id))
}
function candidateEstimate(candidate: ForecastCandidate): string {
  const estimate = candidate.estimate
  if (data.value.demo || !estimate || !Object.prototype.hasOwnProperty.call(basisLabels, estimate.basis)
      || !Object.prototype.hasOwnProperty.call(confidenceLabels, estimate.confidence) || !estimate.assumptions?.trim()
      || !Number.isSafeInteger(estimate.low) || !Number.isSafeInteger(estimate.high)
      || estimate.low < 0 || estimate.high < estimate.low
      || !candidateSources(candidate).some((source) => source.kind === 'observed_sales')) return ''
  return number.format(estimate.low) + '–' + number.format(estimate.high)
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
.metric-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 9px; }
.metric, .result-panel { min-width: 0; padding: clamp(12px, 1.5vw, 18px); border: 1px solid var(--forecast-border); border-radius: var(--r-card); background: #fff; }
.metric dt { display: flex; gap: 6px; align-items: center; font-weight: 650; }
.metric dt .app-icon { flex: none; }
.metric dd { display: grid; gap: 2px; margin-top: 7px; }
.metric strong { font-size: 24px; font-variant-numeric: tabular-nums; color: var(--forecast-ink); }
.metric small, .evidence small { color: var(--c-ink-2); }
.trend-empty { display: flex; align-items: center; gap: 12px; margin-top: 10px; padding: 12px; border-radius: var(--r-control); background: var(--forecast-bg); color: var(--c-ink-2); }
.trend-empty > .app-icon { flex: none; width: 24px; height: 24px; color: var(--forecast-deep); }
.trend-empty p, .estimate, .candidate-conclusion { display: grid; gap: 3px; }
.trend-empty strong { color: var(--forecast-ink); }
.candidate-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.candidate { display: grid; gap: 10px; align-content: start; }
.candidate header { display: flex; flex-wrap: wrap; align-items: start; justify-content: space-between; gap: 5px 8px; }
.candidate h4 { width: 100%; font-size: 16px; }
.decision[data-decision='test'] { border-inline-start: 2px solid var(--forecast-success); color: #176650; background: #e7f7ef; }
.decision[data-decision='hold'] { border-inline-start: 2px solid var(--forecast-risk); color: #8c2929; background: #fceeee; }
.candidate-data { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; border-top: 1px solid var(--forecast-border); padding-top: 9px; }
.candidate-data dt { font-size: 12px; color: var(--c-ink-2); }
.candidate-data dd { margin-top: 3px; }
.candidate-conclusion { color: var(--c-ink-2); }
.candidate-conclusion strong { color: var(--forecast-ink); }
.candidate-action { justify-self: start; }
.evidence-index { min-width: 28px; min-height: 26px; margin-inline-end: 4px; border: 1px solid var(--forecast-border); border-radius: 6px; background: var(--forecast-bg); color: var(--forecast-ink); cursor: pointer; }
.advice-columns { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 10px; }
.advice-columns section { border-top: 1px solid var(--forecast-border); padding-top: 9px; }
.advice-columns ul, .evidence :is(ol, ul) { margin: 6px 0 0; padding-inline-start: 19px; overflow-wrap: anywhere; }
.advice-columns li + li { margin-top: 6px; }
.advice-columns p { color: var(--c-ink-2); }
.evidence summary, .estimate summary { cursor: pointer; font-weight: 650; }
.evidence p, .evidence > ol, .evidence > ul { margin-top: 8px; color: var(--c-ink-2); }
.evidence a, .estimate { color: var(--forecast-ink); }
.evidence small { display: block; }
.evidence li { scroll-margin-top: calc(var(--topbar-h) + 12px); }
@media (max-width: 630px) {
  .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .candidate-grid, .advice-columns { grid-template-columns: minmax(0, 1fr); }
}
</style>
