<template>
  <section class="product-project tool-workbench">
    <header class="workspace-header">
      <WorkspaceHeading feature="product" :title="project?.info.product || '商品项目'">
        <p v-if="project">{{ [project.info.market, project.info.platform, project.info.category].filter(Boolean).join(' · ') || '商品基础资料与出海成果' }}</p>
      </WorkspaceHeading>
      <RouterLink class="action-button" :to="{ name: 'AiWorkspace', hash: '#home-workspace' }">返回商品项目</RouterLink>
    </header>
    <div v-if="loading" class="tool-panel"><p role="status">正在读取商品项目…</p><Skeleton width="100%" height="65px" :count="2" /></div>
    <div v-else-if="error || !project" class="tool-empty">
      <h2>无法读取商品项目</h2><p class="tool-muted">请检查报告是否仍可访问，或返回首页选择其他项目。</p>
      <button type="button" class="action-button" @click="load">重新读取</button>
    </div>
    <template v-else>
      <section class="tool-panel project-summary">
        <div class="tool-head">
          <h2>商品资料</h2>
          <span class="tool-status" :data-tone="workspaceTaskState(project)[1]">{{ workspaceTaskState(project)[0] }}</span>
        </div>
        <dl class="project-facts">
          <div><dt>目标市场</dt><dd>{{ project.info.market || '未填写' }}</dd></div>
          <div><dt>销售平台</dt><dd>{{ project.info.platform || '未填写' }}</dd></div>
          <div><dt>创建时间</dt><dd>{{ workspaceDate(project.created) }}</dd></div>
          <div><dt>商品规格</dt><dd>{{ project.info.params || '未填写' }}</dd></div>
          <div><dt>主要卖点</dt><dd>{{ project.info.selling_points || '未填写' }}</dd></div>
        </dl>
        <p v-if="project.demo" class="tool-status" data-tone="warning">演示报告</p>
      </section>
      <div class="tool-split">
        <section class="tool-panel project-summary">
          <div class="tool-head"><h2>出海报告与任务</h2><RouterLink class="action-button" :to="reportLink()">查看报告与任务</RouterLink></div>
          <ul v-if="stages.length" class="project-links" aria-label="报告章节">
            <li v-for="stage in stages" :key="stage">
              <RouterLink :to="reportLink(stage)"><span>{{ STAGE_LABELS[stage] }}</span><AppIcon name="arrow" /></RouterLink>
            </li>
          </ul>
          <p v-else class="tool-muted">报告章节生成后会出现在这里。</p>
          <p v-if="pendingRisks" class="tool-status" data-tone="warning">待处理红黄风险 {{ pendingRisks }} 项</p>
        </section>
        <section class="tool-panel project-summary">
          <h2>使用这件商品继续工作</h2>
          <ul class="project-links">
            <li><RouterLink :to="toolLink('ImageStudio')"><span>智能生图 <small>带入商品名称和卖点</small></span><AppIcon name="arrow" /></RouterLink></li>
            <li><RouterLink :to="toolLink('BrandOperations')"><span>品牌运营 <small>带入商品资料、市场及平台</small></span><AppIcon name="arrow" /></RouterLink></li>
            <li><RouterLink :to="toolLink('CertificateVerification')"><span>证书核验 <small>人工复核记录关联来源报告</small></span><AppIcon name="arrow" /></RouterLink></li>
            <li><RouterLink :to="{ name: 'CompetitorCompare', query: { report: taskId } }"><span>竞品分析 <small>带入自家商品规格及卖点</small></span><AppIcon name="arrow" /></RouterLink></li>
          </ul>
        </section>
      </div>
      <section class="tool-panel project-summary">
        <div class="tool-head">
          <div><h2>商品视觉素材</h2><p>这里显示在本机关联到本项目、且在当前账号图集中可用的图片。</p></div>
          <RouterLink class="action-button" :to="toolLink('ImageStudio', { gallery: 'project' })">打开项目图集</RouterLink>
        </div>
        <p v-if="assetLoading" class="tool-muted" role="status">正在读取已关联素材…</p>
        <p v-else-if="assetError" class="tool-muted" role="status">暂时无法读取图集。 <button class="action-button" type="button" @click="loadAssets">重试</button></p>
        <ul v-else-if="assets?.length" class="project-images">
          <li v-for="asset in assets" :key="asset.id"><RouterLink :to="toolLink('ImageStudio', { gallery: 'project' })">
            <img :src="asset.url" alt="已关联商品素材" loading="lazy" />
            <span v-if="asset.demo">演示素材</span>
          </RouterLink></li>
        </ul>
        <p v-else class="tool-muted">暂无可查看的关联图片。可在智能生图中生成并关联到本项目。</p>
      </section>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getTask, type TaskSection } from '@/api/endpoints/tasks'
