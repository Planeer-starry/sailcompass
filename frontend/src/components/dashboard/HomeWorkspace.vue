<template>
  <section class="home-workspace tool-workbench">
    <header class="launch-block tool-panel" aria-labelledby="workspace-welcome">
      <div class="welcome-copy">
        <component :is="portal ? 'h2' : 'h1'" id="workspace-welcome" class="workspace-welcome-title">{{ welcomeTitle }}</component>
        <p>{{ portal ? (personalized ? '查看你的商品项目和任务进展。' : '从一件商品开始，了解从市场调研到上架核验的流程。') : '选择工具、导入商品资料，或继续现有任务。' }}</p>
      </div>
      <aside v-if="!portal && plan" class="member-strip" aria-label="当前会员">
        <span><AppIcon name="spark" /> {{ plan.name }}</span>
        <RouterLink :to="{ name: 'Plans' }">{{ upgradeAvailable ? '升级会员' : '查看会员权益' }}</RouterLink>
        <small v-if="plan.features?.length">{{ plan.features.slice(0, 2).join(' · ') }}</small>
      </aside>
      <form class="launch-form" @submit.prevent="start">
        <label for="workspace-input" class="visually-hidden">商品名称、商品链接或出海任务</label>
        <textarea id="workspace-input" v-model.trim="entry" rows="2"
          class="field-control" maxlength="2048" placeholder="输入商品名称、商品链接，或描述你想完成的出海任务……"
          :disabled="starting" />
        <div class="launch-actions">
          <button type="button" class="action-button" :aria-expanded="showUpload" aria-controls="workspace-upload" @click="showUpload = !showUpload">
            <AppIcon name="upload" /> 上传商品资料
          </button>
          <button type="button" class="action-button" :aria-expanded="chooseProject" aria-controls="workspace-choose-project"
            @click="chooseProject = !chooseProject"><AppIcon name="box" /> 选择商品项目</button>
          <button type="submit" class="tool-cta" :disabled="!entry || starting">{{ starting ? '正在准备资料…' : '开始 AI 分析' }}</button>
        </div>
        <p class="tool-muted">先核对资料，再启动四段报告分析。</p>
        <p v-if="startError" class="home-error" role="alert">{{ startError }}</p>
      </form>
      <div v-show="showUpload" id="workspace-upload">
        <FileDrop :accept="documentFileTypes + ',' + imageFileTypes" title="拖入商品资料" hint="支持表格、文档和商品资料图片。"
          :disabled="starting" :read="importProduct" />
      </div>
      <div v-show="chooseProject" id="workspace-choose-project" class="project-picker">
        <p v-if="loading" role="status">正在读取项目…</p>
        <p v-else-if="error">读取失败。<button type="button" class="action-button" @click="load">重试</button></p>
        <p v-else-if="!projects.length">暂无已生成的项目，可先创建一份商品分析。</p>
        <RouterLink v-for="task in projects" :key="task.id" class="action-button" :to="projectLink(task.id)">
          {{ task.info.product }}
        </RouterLink>
      </div>
      <nav class="quick-links" aria-label="快捷入口">
        <RouterLink :to="{ name: 'Workbench' }"><AppIcon name="plus" /> {{ onboarding ? '创建第一个商品项目' : '创建商品项目' }}</RouterLink>
        <RouterLink :to="selectionLink">AI 智能选品 <AppIcon name="arrow" /></RouterLink>
        <RouterLink v-if="portal" :to="{ name: 'AiWorkspace' }">进入 AI 工作台 <AppIcon name="arrow" /></RouterLink>
        <RouterLink v-else :to="{ name: 'AiWorkspace', hash: '#home-tasks' }">查看历史任务 <AppIcon name="arrow" /></RouterLink>
      </nav>
    </header>

    <div v-if="portal && !personalized && !activityKnown && !error && !researchError" class="tool-panel" role="status">
      <Skeleton width="100%" height="56px" :count="2" /><span class="visually-hidden">正在读取项目与任务…</span>
    </div>

    <section v-if="!portal" id="home-tools" aria-labelledby="workspace-tools-title" class="workspace-section">
      <header class="tool-head"><h2 id="workspace-tools-title">AI 工具工作台</h2></header>
      <div class="center-grid">
        <article v-for="center in centers" :key="center.title" class="center tool-panel" :data-center="center.id">
          <header class="center-heading">
            <span class="center-icon"><AppIcon :name="center.icon" /></span>
            <div><h3>{{ center.title }}</h3><p>{{ center.description }}</p></div>
          </header>
          <ul>
            <li v-for="item in center.tools" :key="item.title">
              <RouterLink :to="item.to" class="tool-entry">
                <AppIcon :name="item.icon" />
                <span><strong>{{ item.title }}</strong><small>{{ item.description }}</small></span>
                <AppIcon class="entry-arrow" name="arrow" />
              </RouterLink>
            </li>
          </ul>
        </article>
      </div>
    </section>

    <section v-if="!portal || personalized" :id="portal ? undefined : 'home-workspace'" class="workspace-section" aria-labelledby="workspace-projects-title">
      <header class="tool-head collection-head">
        <div><h2 id="workspace-projects-title">{{ portal ? '最近商品项目' : '我的商品项目' }}</h2><p>查看已保存的出海报告和本机草稿。</p></div>
        <RouterLink class="action-button" :to="{ name: 'Workbench' }"><AppIcon name="plus" /> 新建商品项目</RouterLink>
      </header>
      <div v-if="projects.length || drafts.length" class="project-grid">
        <article v-for="task in projects" :key="task.id" class="project-card tool-panel">
          <header>
            <img v-if="projectCovers?.[task.id]" class="project-icon cover" :src="projectCovers[task.id]" alt="" loading="lazy" />
            <span v-else class="project-icon"><AppIcon name="box" /></span>
            <div><h3>{{ task.info.product || '未命名商品' }}</h3><p>{{ [task.info.market, task.info.platform].filter(Boolean).join(' · ') || '市场与平台待补充' }}</p></div>
          </header>
          <div class="project-meta">
            <span class="tool-status" :data-tone="workspaceTaskState(task)[1]">{{ workspaceTaskState(task)[0] }}</span>
            <span v-if="task.demo" class="tool-status" data-tone="warning">演示</span>
            <span>{{ workspaceDate(task.created) }} 创建</span>
          </div>
          <div class="tool-actions">
            <RouterLink class="action-button" :to="projectLink(task.id)">进入项目</RouterLink>
            <RouterLink :to="reportLink(task.id)">{{ task.status === 'done' ? '查看报告' : '查看进度' }}</RouterLink>
          </div>
        </article>
        <article v-for="draft in drafts" :key="draft.id" class="project-card tool-panel">
          <header>
            <span class="project-icon"><AppIcon name="draft" /></span>
            <div><h3>{{ draft.info.product || '未命名草稿' }}</h3><p>{{ [draft.info.market, draft.info.platform].filter(Boolean).join(' · ') || '市场与平台待补充' }}</p></div>
          </header>
          <div class="project-meta"><span class="tool-status" data-tone="neutral">本机草稿</span><span>{{ workspaceDate(draft.updatedAt) }} 编辑</span></div>
          <RouterLink class="action-button" :to="{ name: 'Workbench', query: { draft: draft.id } }">继续填写</RouterLink>
        </article>
      </div>
      <div v-else-if="loading" class="tool-panel"><Skeleton width="100%" height="60px" :count="2" /><span class="visually-hidden" role="status">正在读取商品项目…</span></div>
      <div v-else-if="error" class="tool-empty"><h3>暂时无法读取商品项目</h3><button type="button" class="action-button" @click="load">重试</button></div>
      <div v-else class="tool-empty"><h3>还没有商品项目</h3><p class="tool-muted">填写商品资料后，可保存草稿或生成第一份出海报告。</p></div>
    </section>

    <aside v-if="portal && recommendation" class="tool-panel recommendation" aria-labelledby="home-recommendation-title">
      <span class="center-icon"><AppIcon :name="recommendation.icon" /></span>
      <div><h2 id="home-recommendation-title">{{ recommendation.title }}</h2><p>{{ recommendation.description }}</p></div>
      <RouterLink class="action-button" :to="recommendation.to">{{ recommendation.action }} <AppIcon name="arrow" /></RouterLink>
    </aside>

    <section v-if="!portal || personalized || error || researchError" id="home-tasks" class="workspace-section tool-panel task-panel" aria-labelledby="workspace-task-title">
      <header class="tool-head collection-head">
        <div><h2 id="workspace-task-title">{{ portal ? '任务概览' : '最近任务' }}</h2><p>查看出海报告和市场调研的当前进度。</p></div>
        <div class="tool-actions"><button class="action-button" type="button" :disabled="loading || researchLoading" @click="refreshTasks"><AppIcon name="refresh" /> 刷新</button>
          <RouterLink :to="{ name: 'ProductOverview' }">查看全部报告 <AppIcon name="arrow" /></RouterLink></div>
      </header>
      <p v-if="error || researchError" class="home-error" role="status">暂时无法读取{{ error && researchError ? '最近任务' : error ? '出海报告任务' : '市场调研任务' }}，请刷新重试。</p>
      <p v-if="(loading || researchLoading) && !recentTasks.length" role="status">正在读取任务…</p>
      <div v-for="group in taskGroups" :key="group.title" class="task-group">
        <h3 v-if="group.title">{{ group.title }}</h3>
        <ul v-if="group.tasks.length" class="task-list">
          <li v-for="task in group.tasks" :key="task.key">
            <RouterLink class="task-name" :to="task.to"><AppIcon :name="task.icon" /><span><strong>{{ task.title }}</strong><small>{{ task.tool }}</small></span></RouterLink>
            <small>{{ workspaceDate(task.created) }}</small>
            <span class="tool-status" :data-tone="task.state[1]">{{ task.state[0] }}</span>
            <span class="task-progress">{{ task.progress }}</span>
            <RouterLink :to="task.to">{{ task.action }}</RouterLink>
          </li>
        </ul>
        <p v-else-if="!loading && !researchLoading && !error && !researchError" class="tool-muted">{{ group.empty }}</p>
      </div>
    </section>

    <details v-if="!portal" class="tool-panel secondary-overview" @toggle="overviewOpen = overviewOpen || ($event.target as HTMLDetailsElement).open">
      <summary>运营概览与合规风险</summary>
      <div v-if="overviewOpen"><HomeReportCards /><DashboardOverview /></div>
    </details>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { importCompetitor } from '@/api/endpoints/competitors'
