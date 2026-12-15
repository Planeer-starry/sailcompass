<template>
  <section class="home-workspace tool-workbench" :class="{ 'is-portal': portal }" :data-audience="audience">
    <header class="launch-block tool-panel" aria-labelledby="workspace-welcome">
      <div class="welcome-copy">
        <component :is="portal && !personalized ? 'h2' : 'h1'" id="workspace-welcome" class="workspace-welcome-title">{{ welcomeTitle }}</component>
        <p>{{ intro }}</p>
      </div>
      <details v-if="plan" class="member-strip">
        <summary><AppIcon name="spark" /> <span>{{ plan.name }}</span> · 额度与权益 <AppIcon name="chevron" /></summary>
        <small v-if="plan.features?.length">{{ plan.features.slice(0, 2).join(' · ') }}</small>
        <small v-if="overview?.archive">非演示存档 · 已完成报告 {{ overview.archive.reports }} 份 · 生成图 {{ overview.archive.images }} 张</small>
        <small v-if="overview?.membership?.expires_at">{{ overview.membership.status === 'active' ? '有效期至' : '上期到期时间' }} {{ workspaceDate(overview.membership.expires_at) }}</small>
        <small v-if="quotaText" class="member-quota" :data-exhausted="quotaExhausted(quota) || undefined">{{ quotaText.analyses }} · {{ quotaText.images }}</small>
        <small v-if="quotaText" class="member-unlocked">已解锁：{{ unlockedFeatureLabels(quota?.limits).join(' · ') }}</small>
        <RouterLink :to="{ name: 'Plans' }">{{ upgradeAvailable ? '升级会员' : '查看会员权益' }}</RouterLink>
      </details>
      <div class="launch-desk">
        <div class="launch-entry">
          <form class="launch-form" :aria-busy="starting" @submit.prevent="start">
            <label for="workspace-input" class="visually-hidden">商品名称、商品链接或出海任务</label>
            <textarea id="workspace-input" v-model.trim="entry" rows="2"
              class="field-control" maxlength="2048" placeholder="输入商品名、商品链接，或描述任务，例如：为保温杯准备美国站上架文案"
              :aria-describedby="startError ? 'workspace-error' : 'workspace-hint'" :aria-invalid="Boolean(startError)"
              @input="startError = ''" @keydown="onEntryKey"
              :disabled="starting" />
            <div class="launch-actions">
              <button type="button" class="action-button" :aria-expanded="showUpload" aria-controls="workspace-upload" @click="showUpload = !showUpload; chooseProject = false">
                <AppIcon name="upload" /> 上传商品资料
              </button>
              <button type="button" class="action-button" :aria-expanded="chooseProject" aria-controls="workspace-choose-project"
                @click="chooseProject = !chooseProject; showUpload = false"><AppIcon name="box" /> 选择商品项目</button>
              <button type="submit" class="tool-cta" :disabled="!entry || starting">{{ starting ? '正在准备资料…' : '开始 AI 分析' }}</button>
            </div>
            <p id="workspace-hint" class="tool-muted">先核对商品资料，确认后才生成报告。<span class="submit-key">{{ submitShortcut }} 继续</span></p>
            <p v-if="startError" id="workspace-error" class="home-error" role="alert">{{ startError }}</p>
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
              {{ task.info.product || '未命名商品' }}
            </RouterLink>
          </div>
          <nav class="quick-links" aria-label="快捷入口">
            <RouterLink :to="{ name: 'Workbench' }"><AppIcon name="plus" /> {{ onboarding ? '创建第一个商品项目' : '创建商品项目' }}</RouterLink>
            <RouterLink :to="selectionLink">AI 智能选品 <AppIcon name="arrow" /></RouterLink>
            <RouterLink v-if="portal" :to="{ name: 'AiWorkspace' }">进入 AI 工作台 <AppIcon name="arrow" /></RouterLink>
            <template v-else>
              <RouterLink :to="{ name: 'AiWorkspace', hash: '#home-workspace' }">我的项目 <AppIcon name="arrow" /></RouterLink>
              <RouterLink :to="{ name: 'AiWorkspace', hash: '#home-tasks' }">查看历史任务 <AppIcon name="arrow" /></RouterLink>
            </template>
          </nav>
        </div>
        <aside v-if="!portal || personalized" class="next-step" aria-label="下一步">
          <template v-if="resumeTask">
            <div class="step-kicker"><AppIcon :name="resumeTask.icon" /> {{ resumeTask.pending ? '继续处理' : '最近完成' }} · {{ resumeTask.tool }}</div>
            <strong class="next-name">{{ resumeTask.title }}</strong>
            <p>{{ resumeTask.state[0] }} · {{ resumeTask.progress }}<span v-if="resumeTask.demo"> · 演示数据</span></p>
            <RouterLink :to="resumeTask.to">{{ resumeTask.pending ? '打开待处理任务' : '查看任务结果' }} <AppIcon name="arrow" /></RouterLink>
          </template>
          <template v-else-if="drafts.length">
            <div class="step-kicker"><AppIcon name="draft" /> 本机草稿</div>
            <strong class="next-name">{{ drafts[0].info.product || '未命名草稿' }}</strong>
            <p>上次编辑：{{ workspaceDate(drafts[0].updatedAt) }}</p>
            <RouterLink :to="{ name: 'Workbench', query: { draft: drafts[0].id } }">继续填写 <AppIcon name="arrow" /></RouterLink>
          </template>
          <template v-else-if="loading || researchLoading">
            <p role="status">正在读取最近任务…</p>
          </template>
          <template v-else-if="error || researchError">
            <h2>任务读取失败</h2>
            <p>仍可以手动填写商品资料。</p>
            <button type="button" @click="refreshTasks"><AppIcon name="refresh" /> 重新读取</button>
          </template>
          <template v-else>
            <div class="step-kicker"><AppIcon name="box" /> 上手示例</div>
            <h2>{{ reportExample.product }}</h2>
            <p>{{ reportExample.platform }} · {{ reportExample.market }}站</p>
            <RouterLink :to="{ name: 'Workbench', query: { example: '1' } }">用示例填写 <AppIcon name="arrow" /></RouterLink>
          </template>
        </aside>
      </div>
    </header>

    <div v-if="portal && !personalized && !activityKnown && !error && !researchError" class="tool-panel" role="status">
      <Skeleton width="100%" height="56px" :count="2" /><span class="visually-hidden">正在读取项目与任务…</span>
    </div>

    <section v-if="onboarding" class="first-steps tool-panel" aria-label="三步开始">
      <ol><li>创建商品项目</li><li>分析商品和目标市场</li><li>生成 Listing 与商品图片</li></ol>
      <nav aria-label="认识四大工具中心">
        <RouterLink v-for="center in centers" :key="center.id" :to="{ name: 'AiWorkspace', query: { center: center.id }, hash: '#home-tools' }">
          <AppIcon :name="center.icon" /> {{ center.title }}
        </RouterLink>
      </nav>
    </section>
    <section v-if="portal && tips.length" class="daily tool-panel">
      <h2>今日出海建议</h2>
      <RouterLink v-for="tip in tips" :key="tip.key" :to="tip.to"><span>{{ tip.product }} · {{ tip.text }}</span><strong>{{ tip.action }} <AppIcon name="arrow" /></strong></RouterLink>
    </section>
    <section v-if="!portal" id="home-tools" aria-labelledby="workspace-tools-title" class="workspace-section">
      <header class="tool-head tools-head">
        <h2 id="workspace-tools-title">按任务找工具</h2>
        <div class="center-filters" role="group" aria-label="筛选工具中心">
          <button type="button" :aria-pressed="!activeCenter" aria-controls="center-list" @click="activeCenter = ''">全部</button>
          <button v-for="center in centers" :key="center.id" type="button" :aria-pressed="activeCenter === center.id"
            aria-controls="center-list" @click="activeCenter = center.id">{{ center.title.replace(/中心$/, '') }}</button>
        </div>
      </header>
      <div id="center-list" class="center-grid" :class="{ 'is-filtered': activeCenter }">
        <article v-for="center in shownCenters" :key="center.title" class="center tool-panel" :data-center="center.id">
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
          <p v-if="center.id === 'compliance'" class="review-tip"><AppIcon name="shield" /> 修改报告后需重新核验。待处理的红黄风险会阻止导出。</p>
          <RouterLink v-if="center.id === 'compliance' && projects[0]" class="tool-entry" :to="projectTab(projects[0].id, 'risk')">
            <AppIcon name="report" /><span><strong>风险档案</strong><small>{{ projects[0].info.product }} · 最近项目</small></span><AppIcon name="arrow" />
          </RouterLink>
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
            <img v-if="stats.get(task.id)?.cover || projectCovers?.[task.id]" class="project-icon cover" :src="stats.get(task.id)?.cover || projectCovers?.[task.id]" alt="" loading="lazy" />
            <span v-else class="project-icon"><AppIcon name="box" /></span>
            <div><h3>{{ task.info.product || '未命名商品' }}</h3><p>{{ [task.info.market, task.info.platform].filter(Boolean).join(' · ') || '市场与平台待补充' }}</p></div>
          </header>
          <div class="project-meta">
            <span class="tool-status" :data-tone="workspaceTaskState(task)[1]">{{ workspaceTaskState(task)[0] }}</span>
            <span v-if="stats.get(task.id)">{{ stats.get(task.id)?.completed }} / 4 段已有输出</span>
            <RouterLink v-if="stats.get(task.id)?.pending" class="tool-status" data-tone="warning" :to="projectTab(task.id, 'risk')">{{ stats.get(task.id)?.pending }} 项风险待处理</RouterLink>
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

    <aside v-if="portal && recommendation && !tips.length && !resumeTask?.pending" class="tool-panel recommendation" aria-labelledby="home-recommendation-title">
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
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { projectOverview } from '@/api/endpoints/projects'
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
import { quotaExhausted, quotaSummary, unlockedFeatureLabels } from '@/data/planQuota'
import { emptyReportInfo, listReportDrafts, type ReportDraft } from '@/data/reportDrafts'
import { sourceUrl } from '@/data/competitorProducts'
import { reportExample } from '@/data/reportExample'
import { reportSection, STAGE_LABELS } from '@/data/reportWorkflow'
import { readProjectImages, workspaceDate, workspaceTaskState } from '@/data/productWorkspace'
import { usePrefillStore } from '@/stores/prefill'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ portal: boolean }>()
const emit = defineEmits<{ audience: [returning: boolean] }>()
const centers = [
  { id: 'market', title: '市场决策中心', icon: 'insight', description: '判断需求和备货量', tools: [
    { title: 'AI 智能选品', icon: 'compass', to: '/sales-forecast?view=opportunities', description: '对比需求、竞争与利润' },
    { title: '市场调研', icon: 'insight', to: '/sales-forecast?view=opportunities#market-research', description: '查找候选商品和来源' },
    { title: '竞品分析', icon: 'compare', to: '/compare', description: '比较报价、规格和卖点' },
    { title: '销量预测', icon: 'forecast', to: '/sales-forecast?view=sku', description: '根据连续日成交量估算销量' },
    { title: '仓库风险', icon: 'warehouse', to: '/warehouse-risk', description: '评估缺货、积压与补货' },
  ] },
  { id: 'operations', title: '商品运营中心', icon: 'box', description: '准备多市场上架内容', tools: [
    { title: '产品分析', icon: 'report', to: '/products', description: '整理规格、卖点与报告' },
    { title: 'Listing 优化', icon: 'edit', to: '/listing', description: '优化标题、五点和关键词' },
    { title: '多语言翻译', icon: 'translate', to: '/translate', description: '对照商品原文校对译文' },
    { title: '品牌运营', icon: 'megaphone', to: '/brand-operations', description: '规划品牌定位和内容排期' },
  ] },
  { id: 'visual', title: '视觉创作中心', icon: 'image', description: '制作主图和场景图', tools: [
    { title: '智能生图', icon: 'image', to: '/image', description: '配置生成参数并管理图集' },
    { title: '商品主图创作', icon: 'image', to: '/image?mode=main', description: '以商品主图模式启动' },
    { title: '商品场景图', icon: 'image', to: '/image?mode=scene', description: '选择真实使用场景' },
    { title: '广告视觉素材', icon: 'megaphone', to: '/image?mode=other', description: '使用其他图种，描述广告用途' },
  ] },
  { id: 'compliance', title: '合规管理中心', icon: 'shield', description: '核查风险与证据', tools: [
    { title: '合规检测', icon: 'shield', to: '/compliance', description: '检查报告并处理红黄风险' },
    { title: '证书核验', icon: 'certificate', to: '/certificates', description: '查找官方来源，人工核对证书' },
  ] },
] as const

