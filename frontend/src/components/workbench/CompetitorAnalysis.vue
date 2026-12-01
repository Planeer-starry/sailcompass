<template>
  <section class="analysis-panel" aria-labelledby="competitor-ai-title">
    <header class="analysis-header">
      <div class="analysis-heading">
        <span class="analysis-icon"><AppIcon name="spark" /></span>
        <div>
          <h3 id="competitor-ai-title">AI 分析</h3>
          <p>从当前对比发现自家优势、可补强的地方和待核实资料。</p>
        </div>
      </div>
      <button type="button" :disabled="pending" @click="analyze">
        {{ pending ? '正在分析…' : example ? '查看分析示例' : analysis ? '重新分析' : '生成 AI 分析' }}
      </button>
    </header>

    <label v-if="sourceReportId" class="report-option">
      <input v-model="includeReport" type="checkbox" :disabled="pending" />
      将来源报告内容纳入本次 AI 分析
    </label>
    <p v-if="pending" class="analysis-message" role="status">正在根据本次对比资料归纳差异…</p>
    <p v-else-if="error" class="analysis-message analysis-error" role="alert">{{ error }}</p>
    <p v-else-if="stopped" class="analysis-message" role="status">已停止接收，可重新生成分析。</p>

    <div v-if="summaryDraft" class="analysis-content">
      <strong>{{ pending ? '总览 · 实时预览' : '总览 · 未完成' }}</strong>
      <p class="analysis-summary analysis-preview">{{ summaryDraft }}</p>
    </div>

    <div v-if="analysis" class="analysis-content" aria-live="polite">
      <span v-if="example || demo" class="analysis-demo">{{ example ? '示例分析' : '演示模式' }}</span>
      <p class="analysis-summary">{{ analysis.summary }}</p>

      <div class="analysis-findings">
        <section v-for="group in findingGroups" :key="group.title">
          <h4>{{ group.title }}</h4>
          <ul>
            <li v-for="(finding, index) in group.items" :key="index">
              <strong>{{ finding.title }}</strong>
              <p>{{ finding.detail }}</p>
              <small v-if="evidenceText(finding)">{{ evidenceText(finding) }}</small>
            </li>
          </ul>
        </section>
      </div>

      <section v-if="analysis.caveats.length" class="analysis-caveats">
        <h4>待核实</h4>
        <ul><li v-for="(item, index) in analysis.caveats" :key="index">{{ item }}</li></ul>
      </section>
    </div>
    <button v-if="pending" type="button" class="stop-analysis" @click="stop">停止接收</button>
  </section>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { ApiError } from '@/api/client'
import { readSse } from '@/api/sse'
import AppIcon from '@/components/common/AppIcon.vue'
import {
  competitorRequestError,
  requestCompetitorAnalysis,
  type AnalysisEvidence,
  type AnalysisFinding,
  type AnalysisResponse,
  type ComparisonRequest,
  type CompetitorAnalysis,
} from '@/api/endpoints/competitors'

const props = defineProps<{ comparison: ComparisonRequest; example: boolean; sourceReportId?: string }>()
const analysis = ref<CompetitorAnalysis | null>(null)
const error = ref('')
const pending = ref(false)
const demo = ref(false)
const includeReport = ref(false)
const summaryDraft = ref('')
const stopped = ref(false)
let controller: AbortController | undefined

const exampleAnalysis: CompetitorAnalysis = {
  summary: '自家示例在两款竞品之间定价，可优先突出 316 不锈钢和可拆洗杯盖，并补充通勤使用的实测资料。',
  strengths: [{
    title: '比轻量款少 USD 5.00',
    detail: '在本组示例中，自家报价低于远行轻量保温杯，同时容量略大。',
    evidence: [{ product_index: 0, field: 'quote' }, { product_index: 1, field: 'quote' }, { product_index: 1, field: 'specs' }],
  }],
  opportunities: [{
    title: '解释更高报价带来的差异',
    detail: '森屿户外保温杯容量更大且报价更低。可以用杯盖易清洗、杯身材质和实际通勤场景说明自家定位。',
    evidence: [{ product_index: 0, field: 'selling_points' }, { product_index: 2, field: 'specs' }, { product_index: 2, field: 'quote' }],
  }],
  caveats: ['这里是虚构商品示例。实战对比还需核实站点、规格版本、优惠和采集时间。'],
}

const evidenceLabels: Record<AnalysisEvidence['field'], string> = {
  quote: '报价',
  specs: '核心规格',
  selling_points: '主要卖点',
}

const findingGroups = computed(() => [
  { title: '自家优势', items: analysis.value?.strengths ?? [] },
  { title: '可补强的地方', items: analysis.value?.opportunities ?? [] },
].filter(({ items }) => items.length))

function evidenceText(finding: AnalysisFinding): string {
  if (!Array.isArray(finding.evidence)) return ''
  const products = [props.comparison.own_product, ...props.comparison.competitors]
  return finding.evidence.flatMap((reference) => {
    if (!reference || !Number.isInteger(reference.product_index)) return []
    const { product_index, field } = reference
    const product = products[product_index]
    return product?.[field] && evidenceLabels[field] ? [`${product.name} · ${evidenceLabels[field]}`] : []
  }).join(' / ')
}