import { getPlans } from '@/api/endpoints/dashboard'
import { documentFileTypes, imageFileTypes } from '@/api/endpoints/fileIntake'
import { listImages } from '@/api/endpoints/images'
import { parseIntent } from '@/api/endpoints/intent'
import { researchHistory, type ResearchJob } from '@/api/endpoints/marketResearch'
import { listTasks, type TaskInfo, type TaskLite } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import DashboardOverview from './DashboardOverview.vue'
import HomeReportCards from './HomeReportCards.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { useReportDraftScope } from '@/composables/useReportDraftScope'
import { readProductAttachment } from '@/data/productAttachment'
import { emptyReportInfo, listReportDrafts, type ReportDraft } from '@/data/reportDrafts'
import { sourceUrl } from '@/data/competitorProducts'
import { reportSection, STAGE_LABELS } from '@/data/reportWorkflow'
import { readProjectImages, workspaceDate, workspaceTaskState } from '@/data/productWorkspace'
import { usePrefillStore } from '@/stores/prefill'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ portal: boolean }>()
const centers = [
  { id: 'market', title: '市场决策中心', icon: 'insight', description: '从候选商品到需求和备货判断。', tools: [
    { title: 'AI 智能选品', icon: 'compass', to: '/sales-forecast?view=opportunities', description: '结合需求、竞争与利润评估机会' },
    { title: '市场调研', icon: 'insight', to: '/sales-forecast?view=opportunities#market-research', description: '联网查找候选商品和可追溯来源' },
    { title: '竞品分析', icon: 'compare', to: '/compare', description: '对照报价、规格和核心卖点' },
    { title: '销量预测', icon: 'forecast', to: '/sales-forecast', description: '查看市场趋势与预测依据' },
    { title: '仓库风险', icon: 'warehouse', to: '/warehouse-risk', description: '评估缺货、积压与补货' },
  ] },
  { id: 'operations', title: '商品运营中心', icon: 'box', description: '把商品资料转成不同市场的上架内容。', tools: [
    { title: '产品分析', icon: 'report', to: '/products', description: '整理规格、卖点与报告' },
    { title: 'Listing 优化', icon: 'edit', to: '/listing', description: '优化标题、五点描述与关键词' },
    { title: '多语言翻译', icon: 'translate', to: '/translate', description: '导入商品材料并核对译文' },
    { title: '品牌运营', icon: 'megaphone', to: '/brand-operations', description: '规划品牌定位和内容排期' },
  ] },
  { id: 'visual', title: '视觉创作中心', icon: 'image', description: '创建适合目标市场的商品图片。', tools: [
    { title: '智能生图', icon: 'image', to: '/image', description: '配置生成参数并管理图集' },
    { title: '商品主图创作', icon: 'image', to: '/image?mode=main', description: '以商品主图模式启动' },
    { title: '商品场景图', icon: 'image', to: '/image?mode=scene', description: '选择真实使用场景' },
    { title: '广告视觉素材', icon: 'megaphone', to: '/image?mode=other', description: '使用其他图种，描述广告用途' },
  ] },
  { id: 'compliance', title: '合规管理中心', icon: 'shield', description: '核验商品风险与证据。', tools: [
    { title: '合规检测', icon: 'shield', to: '/compliance', description: '检查报告并处理红黄风险' },
    { title: '证书核验', icon: 'certificate', to: '/certificates', description: '识别证书、查看官方来源并人工复核' },
  ] },
] as const

