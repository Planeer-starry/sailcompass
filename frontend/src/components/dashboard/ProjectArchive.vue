<template>
  <section class="archive tool-panel">
    <div v-if="tab === 'market'" class="section">
      <header><h2>市场洞察</h2><RouterLink :to="section('insight')">打开报告章节</RouterLink></header>
      <details v-if="project.sections.insight"><summary>查看报告中的市场分析 · {{ project.demo ? '演示内容' : 'AI 分析' }}</summary>
        <MarkdownView :content="project.sections.insight" compact /></details>
      <header><h3>市场调研记录</h3><RouterLink to="/sales-forecast?view=opportunities#market-research">发起联网调研</RouterLink></header>
      <p>只关联你选中的调研报告。候选商品样本不代表真实成交量。</p>
      <p v-if="jobs.error.value" role="alert">调研列表读取失败。<button class="action-button" @click="jobs.load">重试</button></p>
      <form v-else-if="unlinkedJobs.length" @submit.prevent="connect('research')">
        <select v-model="job" class="field-control" required aria-label="选择调研报告">
          <option value="">选择已完成的调研</option>
          <option v-for="item in unlinkedJobs" :key="item.id" :value="item.id">{{ item.report?.keyword }} · {{ item.report?.market }} · {{ item.report?.collected_at }}</option>
        </select>
        <button class="action-button" :disabled="busy || !job">关联调研</button>
      </form>
      <RouterLink v-for="item in files?.research" :key="item.id" :to="{ name: 'SalesForecast', query: { view: 'opportunities', research: item.id }, hash: '#market-research' }">
        {{ item.keyword }} · {{ item.market }} · {{ item.count }} 件候选商品 · {{ item.collected_at }}
      </RouterLink>
      <header><h3>竞品分析</h3><RouterLink :to="tool('CompetitorCompare')">带入商品对比</RouterLink></header>
      <p v-if="!files?.comparisons?.length">还没有关联的对比摘要。</p>
      <article v-for="item in files?.comparisons" :key="item.created">
        <strong>{{ item.names.join('、') }} · {{ item.demo ? '演示内容' : 'AI 分析' }}</strong>
        <p>{{ item.summary }}</p>
        <small>保存于 {{ workspaceDate(item.created) }} · {{ item.sources.length ? '用户提供的商品链接' : '未提供来源链接' }}</small>
        <a v-for="(url, i) in item.sources" :key="i" :href="url" target="_blank" rel="noopener noreferrer"> 竞品来源 {{ i + 1 }}</a>
      </article>
      <header><h3>销量预测</h3><RouterLink :to="{ name: 'SalesForecast', query: { view: 'sku', report: project.id } }">录入成交数据</RouterLink></header>
      <p v-if="!files?.forecasts?.length">需要至少 14 个连续销售日的成交记录，缺少样本时不做估算。</p>
      <article v-for="item in files?.forecasts" :key="item.created">
        <strong>{{ item.start_on }} 至 {{ item.end_on }} · 估算 {{ item.units_estimate }} 件</strong>
        <p>{{ item.source }} · {{ item.observations }} 个销售日 · {{ item.model }} · 仅供备货参考</p>
      </article>
    </div>
    <div v-else-if="tab === 'listing'" class="section">
      <header><h2>Listing 文案</h2><RouterLink class="action-button" :to="section('listing')">修改与重新审查</RouterLink></header>
      <MarkdownView v-if="project.sections.listing" :content="project.sections.listing" />
      <p v-else>当前报告尚无 Listing 输出。</p>
    </div>
    <div v-else-if="tab === 'brand'" class="section">
      <header><h2>品牌运营方案</h2><RouterLink class="action-button" :to="tool('BrandOperations')">打开品牌运营</RouterLink></header>
      <template v-if="files?.brand">
        <strong>{{ files.brand.brief.brand }} · {{ files.brand.brief.days }} 天 · {{ files.brand.plan.demo ? '演示方案' : '已保存方案' }}{{ files.brand.edited ? ' · 已编辑' : '' }}</strong>
        <details><summary>阅读方案</summary><MarkdownView :content="files.brand.plan.plan_markdown" compact /></details>
      </template>
      <p v-else>在品牌运营中保存方案后，可以在这里查看。</p>
      <h3>运营任务</h3>
      <p>在此记录执行进度，不会自动向平台发布内容。</p>
      <label v-for="op in files?.operations" :key="op.id" class="row">
        <input type="checkbox" :checked="op.status === 'done'" :disabled="busy" @click.prevent="toggle(op)" />
        <span>{{ op.day }} · {{ op.channel }} · {{ op.title }}</span>
        <small>{{ op.status === 'done' ? '已完成' : '待执行' }}</small>
      </label>
    </div>
    <div v-else-if="tab === 'risk'" class="section">
      <header><h2>合规档案</h2><RouterLink class="action-button" :to="section('compliance')">审查与风险处理</RouterLink></header>
      <p v-if="execution.data.value?.review">发布判断 · {{ reviewLabels[execution.data.value.review.overall_status] }}，待处理红黄风险 {{ execution.data.value.review.pending_count }} 项</p>
      <p v-else>当前版本的发布判断待确认。</p>
      <div v-for="row in project.compliance_rows" :key="row.row_key" class="row">
        <strong>{{ row.item }}</strong><span>{{ row.risk_level }} · {{ row.action_status }}</span>
      </div>
      <header><h3>证书与人工复核</h3><RouterLink :to="tool('CertificateVerification')">核验证书</RouterLink></header>
      <p v-if="certs.error.value">证书档案暂时读取失败。<button class="action-button" @click="certs.load">重试</button></p>
      <p v-else-if="certs.data.value && !certs.data.value.lookups.length && !certs.data.value.reviews.length">本项目暂无证书查询和人工复核记录。</p>
      <article v-for="record in certs.data.value?.lookups" :key="record.id">
        <strong>{{ record.number }} · {{ record.demo ? '演示查询' : matchLabels[record.match] }}</strong>
        <p>{{ record.summary }}</p>
      </article>
      <article v-for="record in certs.data.value?.reviews" :key="record.id">
        <strong>{{ record.certificate.number || record.certificate.holder }} · 人工复核 · {{ outcome[record.outcome] }}</strong>
        <p>{{ record.note }}</p>
        <small>{{ certificateExpiry(record.certificate.expires_on) }}</small>
        <a v-if="httpsEvidence(record.source_url)" :href="httpsEvidence(record.source_url)" target="_blank" rel="noopener noreferrer"> 复核依据</a>
      </article>
    </div>
    <div v-else class="section">
      <header><h2>执行记录</h2><RouterLink :to="{ name: 'Report', params: { taskId: project.id } }">查看完整执行证据</RouterLink></header>
      <div v-for="run in execution.data.value?.runs" :key="run.run_id" class="row">
        <strong>{{ STAGE_LABELS[run.section as TaskSection] || run.section }}</strong><span>{{ run.state }} · {{ workspaceDate(run.started_at) }}</span>
      </div>
      <div v-for="(item, i) in activity" :key="i" class="row"><span>{{ item.label }}</span><small>{{ workspaceDate(item.created) }}</small></div>
      <h3>同款商品的其他报告</h3>
      <form v-if="related.length" @submit.prevent="connect('report')">
        <select v-model="report" class="field-control" required aria-label="选择同名商品报告">
          <option value="">选择要关联的报告</option>
          <option v-for="item in related" :key="item.id" :value="item.id">{{ item.info.market }} · {{ item.info.platform }} · {{ workspaceDate(item.created) }}</option>
        </select><button :disabled="busy || !report" class="action-button">关联报告</button>
      </form>
      <p v-else-if="reports.error.value">报告列表暂时不可用。<button class="action-button" @click="reports.load">重试</button></p>
      <p v-else-if="!files?.reports?.length && !reports.loading.value">最近的报告中没有可关联的同名商品。</p>
      <RouterLink v-for="item in files?.reports" :key="item.id" :to="{ name: 'Report', params: { taskId: item.id } }">
        {{ workspaceDate(item.created) }} · {{ workspaceTaskState(item)[0] }}{{ item.demo ? ' · 演示' : '' }}
      </RouterLink>
    </div>
    <p v-if="execution.error.value" role="alert">暂时无法读取执行证据。<button class="action-button" @click="execution.load">重试</button></p>
    <p v-if="notice" role="status">{{ notice }}</p>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { listTasks, type Task, type TaskSection } from '@/api/endpoints/tasks'