function validFindings(items: AnalysisFinding[]): boolean {
  return Array.isArray(items) && items.every((item) =>
    item && typeof item.title === 'string' && typeof item.detail === 'string',
  )
}

function reset(): void {
  controller?.abort()
  controller = undefined
  pending.value = false
  analysis.value = null
  error.value = ''
  demo.value = false
  summaryDraft.value = ''
  stopped.value = false
}

function stop(): void {
  controller?.abort()
  controller = undefined
  pending.value = false
  stopped.value = true
}

async function readAnalysis(
  response: AnalysisResponse | ReadableStream<Uint8Array>,
  request: AbortController,
): Promise<AnalysisResponse> {
  if (!response || !('getReader' in response)) return response
  let final: AnalysisResponse | undefined
  await readSse(response, (type, data) => {
    if (controller !== request) return false
    if (!data || typeof data !== 'object') return
    if (type === 'summary_delta' && 'text' in data && typeof data.text === 'string') {
      summaryDraft.value += data.text
    } else if (type === 'done') {
      final = data as AnalysisResponse
      return false
    } else if (type === 'error' && 'error' in data) {
      const failure = data.error as { code?: string; message?: string } | null
      throw new ApiError(failure?.code || 'ANALYSIS_FAILED', failure?.message || '分析中断，请重试。', undefined, 0)
    }
  })
  if (!final) throw new Error('Incomplete analysis')
  return final
}

async function analyze(): Promise<void> {
  if (pending.value) return
  error.value = ''
  if (props.example) {
    analysis.value = exampleAnalysis
    return
  }

  reset()
  const request = new AbortController()
  controller = request
  pending.value = true
  try {
    const comparison = includeReport.value && props.sourceReportId
      ? { ...props.comparison, report_context: { task_id: props.sourceReportId } }
      : props.comparison
    const pendingResponse = await requestCompetitorAnalysis(comparison, request.signal)
    if (controller !== request) return
    const response = await readAnalysis(pendingResponse, request)
    if (controller !== request) return
    const report = response?.analysis
    if (!report || typeof report.summary !== 'string' || !report.summary.trim()
        || !validFindings(report.strengths) || !validFindings(report.opportunities)
        || !Array.isArray(report.caveats) || !report.caveats.every((item) => typeof item === 'string')) {
      throw new Error('Invalid analysis')
    }
    summaryDraft.value = ''
    analysis.value = report
    demo.value = response.demo === true
  } catch (cause) {
    if (controller === request) error.value = competitorRequestError(cause, 'AI 分析', '可以继续查看对比表，或稍后重试。')
  } finally {
    if (controller === request) {
      controller = undefined
      pending.value = false
    }
  }
}

watch([() => props.comparison, () => props.sourceReportId], () => {
  includeReport.value = false
  reset()
}, { flush: 'sync' })
onUnmounted(reset)
</script>

<style scoped>
.report-option { display: flex; align-items: center; gap: var(--sp-2); min-height: var(--h-control); cursor: pointer; }
.report-option input { margin: 0; accent-color: var(--c-primary); }
.analysis-preview { white-space: pre-wrap; }
.stop-analysis { justify-self: start; }

.analysis-panel {
  display: grid;
  gap: var(--sp-3);
  min-width: 0;
  padding: var(--sp-4);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
}

.analysis-header,
.analysis-heading {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
}

.analysis-header {
  justify-content: space-between;
  flex-wrap: wrap;
}

.analysis-heading { min-width: 0; }

.analysis-icon {
  display: grid;
  flex: none;
  width: 44px;
  height: 44px;
  place-items: center;
  border-radius: var(--r-control);
  background: var(--c-selected);
  color: var(--c-primary);
  font-size: 19px;
}

.analysis-header h3,
.analysis-header p,
.analysis-message,
.analysis-summary {
  margin: 0;
}

.analysis-header h3 { font-size: var(--fs-section); }
.analysis-header p,
.analysis-message { color: var(--c-ink-2); }
.analysis-error { color: var(--c-red); }

.analysis-header button {
  min-height: var(--h-control);
  padding: 0 var(--sp-3);
  border: 1px solid var(--c-primary);
  border-radius: var(--r-control);
  background: var(--c-primary);
  color: var(--c-card);
  font: inherit;
  font-weight: 700;
  cursor: pointer;
}

.analysis-header button:disabled {
  border-color: var(--c-line);
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: default;
}

.analysis-header button:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.analysis-content {
  display: grid;
  justify-items: start;
  gap: var(--sp-3);
  overflow-wrap: anywhere;
}

.analysis-demo {
  padding: 1px var(--sp-2);
  border-radius: 6px;
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
  font-weight: 700;
}

.analysis-findings {
  display: grid;
  width: 100%;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
  gap: var(--sp-3);
}
.analysis-findings section {
  padding: var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-bg);
}

.analysis-panel h4 { margin: 0 0 var(--sp-1); }
.analysis-panel ul { margin: 0; padding-left: var(--sp-4); }
.analysis-panel li + li { margin-top: var(--sp-2); }
.analysis-panel li p { margin: 0; }
.analysis-findings small { color: var(--c-ink-2); }
</style>