const router = useRouter()
const prefill = usePrefillStore()
const session = useSessionStore()
const { scope } = useReportDraftScope()
const selectionLink = { name: 'SalesForecast', query: { view: 'opportunities' } }
const reportLink = (taskId: string) => ({ name: 'Report', params: { taskId } })
const projectLink = (taskId: string) => ({ name: 'ProductProject', params: { taskId } })
const drafts = ref<ReportDraft[]>([])
const { data: tasks, loading, error, load } = useDashboardResource(async signal => {
  const answer = await listTasks(8, signal)
  if (!Array.isArray(answer?.tasks)) throw new Error('Invalid task list')
  return answer.tasks
}, { keepPreviousData: true })
const projects = computed(() => (tasks.value ?? []).slice(0, drafts.value.length ? 3 : 4))
const { data: projectCovers, load: loadProjectCovers } = useDashboardResource<Record<string, string>>(async signal => {
  const owner = session.user?.id
  if (!owner) return {}
  const linked = projects.value.map(({ id }) => ({ id, imageIds: readProjectImages(owner, id) }))
  if (!linked.some(({ imageIds }) => imageIds.length)) return {}
  const { images } = await listImages(60, signal)
  return Object.fromEntries(linked.flatMap(({ id, imageIds }) => {
    const image = images.find(asset => asset.url.startsWith('/api/v1/images/') && imageIds.includes(asset.id))
    return image ? [[id, image.url]] : []
  }))
})
watch(() => JSON.stringify([session.user?.id, ...projects.value.map(task => task.id)]), loadProjectCovers)
const { data: researchJobs, loading: researchLoading, error: researchError, load: loadResearch } = useDashboardResource(async signal => {
  const jobs = await researchHistory(signal)
  if (!Array.isArray(jobs)) throw new Error('Invalid research history')
  return jobs
}, { keepPreviousData: true })
const activityKnown = computed(() => tasks.value !== null && researchJobs.value !== null)
const personalized = computed(() => Boolean(tasks.value?.length || researchJobs.value?.length || drafts.value.length))
const onboarding = computed(() => props.portal && activityKnown.value && !personalized.value)
const welcomeTitle = computed(() => !props.portal ? 'AI 工作台' : personalized.value && session.user?.username
  ? `欢迎回来，${session.user.username}` : '欢迎使用 SailCompass')