import { listImages } from '@/api/endpoints/images'
import AppIcon from '@/components/common/AppIcon.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { isPendingComplianceRisk } from '@/data/complianceRisk'
import { workspaceDate, workspaceTaskState, readProjectImages } from '@/data/productWorkspace'
import { reportStages, STAGE_LABELS } from '@/data/reportWorkflow'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ taskId: string }>()
const session = useSessionStore()
const { data: project, loading, error, load } = useDashboardResource(async signal => {
  const { task } = await getTask(props.taskId, signal)
  if (task?.id !== props.taskId || !task.info) throw new Error('Invalid project report')
  return task
})
watch(() => props.taskId, load, { immediate: true })
const stages = computed(() => {
  const task = project.value
  return task ? reportStages(task.workflow_version).filter(stage => Boolean(task.sections?.[stage]?.trim())) : []
})
const pendingRisks = computed(() => (project.value?.compliance_rows ?? []).filter(isPendingComplianceRisk).length)
const reportLink = (section?: TaskSection) => section
  ? { name: 'ReportSection', params: { taskId: props.taskId, section } }
  : { name: 'Report', params: { taskId: props.taskId } }
const toolLink = (name: string, query: Record<string, string> = {}) => ({
  name, query: { report: props.taskId, project: '1', ...query },
})
const { data: assets, loading: assetLoading, error: assetError, load: loadAssets } = useDashboardResource(async signal => {
  const ids = new Set(session.user ? readProjectImages(session.user.id, props.taskId) : [])
  if (!ids.size) return []
  const response = await listImages(60, signal)
  return response.images.filter(asset => ids.has(asset.id) && asset.url.startsWith('/api/v1/images/') && !asset.url.startsWith('//'))
})
watch(project, value => { if (value) void loadAssets() })
</script>

<style scoped src="./toolWorkbench.css"></style>
<style scoped>
.product-project { --tool-left: 1fr; --tool-right: 1fr; }
.project-summary { display: grid; gap: 13px; min-width: 0; }
h2, p, dl, dd, ul { margin: 0; overflow-wrap: anywhere; }
.project-facts { display: grid; gap: 12px 16px; grid-template-columns: repeat(3,minmax(0,1fr)); }
.project-facts dt { color: var(--c-ink-2); font-size: .84rem; }
.project-facts dd { margin-top: 4px; white-space: pre-line; }
.project-facts > div:nth-child(n+4) { grid-column: 1 / -1; }
.project-links, .project-images { list-style: none; padding: 0; }
.project-links a { display: flex; width: 100%; gap: 10px; align-items: center; justify-content: space-between; min-height: 45px; padding: 7px 5px; border-top: 1px solid var(--tool-line); color: var(--tool-blue); }
.project-links small { display: block; color: var(--c-ink-2); }
.project-links a:hover { background: var(--tool-bg); }
.project-images { display: grid; gap: 10px; grid-template-columns: repeat(auto-fill,minmax(min(100%,130px),1fr)); }
.project-images img { display: block; width: 100%; aspect-ratio: 1; object-fit: contain; background: var(--tool-bg); border: 1px solid var(--tool-line); border-radius: 10px; }
@media (max-width: 520px) { .project-facts { grid-template-columns: repeat(2,minmax(0,1fr)); } }
</style>