const activeCenter = ref<typeof centers[number]['id'] | ''>('')
const route = useRoute()
watch(() => route.query.center, value => { activeCenter.value = centers.find(c => c.id === value)?.id ?? '' }, { immediate: true })
const shownCenters = computed(() => activeCenter.value ? centers.filter(center => center.id === activeCenter.value) : centers)

const router = useRouter()
const prefill = usePrefillStore()
const session = useSessionStore()
const { scope } = useReportDraftScope()
const selectionLink = { name: 'SalesForecast', query: { view: 'opportunities' } }
const reportLink = (taskId: string) => ({ name: 'Report', params: { taskId } })
const projectLink = (taskId: string) => ({ name: 'ProductProject', params: { taskId } })
const projectTab = (taskId: string, tab: string) => ({ ...projectLink(taskId), query: { tab } })
const { data: overview, load: loadOverview } = useDashboardResource(projectOverview, { keepPreviousData: true })
const stats = computed(() => new Map(overview.value?.projects?.map(item => [item.id, item])))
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
const audience = computed(() => {
  if (!props.portal) return 'workspace'
  if (!personalized.value) return onboarding.value ? 'new' : 'unknown'
  return tasks.value?.some(task => task.status === 'done' && !task.demo && stats.value.get(task.id)?.review === 'current') ? 'established' : 'growing'
})
watch(personalized, value => emit('audience', value), { immediate: true })
const intro = computed(() => ({
  workspace: '导入商品资料，或从上次的任务继续。',
  new: '让 AI 帮你完成从市场调研到商品出海的每一步。',
  growing: '继续完善商品资料、上架文案与审查记录。',
  established: '跟进正在执行的任务，优先处理交付前的风险。',
  unknown: '输入商品信息，或选择已有项目。',
})[audience.value])
const tips = computed(() => (tasks.value ?? []).flatMap(task => {
  const item = stats.value.get(task.id)
  if (!item || task.demo || item.demo) return []
  const product = task.info.product
  const tip = (tab: string, text: string, action: string) => ({ key: task.id + tab, product, text, action, to: projectTab(task.id, tab) })
  if (item.pending) return [tip('risk', item.pending + ' 项红黄风险待处理', '复核风险')]
  if (task.status === 'failed') return [tip('overview', '报告未完成，查看中断阶段', '继续分析')]
  if (task.status !== 'done') return []
  if (item.review === 'stale') return [tip('risk', '正文已有改动，需重新核验', '查看审查')]
  if (item.actions) return [tip('brand', item.actions + ' 项运营任务待执行', '查看任务')]
  if (item.missing_market) return [tip('market', '尚未指定目标市场，先核对目标渠道与样本', '查看调研')]
  return []
}).slice(0, 3))
const welcomeTitle = computed(() => !props.portal ? 'AI 工作台' : personalized.value && session.user?.username
  ? `欢迎回来，${session.user.username}` : '欢迎使用 SailCompass')