const { data: plans, load: loadPlans } = useDashboardResource(getPlans)
const plan = computed(() => plans.value?.plans?.find(value => value.id === plans.value?.current_plan_id))
const upgradeAvailable = computed(() => plans.value?.plans?.some(option => option.id !== plan.value?.id && option.can_request))
const overviewOpen = ref(false)

function progressText(task: TaskLite) {
  const stage = reportSection(task.stage)
  if (task.status === 'done') return '已生成报告'
  if (task.status === 'failed') return '可重试'
  if (stage) return STAGE_LABELS[stage]
  if (task.progress === 0) return '尚未开始'
  return '阶段待更新'
}

const researchStates: Record<ResearchJob['status'], readonly [string, string]> = {
  queued: ['等待执行', 'neutral'], running: ['执行中', 'info'], completed: ['已完成', 'success'],
  partial: ['部分完成', 'warning'], failed: ['执行失败', 'danger'], cancelled: ['已取消', 'neutral'],
}
const researchStages: Record<string, string> = {
  connect: '检查数据源', search: '查询数据源', extract: '整理商品资料',
  competitors: '整理竞品', demand: '核对需求观测', advice: '生成选品建议',
}
const recentTasks = computed(() => [
  ...(tasks.value ?? []).map(task => ({
    key: 'report-' + task.id, icon: 'report' as const, tool: '出海报告', title: task.info.product || '未命名报告',
    created: task.created, state: workspaceTaskState(task), progress: progressText(task), to: reportLink(task.id),
    action: task.status === 'failed' ? '查看失败与重试' : '查看详情',
    pending: ['pending', 'queued', 'running', 'failed'].includes(task.status), finished: task.status === 'done',
  })),
  ...(researchJobs.value ?? []).map(job => ({
    key: 'research-' + job.id, icon: 'insight' as const, tool: '市场调研',
    title: job.query.query || job.query.category || `${job.query.market}市场调研`,
    created: Date.parse(job.created_at), state: researchStates[job.status] ?? ['状态待更新', 'neutral'],
    progress: job.report ? '已生成调研结果' : researchStages[job.steps.at(-1)?.stage ?? ''] || '阶段待更新',
    to: { name: 'SalesForecast', query: { view: 'opportunities', research: job.id }, hash: '#market-research' },
    action: job.status === 'failed' ? '查看失败与重试' : '查看详情',
    pending: ['queued', 'running', 'failed', 'partial'].includes(job.status), finished: job.status === 'completed',
  })),
].sort((left, right) => (right.created < 1e12 ? right.created * 1000 : right.created) - (left.created < 1e12 ? left.created * 1000 : left.created)))
const taskGroups = computed(() => props.portal ? [
  { title: '待处理任务', tasks: recentTasks.value.filter(task => task.pending).slice(0, 4), empty: '当前没有待处理的报告或调研任务。' },
  { title: '最近完成的 AI 任务', tasks: recentTasks.value.filter(task => task.finished).slice(0, 4), empty: '暂无已完成的报告或调研任务。' },
] : [{ title: '', tasks: recentTasks.value.slice(0, 8), empty: '启动报告或市场调研后，任务进度会显示在这里。' }])

