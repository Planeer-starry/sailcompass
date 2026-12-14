<script setup lang="ts">
/** 报告导出中心：full / remediation / review 三类报告 + PDF / Markdown + 报告历史 + 下载。 */
import { ref, watch, onMounted } from 'vue'
import { ApiError } from '@/api/client'
import {
  downloadReport,
  generateReport,
  listReports,
  type ReportItem,
} from '@/api/endpoints/complianceWorkflow'
import { errorText, formatDateTime, saveBlob, shortId } from '@/utils/complianceFormatter'

const props = defineProps<{ taskId: string }>()

const CARDS = [
  {
    type: 'full' as const, label: '完整合规审查报告', tone: 'info',
    desc: '覆盖四 Agent 复核、全部风险、证据与整改复核记录；允许包含未解决风险，并在报告中明确标注未通过原因。',
  },
  {
    type: 'remediation' as const, label: '风险整改报告', tone: 'accent',
    desc: '聚焦风险整改措施、证据附件与完成情况，便于跟踪整改进度。',
  },
  {
    type: 'review' as const, label: '合规复核报告', tone: 'good',
    desc: '仅在风险全部完成复核后标记「通过」；存在未解决风险时会被阻止并列出原因（blocked 不会显示成通过）。',
  },
]

const formats = ref<Record<string, 'pdf' | 'markdown'>>({ full: 'pdf', remediation: 'pdf', review: 'pdf' })
const reports = ref<ReportItem[]>([])
const loading = ref(false)
const listError = ref('')
const generating = ref<string | null>(null)
const error = ref('')
const notice = ref('')
const lastResult = ref<ReportItem | null>(null)
const downloading = ref<string | null>(null)
let controller: AbortController | undefined

function apiMessage(cause: unknown, fallback: string): string {
  if (cause instanceof ApiError) {
    if (cause.status === 401) return '登录已失效，请重新登录后再试。'
    if (cause.status === 403) return '当前账号无权生成/下载该报告。'
    if (cause.status === 404) return '任务或报告不存在，或无权访问。'
    if (cause.status === 400) return cause.message || '参数错误'
    if (cause.status === 409) return '任务正在执行中，请稍后再试。'
    if (cause.status === 503) return '模型暂不可用，请稍后再试。'
    return cause.message || fallback
  }
  return errorText(cause, fallback)
}

async function load(): Promise<void> {
  controller?.abort()
  const request = controller = new AbortController()
  loading.value = true
  listError.value = ''
  try {
    const res = await listReports(props.taskId, '', request.signal)
    if (request.signal.aborted) return
    reports.value = res.items || []
  } catch (cause) {
    if (!request.signal.aborted) listError.value = apiMessage(cause, '报告列表加载失败')
  } finally {
    if (controller === request) loading.value = false
  }
}

async function generate(type: 'full' | 'remediation' | 'review'): Promise<void> {
  if (generating.value) return
  generating.value = type
  error.value = ''
  notice.value = ''
  lastResult.value = null
  try {
    const result = await generateReport(props.taskId, type, formats.value[type] || 'pdf')
    lastResult.value = result
    notice.value = result.report_status === 'passed'
      ? '报告已生成并通过审查门槛。'
      : '报告已生成，但存在未解决风险：报告状态为「未通过（blocked）」，请查看阻止原因。'
    await load()
  } catch (cause) {
    error.value = apiMessage(cause, '报告生成失败')
  } finally {
    generating.value = null
  }
}

async function download(item: ReportItem): Promise<void> {
  if (downloading.value) return
  downloading.value = item.report_id
  error.value = ''
  try {
    const { blob, filename } = await downloadReport(item.report_id)
    saveBlob(blob, filename || `${item.report_id}.${item.report_type === 'full' ? 'pdf' : 'bin'}`)
    notice.value = `报告 ${shortId(item.report_id, 12)} 已开始下载。`
  } catch (cause) {
    error.value = apiMessage(cause, '报告下载失败')
  } finally {
    downloading.value = null
  }
}

function typeLabel(type: string): string {
  return CARDS.find((card) => card.type === type)?.label || type
}
function statusLabel(status: string): string {
  return status === 'passed' ? '审查通过' : status === 'blocked' ? '未通过（blocked）' : status
}
function statusTone(status: string): string {
  return status === 'passed' ? 'good' : status === 'blocked' ? 'danger' : 'muted'
}

watch(() => props.taskId, () => { lastResult.value = null; notice.value = ''; error.value = ''; void load() })
onMounted(() => { void load() })
</script>