const { data: plans, load: loadPlans } = useDashboardResource(getPlans)
const plan = computed(() => plans.value?.plans?.find(value => value.id === plans.value?.current_plan_id))
const upgradeAvailable = computed(() => plans.value?.plans?.some(option => option.id !== plan.value?.id && option.can_request))
const quota = computed(() => plans.value?.quota ?? null)
const quotaText = computed(() => quotaSummary(quota.value))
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
    key: 'report-' + task.id, demo: task.demo, icon: 'report' as const, tool: '出海报告', title: task.info.product || '未命名报告',
    created: task.created, state: workspaceTaskState(task), progress: progressText(task), to: reportLink(task.id),
    action: task.status === 'failed' ? '查看失败与重试' : '查看详情',
    pending: ['pending', 'queued', 'running', 'failed'].includes(task.status), finished: task.status === 'done',
  })),
  ...(researchJobs.value ?? []).map(job => ({
    key: 'research-' + job.id, demo: false, icon: 'insight' as const, tool: '市场调研',
    title: job.query.query || job.query.category || `${job.query.market}市场调研`,
    created: Date.parse(job.created_at), state: researchStates[job.status] ?? ['状态待更新', 'neutral'],
    progress: job.report ? '已生成调研结果' : researchStages[job.steps.at(-1)?.stage ?? ''] || '阶段待更新',
    to: { name: 'SalesForecast', query: { view: 'opportunities', research: job.id }, hash: '#market-research' },
    action: job.status === 'failed' ? '查看失败与重试' : '查看详情',
    pending: ['queued', 'running', 'failed', 'partial'].includes(job.status), finished: job.status === 'completed',
  })),
].sort((left, right) => (right.created < 1e12 ? right.created * 1000 : right.created) - (left.created < 1e12 ? left.created * 1000 : left.created)))
const resumeTask = computed(() => recentTasks.value.find(task => task.pending)
  ?? recentTasks.value.find(task => task.finished))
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