const recommendation = computed(() => {
  const pending = recentTasks.value.find(task => task.pending)
  if (pending) return { icon: 'report' as const, title: '继续最近任务', description: `${pending.title} · ${pending.state[0]}`, action: pending.action, to: pending.to }
  const completed = tasks.value?.find(task => task.status === 'done')
  if (completed) return { icon: 'image' as const, title: '为商品准备视觉素材', description: `把「${completed.info.product || '最近报告'}」的资料带入智能生图。`,
    action: '打开智能生图', to: { name: 'ImageStudio', query: { report: completed.id, project: '1' } } }
  const draft = drafts.value[0]
  if (draft) return { icon: 'draft' as const, title: '继续填写商品草稿', description: draft.info.product || '未命名草稿',
    action: '打开草稿', to: { name: 'Workbench', query: { draft: draft.id } } }
  const research = recentTasks.value.find(task => task.finished)
  if (research) return { icon: 'insight' as const, title: '回看最近调研', description: research.title, action: '打开调研', to: research.to }
  return null
})

const entry = ref('')
const starting = ref(false)
const startError = ref('')
const showUpload = ref(false)
const chooseProject = ref(false)
let request: AbortController | undefined

async function openWorkbench(fields: Partial<TaskInfo>) {
  if (!fields.product?.trim()) throw new Error('未读取到商品名称，请补充商品名或在报告工作台手动填写。')
  prefill.set({
    ...emptyReportInfo(), ...fields,
    product: fields.product.trim().slice(0, 120),
    selling_points: fields.selling_points?.slice(0, 500) || '',
    params: fields.params?.slice(0, 500) || '',
  }, false)
  if (await router.push({ name: 'Workbench' })) {
    prefill.clear()
    throw new Error('报告工作台暂未打开，请重试。')
  }
}