import { researchHistory } from '@/api/endpoints/marketResearch'
import { listCertificateHistory } from '@/api/endpoints/certificates'
import { getReportExecution, reviewLabels } from '@/api/endpoints/reportExecution'
import { linkProjectResearch, linkProjectReport, saveProjectOperation, type ProjectFiles, type ProjectOperation } from '@/api/endpoints/projects'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { matchLabels, certificateExpiry, httpsEvidence } from '@/data/certificates'
import { workspaceDate, workspaceTaskState } from '@/data/productWorkspace'
import { STAGE_LABELS } from '@/data/reportWorkflow'
import MarkdownView from '@/components/report/MarkdownView.vue'

const props = defineProps<{ tab: string; project: Task; files: ProjectFiles | null; activity: { label: string; created: number }[] }>()
const emit = defineEmits<{ refresh: [] }>()
const section = (section: string) => ({ name: 'ReportSection', params: { taskId: props.project.id, section } })
const tool = (name: string) => ({ name, query: { report: props.project.id, project: '1' } })
const outcome = { consistent: '已查资料一致', inconsistent: '存在差异', inconclusive: '待核实' }
const jobs = useDashboardResource(researchHistory)
const reports = useDashboardResource(signal => listTasks(100, signal))
const certs = useDashboardResource(signal => listCertificateHistory(props.project.id, signal))
const execution = useDashboardResource(signal => getReportExecution(props.project.id, signal))
const busy = ref(false)
const notice = ref('')
const report = ref('')
const job = ref('')
const unlinkedJobs = computed(() => jobs.data.value?.filter(item => item.report && !props.files?.research?.some(i => i.id === item.id)) ?? [])
const related = computed(() => reports.data.value?.tasks.filter(item => item.id !== props.project.id &&
  item.info.product === props.project.info.product && !props.files?.reports?.some(i => i.id === item.id)) ?? [])