<template>
  <section id="cw-reports" class="cw-card cw-reports" aria-label="报告导出中心">
    <header class="cw-card-head">
      <div>
        <h3>报告导出中心</h3>
        <p>三类合规报告 · PDF / Markdown · 生成结果与阻止原因来自后端 report_status / blocked_reasons</p>
      </div>
      <button type="button" class="cw-btn cw-btn--ghost" :disabled="loading" @click="load">{{ loading ? '正在刷新…' : '刷新报告列表' }}</button>
    </header>

    <p v-if="notice" class="cw-inline-success" role="status">{{ notice }}</p>
    <p v-if="error" class="cw-inline-error" role="alert">{{ error }}</p>

    <div class="cw-report-cards">
      <article v-for="card in CARDS" :key="card.type" class="cw-report-card" :data-type="card.type">
        <header>
          <h4>{{ card.label }}</h4>
          <span class="cw-badge" :data-tone="card.tone">report_type={{ card.type }}</span>
        </header>
        <p class="cw-report-desc">{{ card.desc }}</p>
        <div class="cw-report-formats" role="radiogroup" :aria-label="`${card.label}格式`">
          <label class="cw-check"><input v-model="formats[card.type]" type="radio" value="pdf" /> PDF</label>
          <label class="cw-check"><input v-model="formats[card.type]" type="radio" value="markdown" /> Markdown</label>
        </div>
        <button type="button" class="cw-btn cw-btn--primary" :disabled="generating !== null" @click="generate(card.type)">
          {{ generating === card.type ? '正在生成报告…' : `生成${card.label}` }}
        </button>
      </article>
    </div>

    <div v-if="lastResult" class="cw-report-result" role="status">
      <div class="cw-report-result-head">
        <strong>本次生成</strong>
        <span class="cw-badge" :data-tone="statusTone(lastResult.report_status)">{{ statusLabel(lastResult.report_status) }}</span>
        <span class="cw-badge" data-tone="muted">{{ typeLabel(lastResult.report_type) }}</span>
      </div>
      <dl class="cw-report-meta">
        <div><dt>报告编号</dt><dd>{{ lastResult.report_id }}</dd></div>
        <div><dt>报告类型</dt><dd>{{ lastResult.report_type }} · 第 {{ lastResult.report_version }} 版</dd></div>
        <div><dt>生成时间</dt><dd>{{ formatDateTime(lastResult.generated_at) }}</dd></div>
        <div><dt>报告状态</dt><dd><span class="cw-badge" :data-tone="statusTone(lastResult.report_status)">{{ statusLabel(lastResult.report_status) }}</span></dd></div>
      </dl>
      <div v-if="lastResult.blocked_reasons?.length" class="cw-blocked-reasons" role="alert">
        <strong>阻止原因（{{ lastResult.report_status === 'blocked' ? '未通过' : '提示' }}）</strong>
        <ul><li v-for="(reason, index) in lastResult.blocked_reasons" :key="index">{{ reason }}</li></ul>
      </div>
      <button type="button" class="cw-btn cw-btn--primary" :disabled="downloading === lastResult.report_id" @click="download(lastResult)">
        {{ downloading === lastResult.report_id ? '正在下载…' : '下载本次报告' }}
      </button>
    </div>

    <div class="cw-report-history">
      <h4>报告历史 <small>{{ reports.length }} 份</small></h4>
      <p v-if="loading && !reports.length" class="cw-state" role="status">正在读取报告历史…</p>
      <div v-else-if="listError" class="cw-state cw-state--error" role="alert">
        <span>{{ listError }}</span>
        <button type="button" class="cw-btn cw-btn--ghost" @click="load">重试</button>
      </div>
      <p v-else-if="!reports.length" class="cw-state cw-state--empty"><strong>暂无报告</strong><span>从上方三张卡片中选择报告类型并生成。</span></p>
      <ul v-else class="cw-report-list">
        <li v-for="item in reports" :key="item.report_id">
          <div class="cw-report-list-main">
            <strong>{{ typeLabel(item.report_type) }}</strong>
            <span class="cw-badge" :data-tone="statusTone(item.report_status)">{{ statusLabel(item.report_status) }}</span>
            <span class="cw-muted">第 {{ item.report_version }} 版 · {{ formatDateTime(item.generated_at) }}</span>
          </div>
          <p class="cw-muted">报告编号：{{ item.report_id }}</p>
          <p v-if="item.blocked_reasons?.length" class="cw-muted">阻止原因：{{ item.blocked_reasons.join('；') }}</p>
          <button type="button" class="cw-btn cw-btn--ghost cw-btn--sm" :disabled="downloading === item.report_id" @click="download(item)">
            {{ downloading === item.report_id ? '正在下载…' : '下载报告' }}
          </button>
        </li>
      </ul>
    </div>
  </section>
</template>