async function start() {
  const value = entry.value.trim()
  if (!value || starting.value) return
  const controller = new AbortController()
  request = controller
  startError.value = ''
  starting.value = true
  try {
    let fields: Partial<TaskInfo>
    if (/^https?:\/\//iu.test(value)) {
      const url = sourceUrl(value)
      if (!url) throw new Error('请输入可访问的公开商品链接。')
      const result = await importCompetitor(url, controller.signal)
      if (result.demo) throw new Error('当前链接识别只返回演示资料，请输入商品名称或上传商品资料。')
      fields = { product: result.product?.name ?? '', params: result.product?.specs ?? '', selling_points: result.product?.selling_points ?? '' }
    } else if (/^\S+\.[a-z]{2,}(?:\/|\?|$)/i.test(value)) {
      throw new Error('请粘贴以 https:// 或 http:// 开头的完整商品链接。')
    } else if (value.length > 30 || /(?:帮我|请帮|我想|分析|生成|市场|适合|上架|文案|[。！？?])/u.test(value)) {
      if (Array.from(value).length > 200) throw new Error('任务描述请控制在 200 字以内，详细资料可上传。')
      const result = await parseIntent(value, controller.signal)
      const { product, params, selling_points, category, market, platform, languages } = result
      fields = { product, params, selling_points, category, market, platform, languages }
    } else {
      fields = { product: value }
    }
    if (!controller.signal.aborted) await openWorkbench(fields)
  } catch (cause) {
    if (!controller.signal.aborted) startError.value = cause instanceof Error && cause.message
      ? cause.message : '暂时无法准备资料，请重试。'
  } finally {
    if (request === controller) {
      starting.value = false
      request = undefined
    }
  }
}

async function importProduct(file: File, signal: AbortSignal) {
  const fields = await readProductAttachment(file, signal)
  if (!signal.aborted) await openWorkbench(fields)
}