const submitShortcut = /Mac/i.test(navigator.platform) ? '⌘ + Enter' : 'Ctrl + Enter'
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

function onEntryKey(event: KeyboardEvent) {
  if (event.key !== 'Enter' || !(event.ctrlKey || event.metaKey) || event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  void start()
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
  if (session.user) void loadOverview()
}
function syncDrafts() {
  try { drafts.value = scope.value ? listReportDrafts(scope.value).slice(0, 1) : [] } catch { drafts.value = [] }
}
onMounted(() => {
  syncDrafts()
  refreshTasks()
  void loadPlans()
  refresh = window.setInterval(() => {
    if (document.hidden) return
    if (!loading.value && tasks.value?.some(({ status }) => ['pending', 'queued', 'running'].includes(status))) {
      void load()
      if (session.user) void loadOverview()
    }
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
.home-workspace {
  --tool-blue: #165f87;
  --tool-selected: #e8f5fb;
  --c-ink-2: #466477;
  gap: 26px;
  color: var(--glacier-ink);
}
.home-workspace .launch-block {
  padding: clamp(18px, 2.2vw, 30px);
  background: linear-gradient(130deg, #fff, #f5fbfe);
  box-shadow: 0 8px 24px -16px rgb(18 76 111 / 20%);
}
.launch-desk { display: grid; grid-template-columns: minmax(0, 1fr) minmax(230px, 29%); align-items: start; gap: 18px; min-width: 0; }
.is-portal:not([data-audience="growing"],[data-audience="established"]) .launch-desk { grid-template-columns: minmax(0, 1fr); }
.first-steps, .daily { display: grid; gap: 12px; }
.first-steps ol, .first-steps nav { display: flex; flex-wrap: wrap; gap: 12px 26px; padding: 0; margin: 0; list-style: none; }
.first-steps li { counter-increment: step; font-weight: 650; }
.first-steps li::before { content: counter(step, decimal-leading-zero); color: var(--tool-blue); margin-right: 9px; }
.first-steps a, .daily strong { display: inline-flex; gap: 6px; align-items: center; color: var(--tool-blue); }
.daily a { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; border-top: 1px solid var(--tool-line); padding-top: 10px; color: var(--tool-ink); overflow-wrap: anywhere; }
.daily a:hover strong { text-decoration: underline; }
.launch-entry { display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; min-width: 0; }
.next-step {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: center;
  justify-items: start;
  gap: 8px;
  min-height: 100%;
  padding: 22px;
  border-radius: 15px;
  color: white;
  background:
    linear-gradient(112deg,#0f4668 2%,#145c81e8 56%,#1d648462 100%),
    url('../../assets/sail-harbor.webp') right center / cover no-repeat #1a577c;
}
.step-kicker { display: inline-flex; gap: 7px; align-items: center; color: #ddf4ff; font-weight: 620; font-size: 13px; }
.next-step :is(h2,.next-name) { line-height: 1.44; font-size: clamp(18px, 1.48vw, 22px); color: #fff; overflow-wrap: anywhere; text-wrap: balance; }
.next-step p { color: #f3fbff; font-size: 14px; }
.next-step :is(a,button) {
  display: inline-flex;
  align-items: center;
  min-height: 43px;
  margin-top: 8px;
  gap: 8px;
  padding: 0 14px;
  border-radius: 10px;
  border: 1px solid #fff;
  background: #fff;
  color: #125576;
  font: inherit;
  font-weight: 700;
  text-decoration: none;
  cursor: pointer;
}
.next-step :is(a,button):hover { background: #dbf3ff; }
.next-step :is(a,button):focus-visible { outline: 2px solid white; outline-offset: 3px; }
.launch-block { display: grid; align-items: start; grid-template-columns: minmax(0,1fr); gap: 14px; }
@media (min-width: 960px) {
  .launch-block { grid-template-columns: minmax(0,1fr) auto; }
  .launch-desk { grid-column: 1 / -1; }
  .member-strip { max-width: 320px; }
}
h1, h2, h3, p, ul { margin: 0; overflow-wrap: anywhere; }
.workspace-welcome-title { font-size: clamp(1.65rem, 2.55vw, 2.15rem); line-height: 1.18; letter-spacing: -.035em; }
h2 { font-size: clamp(1.2rem, 2.5vw, 1.5rem); }
h3 { font-size: 1.04rem; }
.welcome-copy p { margin-top: 8px; color: var(--c-ink-2); }
.is-portal .launch-block {
  background: linear-gradient(95deg, #fff 2%, #f2f8fcf5 42%, #eaf6fc52),
    url('../../assets/sail-harbor.webp') right center / cover no-repeat #f2f8fc;
  color: #17364a;
  border-color: #dceaf1;
}
.is-portal .next-step { background: #17364ae6; }
.member-strip { min-width: 0; justify-self: start; border-radius: 10px; background: #ffffffde; padding-inline: 10px; }
.member-strip summary { display: flex; align-items: center; gap: 7px; min-height: 40px; font-size: 14px; color: #286f9c; font-weight: 650; cursor: pointer; list-style: none; }
.member-strip[open] summary .app-icon:last-child { transform: rotate(90deg); }
.member-strip small { display: block; margin-bottom: 5px; }
.member-strip a { display: inline-block; margin-block: 5px 10px; }
.member-strip small { grid-column: 1 / -1; color: var(--c-ink-2); overflow-wrap: anywhere; }
.member-strip a, .tool-actions a, .quick-links a, .task-list a { color: var(--tool-blue); font-weight: 650; }
.launch-form { display: grid; gap: 10px; padding: 12px 15px; border: 1px solid #b9d8e9; border-radius: 14px; background: white; }
.launch-form:focus-within { border-color: #4a94b9; box-shadow: 0 0 0 3px #e3f2fb; }
.launch-form .launch-actions { border-top: 1px solid var(--tool-line); padding-top: 10px; }
.launch-form .action-button { border-radius: 10px; box-shadow: none; background: white; padding-inline: 11px; }
.launch-form .action-button:is([aria-expanded="true"], :hover) { background: var(--tool-selected); color: var(--tool-blue); }
.launch-form .tool-muted { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px; font-size: 13px; line-height: 1.6; }
.submit-key { font-size: 12px; }
.launch-form .field-control { min-width: 0; border: 0; box-shadow: none; padding: 5px 3px; border-radius: 4px; line-height: 1.55; font-size: 15px; }
.launch-form .field-control::placeholder { color: #546e7e; opacity: 1; }
.launch-form .field-control:focus-visible { outline: 2px solid var(--tool-blue); outline-offset: 2px; }
.launch-form .field-control[aria-invalid="true"] { background: #fff4f4; }
.launch-form textarea { display: block; width: 100%; resize: vertical; min-height: 68px; background: #fff; }
.launch-actions, .project-picker, .quick-links { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; min-width: 0; }
.launch-actions .tool-cta { margin-inline-start: auto; }
.quick-links { gap: 6px 18px; }
.quick-links a { display: inline-flex; align-items: center; gap: 5px; min-height: 40px; text-decoration: none; }
.quick-links a:hover { text-decoration: underline; text-underline-offset: 4px; }
.home-error { color: var(--tool-danger); }
.workspace-section { display: grid; gap: 12px; min-width: 0; scroll-margin-top: 80px; }
.recommendation p { color: var(--c-ink-2); }
.recommendation { display: grid; grid-template-columns: auto minmax(0,1fr) auto; gap: 12px; align-items: center; border-inline-start: 3px solid var(--tool-primary); }
.recommendation h2 { font-size: 1.1rem; }
.task-group { display: grid; gap: 8px; }
.tools-head { gap: 12px; }
.tools-head h2 { font-size: 1.35rem; }
.center-filters { display: flex; flex-wrap: wrap; gap: 2px; padding: 3px; background: #e5f1f8; border-radius: 12px; }
.center-filters button { min-height: 40px; padding: 4px 13px; border: 0; border-radius: 9px; color: #395e74; background: transparent; font: inherit; font-weight: 650; cursor: pointer; }
.center-filters button[aria-pressed="true"] { color: #0d547a; background: #fff; box-shadow: 0 2px 6px #20466519; }
.center-filters button:hover { color: #073d5d; background: #ffffffa3; }
.center-grid { display: grid; gap: 14px; align-items: stretch; grid-template-columns: repeat(2, minmax(0,1fr)); }
.center-grid.is-filtered { grid-template-columns: minmax(0,1fr); }
.center-grid.is-filtered ul { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 227px), 1fr)); gap: 5px; padding: 12px; }
.center-grid.is-filtered .tool-entry { min-height: 100%; border: 1px solid var(--glacier-line); padding: 12px; }
.center-grid .center { --center-fg: #17668d; --center-wash: #e6f4fb; }
.center-grid [data-center="operations"] { --center-fg: #17568b; --center-wash: #e8f1fc; }
.center-grid [data-center="visual"] { --center-fg: #455ba1; --center-wash: #eff0fc; }
.center-grid [data-center="compliance"] { --center-fg: #146b61; --center-wash: #e3f5ef; }
.center-grid .center .center-icon { background: var(--center-wash); color: var(--center-fg); }
.center-grid .center .tool-entry > .app-icon { color: var(--center-fg); }
.center-grid .center .tool-entry:hover { background: var(--center-wash); }
.review-tip { display: flex; align-items: flex-start; gap: 6px; padding: 12px; margin: 0 12px 12px; background: var(--center-wash); color: #205749; border-radius: 10px; font-size: 13px; line-height: 1.65; }
.review-tip .app-icon { margin-top: 2px; }
.home-workspace .center { padding: 0; overflow: hidden; }
.center-heading { display: flex; gap: 10px; align-items: center; padding: 15px 14px; border-bottom: 1px solid var(--tool-line); background: linear-gradient(110deg, color-mix(in srgb, var(--center-wash) 45%, white), white); }
.center-heading p, .project-card p { margin-top: 3px; color: var(--c-ink-2); font-size: .86rem; }
.center ul { list-style: none; padding: 5px 8px 8px; }
.center-icon, .project-icon { flex: none; display: grid; place-items: center; width: 39px; height: 39px; border-radius: 10px; color: var(--tool-blue); background: var(--tool-selected); font-size: 19px; }
.tool-entry { display: grid; align-items: center; gap: 9px; grid-template-columns: auto minmax(0,1fr) auto; min-height: 50px; padding: 6px 9px; color: var(--tool-ink); border: 1px solid transparent; border-radius: 9px; text-decoration: none; }
.tool-entry > .app-icon { color: var(--tool-blue); }
.tool-entry strong, .tool-entry small { display: block; }
.tool-entry small { color: var(--c-ink-2); font-size: .8rem; }
.tool-entry:hover { background: var(--tool-selected); border-color: var(--tool-line); }
.tool-entry:hover .entry-arrow { transform: translateX(2px); }
.tool-entry, .entry-arrow { transition: background .17s ease, transform .17s ease; }
.collection-head { align-items: end; }
.project-grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fill,minmax(min(100%,245px),1fr)); }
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
@media (min-width: 1280px) {
  .center-grid:not(.is-filtered) { grid-template-columns: repeat(4, minmax(0,1fr)); }
  .center-grid:not(.is-filtered) .center-heading { align-items: center; min-height: 83px; }
  .center-grid:not(.is-filtered) .tool-entry { gap: 7px; border-radius: 9px; padding: 8px 6px; }
  .center-grid:not(.is-filtered) .tool-entry small { line-height: 1.5; margin-top: 2px; font-size: 13px; }
  .center-grid:not(.is-filtered) li + li { border-top: 1px solid #e7f0f5; }
}
@media (min-width: 1280px) and (max-width: 1500px) {
  .center-grid:not(.is-filtered) .center-heading { gap: 8px; padding-inline: 10px; }
  .center-grid:not(.is-filtered) .center-heading p { font-size: 13px; }
  .center-grid:not(.is-filtered) .entry-arrow { display: none; }
  .center-grid:not(.is-filtered) .tool-entry { grid-template-columns: auto minmax(0,1fr); }
}
@media (max-width: 1200px) { .project-grid { grid-template-columns: repeat(2,minmax(0,1fr)); } }
@media (max-width: 1100px) {
  .submit-key { display: none; }
  .launch-desk { gap: 12px; }
  .launch-form .action-button, .launch-actions .tool-cta { font-size: 13px; padding-inline: 9px; }
  .quick-links { gap: 5px 12px; }
}
@media (max-width: 860px) {
  .launch-desk { grid-template-columns: minmax(0, 1fr); }
  .next-step { min-height: auto; padding: 16px; grid-template-columns: minmax(0,1fr) auto; gap: 4px 8px; }
  .next-step :is(a,button) { grid-column: 2; grid-row: 1 / 4; align-self: center; margin-top: 0; padding-inline: 10px; }
  .next-step :is(h2,.next-name) { font-size: 17px; }
  .next-step p { font-size: 13px; }
}
@media (max-width: 760px) {
  .home-workspace { gap: 20px; }
  .launch-block, .center-grid { grid-template-columns: minmax(0,1fr); }
  .home-workspace .launch-block { padding: 14px; gap: 12px; }
  .launch-form { padding: 10px; }
  .member-strip a { display: inline-flex; align-items: center; min-height: 34px; }
  .member-strip small { font-size: 13px; }
  .launch-entry { gap: 6px; }
  .quick-links { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 1px 10px; }
  .quick-links a { font-size: 14px; }
  .center-filters { display: grid; grid-template-columns: .62fr repeat(4, minmax(0,1fr)); width: 100%; }
  .center-filters button { padding-inline: 0; font-size: 13px; min-height: 44px; }
  .recommendation { grid-template-columns: auto minmax(0,1fr); }
  .recommendation .action-button { grid-column: 2; justify-self: start; }
  .member-strip { justify-self: start; }
  .task-list li { grid-template-columns: minmax(0,1fr) auto; }
  .task-name { grid-column: 1 / -1; }
}
@media (max-width: 450px) {
  .next-step { padding: 14px; }
  .project-grid { grid-template-columns: minmax(0,1fr); }
  .launch-actions .tool-cta { flex: 1 1 100%; margin-inline-start: 0; }
  .launch-actions .action-button { flex: 1 1 auto; padding-inline: 6px; gap: 4px; }
  .next-step :is(a,button) .app-icon { display: none; }
  .center-filters button { font-size: 12px; }
  .launch-form .field-control { font-size: 16px; }
  .launch-form .field-control::placeholder { font-size: 14px; }
}
@media (max-width: 360px) {
  .next-step { display: flex; flex-direction: column; align-items: start; }
  .next-step :is(a,button) { align-self: start; }
  .launch-actions .action-button .app-icon { display: none; }
  .quick-links a { font-size: 13px; }
  .center-filters { grid-template-columns: repeat(3,minmax(0,1fr)); }
  .center-filters button:first-child { grid-row: span 2; }
}
@media (prefers-reduced-motion: reduce) {
  .tool-entry, .entry-arrow { transition: none; }
  .tool-entry:hover .entry-arrow { transform: none; }
}
</style>