onMounted(() => {
  if (props.tab === 'market') void jobs.load()
  if (props.tab === 'risk') void certs.load()
  if (props.tab === 'activity') void reports.load()
  if (props.tab === 'risk' || props.tab === 'activity') void execution.load()
})
async function persist(fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  notice.value = ''
  try {
    await fn()
    emit('refresh')
    notice.value = '已保存到当前商品项目。'
    job.value = report.value = ''
  } catch { notice.value = '未能保存，请检查项目权限和网络后重试。' }
  finally { busy.value = false }
}
const connect = (type: string) => persist(() => type === 'report'
  ? linkProjectReport(props.project.id, report.value) : linkProjectResearch(props.project.id, job.value))
const toggle = (op: ProjectOperation) => persist(() => saveProjectOperation(props.project.id, {
  id: op.id, title: op.title, day: op.day, channel: op.channel, status: op.status === 'done' ? 'pending' : 'done',
}))
</script>

<style scoped>
.archive, .section { display:grid; gap:16px; min-width:0; grid-template-columns:minmax(0,1fr); overflow-wrap:anywhere; }
.archive :is(h2,h3,p) { margin:0; }
.archive :is(p,small) { color:var(--c-ink-2); }
header, .row, form { display:flex; gap:10px; align-items:center; justify-content:space-between; flex-wrap:wrap; }
header:not(:first-child), .row, article { border-top:1px solid var(--tool-line); padding-top:14px; }
.row span, form select { flex:1; min-width:0; }
.row span:last-child { text-align:end; }
article { display:grid; gap:6px; }
summary { color:var(--tool-blue); font-weight:650; cursor:pointer; padding-block:8px; }
a { color:var(--tool-blue); font-weight:650; }
label.row { cursor:pointer; }
label.row input { width:18px; height:18px; accent-color:var(--tool-blue); }
@media(max-width:540px) { form select { flex:1 1 100%; } }
</style>