let refresh: number | undefined
function refreshTasks() {
  void load()
  void loadResearch()
}
function syncDrafts() {
  try { drafts.value = scope.value ? listReportDrafts(scope.value).slice(0, 1) : [] } catch { drafts.value = [] }
}
onMounted(() => {
  syncDrafts()
  refreshTasks()
  if (!props.portal) void loadPlans()
  refresh = window.setInterval(() => {
    if (document.hidden) return
    if (!loading.value && tasks.value?.some(({ status }) => ['pending', 'queued', 'running'].includes(status))) void load()
    if (!researchLoading.value && researchJobs.value?.some(({ status }) => status === 'queued' || status === 'running')) void loadResearch()
  }, 8_000)
})
onBeforeUnmount(() => {
  window.clearInterval(refresh)
  request?.abort()
})
</script>

<style scoped src="../../views/toolWorkbench.css"></style>
<style scoped>
.home-workspace { gap: 26px; }
.launch-block { display: grid; align-items: start; grid-template-columns: minmax(0,1fr) auto; gap: 14px 24px; padding: clamp(18px, 3vw, 36px); border-top: 3px solid var(--tool-primary); }
.launch-block > :not(.welcome-copy, .member-strip) { grid-column: 1 / -1; }
h1, h2, h3, p, ul { margin: 0; overflow-wrap: anywhere; }
.workspace-welcome-title { font-size: clamp(1.65rem, 3vw, 2.5rem); line-height: 1.18; letter-spacing: -.035em; }
h2 { font-size: clamp(1.2rem, 2.5vw, 1.5rem); }
h3 { font-size: 1.04rem; }
.welcome-copy p { margin-top: 8px; color: var(--c-ink-2); }
.member-strip { display: grid; min-width: min(100%, 164px); gap: 4px 12px; grid-template-columns: auto auto; align-items: center; padding: 10px 12px; border-radius: 10px; background: var(--tool-bg); border: 1px solid var(--tool-line); }
.member-strip span { display: inline-flex; align-items: center; gap: 5px; font-weight: 700; }
.member-strip small { grid-column: 1 / -1; color: var(--c-ink-2); }
.member-strip a, .tool-actions a, .quick-links a, .task-list a { color: var(--tool-blue); font-weight: 650; }
.launch-form { display: grid; gap: 10px; padding: 12px; border: 1px solid #cde2ef; border-radius: 12px; background: var(--tool-bg); }
.launch-form textarea { display: block; width: 100%; resize: vertical; min-height: 68px; background: #fff; }
.launch-actions, .project-picker, .quick-links { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; min-width: 0; }
.launch-actions .tool-cta { margin-inline-start: auto; }
.quick-links { gap: 6px 18px; }
.quick-links a { display: inline-flex; align-items: center; gap: 5px; min-height: 40px; }
.home-error { color: var(--tool-danger); }
.workspace-section { display: grid; gap: 12px; min-width: 0; scroll-margin-top: 80px; }
.recommendation p { color: var(--c-ink-2); }
.recommendation { display: grid; grid-template-columns: auto minmax(0,1fr) auto; gap: 12px; align-items: center; border-inline-start: 3px solid var(--tool-primary); }
.recommendation h2 { font-size: 1.1rem; }
.task-group { display: grid; gap: 8px; }
.center-grid { display: grid; gap: 14px; align-items: stretch; grid-template-columns: repeat(2, minmax(0,1fr)); }
.home-workspace .center { padding: 0; overflow: hidden; }
.center-heading { display: flex; gap: 12px; align-items: center; padding: 15px 16px; border-bottom: 1px solid var(--tool-line); background: #f7fbfd; }
.center-heading p, .project-card p { margin-top: 3px; color: var(--c-ink-2); font-size: .86rem; }
.center ul { list-style: none; padding: 5px 8px 8px; }
[data-center="visual"] ul { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 6px; }
[data-center="visual"] li:first-child { grid-column: 1 / -1; }
[data-center="visual"] li:not(:first-child) .tool-entry { display: flex; height: 100%; flex-wrap: wrap; align-content: start; align-items: center; gap: 5px; padding: 8px; background: var(--tool-bg); }
[data-center="visual"] li:not(:first-child) .tool-entry:hover { background: var(--tool-selected); }
[data-center="visual"] li:not(:first-child) .entry-arrow { display: none; }
[data-center="visual"] li:not(:first-child) .tool-entry small { margin-top: 3px; }
.center-icon, .project-icon { flex: none; display: grid; place-items: center; width: 39px; height: 39px; border-radius: 10px; color: var(--tool-blue); background: var(--tool-selected); font-size: 19px; }
[data-center="visual"] .center-icon { color: #3f5e93; background: #ecf1fa; }
[data-center="compliance"] .center-icon { color: #246f65; background: #e7f4ef; }
.tool-entry { display: grid; align-items: center; gap: 9px; grid-template-columns: auto minmax(0,1fr) auto; min-height: 50px; padding: 6px 9px; color: var(--tool-ink); border: 1px solid transparent; border-radius: 9px; text-decoration: none; }
.tool-entry > .app-icon { color: var(--tool-blue); }
.tool-entry strong, .tool-entry small { display: block; }
.tool-entry small { color: var(--c-ink-2); font-size: .8rem; }
.tool-entry:hover { background: var(--tool-selected); border-color: var(--tool-line); }
.tool-entry:hover .entry-arrow { transform: translateX(2px); }
.tool-entry, .entry-arrow { transition: background .17s ease, transform .17s ease; }
.collection-head { align-items: end; }
.project-grid { display: grid; gap: 12px; grid-template-columns: repeat(4,minmax(0,1fr)); }
.project-card { display: grid; gap: 10px; align-content: start; }
.project-card header { display: flex; gap: 8px; align-items: start; }
.project-icon.cover { display: block; object-fit: cover; }
.project-card .action-button { justify-self: start; }
.project-meta { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; color: var(--c-ink-2); font-size: .8rem; }
.task-list { display: grid; list-style: none; padding: 0; }
.task-list li { display: grid; grid-template-columns: minmax(0,1.2fr) minmax(96px,.7fr) minmax(84px,.45fr) minmax(92px,.6fr) auto; align-items: center; gap: 9px; border-top: 1px solid var(--tool-line); padding: 10px 0; }
.task-name { display: flex; align-items: center; gap: 7px; }
.task-name strong { min-width: 0; overflow-wrap: anywhere; }
.task-name small { display: block; }
.task-progress, .task-list small { color: var(--c-ink-2); }
.secondary-overview summary { cursor: pointer; font-weight: 680; }
.secondary-overview > div { display: grid; gap: 12px; margin-top: 12px; }
@media (max-width: 1200px) { .project-grid { grid-template-columns: repeat(2,minmax(0,1fr)); } }
@media (max-width: 760px) {
  .home-workspace { gap: 20px; }
  .launch-block, .center-grid { grid-template-columns: minmax(0,1fr); }
  .recommendation { grid-template-columns: auto minmax(0,1fr); }
  .recommendation .action-button { grid-column: 2; justify-self: start; }
  .member-strip { justify-self: start; }
  .task-list li { grid-template-columns: minmax(0,1fr) auto; }
  .task-name { grid-column: 1 / -1; }
}
@media (max-width: 450px) {
  .launch-block { padding: 15px; }
  .project-grid { grid-template-columns: minmax(0,1fr); }
  [data-center="visual"] ul { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .launch-actions .tool-cta { flex: 1 1 100%; margin-inline-start: 0; }
  .launch-actions .action-button { flex: 1 1 auto; }
}
@media (prefers-reduced-motion: reduce) {
  .tool-entry, .entry-arrow { transition: none; }
  .tool-entry:hover .entry-arrow { transform: none; }
}
</style>

