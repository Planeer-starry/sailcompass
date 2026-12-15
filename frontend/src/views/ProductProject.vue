<template>
  <section class="product-project tool-workbench">
    <PageHeader feature="product" :title="project?.info.product || '商品项目'">
      <p v-if="project">{{ [project.info.market, project.info.platform, project.info.category].filter(Boolean).join(' · ') || '商品基础资料与出海成果' }}{{ project.demo ? ' · 演示报告' : '' }}</p>
      <template #actions>
        <RouterLink class="action-button" :to="{ name: 'AiWorkspace', hash: '#home-workspace' }">返回商品项目</RouterLink>
        <RouterLink v-if="project" class="action-button action-button--primary" :to="reportLink()">打开报告 <AppIcon name="arrow" /></RouterLink>
      </template>
    </PageHeader>
    <PageTabs v-if="project" label="项目导航" :tabs="tabs" :active="active" />
    <div v-if="loading" class="tool-panel"><p role="status">正在读取商品项目…</p><Skeleton width="100%" height="65px" :count="2" /></div>
    <div v-else-if="error || !project" class="tool-empty">
      <h2>无法读取商品项目</h2><p class="tool-muted">请检查报告是否仍可访问，或返回首页选择其他项目。</p>
      <button type="button" class="action-button" @click="load">重新读取</button>
    </div>
    <template v-else>
      <div v-if="archiveError" role="alert" class="tool-status" data-tone="warning">项目档案暂时无法同步，报告仍可查看。
        <button class="action-button" @click="refreshArchive">重试</button>
      </div>
      <p v-if="archiveLoading" role="status" class="tool-muted">正在同步项目档案…</p>
      <section v-if="active === 'overview'" class="tool-panel project-progress">
        <div><h2>报告进度 · {{ stages.length }} / 4</h2>
          <p>{{ nextStep.hint }}</p>
        </div>
        <RouterLink :to="nextStep.to" class="action-button">{{ nextStep.label }} <AppIcon name="arrow" /></RouterLink>
        <ol class="stage-progress">
          <li v-for="stage in workflow" :key="stage" :class="{ ready: stages.includes(stage) }">
            <RouterLink :to="reportLink(stage)">{{ STAGE_LABELS[stage] }} <small>{{ stages.includes(stage) ? '已有输出' : '待生成' }}</small></RouterLink>
          </li>
        </ol>
      </section>
      <section v-if="active === 'overview' || active === 'product'" class="tool-panel project-summary">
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
        <template v-if="active === 'product'">
          <p>目标语言 · {{ project.info.languages?.join('、') || '未填写' }}</p>
          <RouterLink :to="reportLink('product')" v-if="workflow.includes('product')">查看产品分析</RouterLink>
          <ProductMemory :key="taskId" :id="taskId" />
          <h2>项目附件</h2>
          <FileDrop :accept="documentFileTypes" :read="attach" title="拖入资料，归档文字摘录" hint="支持表格、文字版 PDF、DOCX、TXT 和 Markdown。仅保存提取的文字，不保留原文件。" />
          <details v-for="doc in archive?.documents" :key="doc.id">
            <summary>{{ doc.name }} · {{ doc.truncated ? '部分摘录' : '文字摘录' }}</summary>
            <p class="copy">{{ doc.text }}</p>
          </details>
        </template>
      </section>
      <div v-if="active === 'overview'" class="tool-split">
        <section class="tool-panel project-summary">
          <div class="tool-head"><h2>最近活动</h2><RouterLink :to="tabLink('activity')">执行记录</RouterLink></div>
          <ul class="activity">
            <li v-for="(entry, index) in activity.slice(0, 4)" :key="index">{{ entry.label }} <small>{{ workspaceDate(entry.created) }}</small></li>
          </ul>
          <p v-if="pendingRisks" class="tool-status" data-tone="warning">待处理红黄风险 {{ pendingRisks }} 项</p>
        </section>
        <section class="tool-panel project-summary">
          <h2>使用这件商品继续工作</h2>
          <ul class="project-links">
            <li><RouterLink :to="toolLink('ImageStudio')"><span>智能生图 <small>带入商品名称和卖点</small></span><AppIcon name="arrow" /></RouterLink></li>
            <li><RouterLink :to="toolLink('BrandOperations')"><span>品牌运营 <small>带入商品资料、市场及平台</small></span><AppIcon name="arrow" /></RouterLink></li>
            <li><RouterLink :to="toolLink('CertificateVerification')"><span>证书核验 <small>人工复核记录关联来源报告</small></span><AppIcon name="arrow" /></RouterLink></li>
            <li><RouterLink :to="toolLink('CompetitorCompare')"><span>竞品分析 <small>带入自家商品规格及卖点</small></span><AppIcon name="arrow" /></RouterLink></li>
          </ul>
        </section>
      </div>
      <ProjectArchive v-if="!['overview', 'product', 'images'].includes(active)" :key="taskId + active" :tab="active" :project="project"
        :files="archive" :activity="activity" @refresh="refreshArchive" />
      <section v-if="active === 'overview' || active === 'images'" class="tool-panel project-summary">
        <div class="tool-head">
          <div><h2>商品视觉素材</h2><p>当前账号在此项目中保存的图片。</p></div>
          <RouterLink class="action-button" :to="toolLink('ImageStudio', { gallery: 'project' })">打开项目图集</RouterLink>
        </div>
        <ul v-if="archive?.images?.length" class="project-images">
          <li v-for="asset in archive.images" :key="asset.id"><RouterLink :to="toolLink('ImageStudio', { gallery: 'project' })">
            <img :src="asset.url" alt="已关联商品素材" loading="lazy" />
            <span v-if="asset.demo">演示素材</span>
          </RouterLink></li>
        </ul>
        <p v-else-if="archive" class="tool-muted">暂无可查看的关联图片。可在智能生图中生成并关联到本项目。</p>
      </section>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { getTask, type TaskSection } from '@/api/endpoints/tasks'
import { attachProjectFile, getProjectFiles } from '@/api/endpoints/projects'
import { documentFileTypes } from '@/api/endpoints/fileIntake'
import FileDrop from '@/components/common/FileDrop.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import PageTabs from '@/components/common/PageTabs.vue'
import ProjectArchive from '@/components/dashboard/ProjectArchive.vue'
import ProductMemory from '@/components/dashboard/ProductMemory.vue'
import AppIcon from '@/components/common/AppIcon.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { isPendingComplianceRisk } from '@/data/complianceRisk'
import { workspaceDate, workspaceTaskState } from '@/data/productWorkspace'
import { reportStages, STAGE_LABELS } from '@/data/reportWorkflow'

const props = defineProps<{ taskId: string }>()
const route = useRoute()
const tabLink = (key: string) => ({ name: 'ProductProject', params: { taskId: props.taskId }, query: key === 'overview' ? {} : { tab: key } })
const tabs = computed(() => [
  ['overview', '项目概览'], ['product', '商品资料'], ['market', '市场分析'], ['listing', 'Listing'],
  ['images', '视觉素材'], ['brand', '品牌运营'], ['risk', '合规档案'], ['activity', '执行记录'],
].map(([key, label]) => ({ key, label, to: tabLink(key) })))
const active = computed(() => tabs.value.find(t => t.key === route.query.tab)?.key ?? 'overview')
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
const workflow = computed(() => reportStages(project.value?.workflow_version))
const { data: archive, loading: archiveLoading, error: archiveError, load: refreshArchive } =
  useDashboardResource(signal => getProjectFiles(props.taskId, signal))
watch(() => props.taskId, refreshArchive, { immediate: true })
const activity = computed(() => [...(archive.value?.activity ?? []),
  { label: '创建商品报告', created: project.value?.created ?? 0 }].sort((a, b) => b.created - a.created))
const nextStep = computed(() => {
  const task = project.value
  if (task?.status !== 'done') return { hint: '查看分段执行情况，失败时可从中断处重试。', label: '查看进度', to: reportLink() }
  if (pendingRisks.value) return { hint: '还有 ' + pendingRisks.value + ' 项红黄风险待处理。', label: '处理风险', to: reportLink('compliance') }
  if (task.compliance_review?.state !== 'current') return { hint: '当前版本的合规审查待确认。', label: '检查审查记录', to: reportLink('compliance') }
  const count = archive.value?.operations?.filter(item => item.status === 'pending').length
  if (count) return { hint: '还有 ' + count + ' 项运营任务待执行。', label: '查看运营任务', to: tabLink('brand') }
  return { hint: '报告已生成，请在交付前核对发布判断和证据。', label: '查看审查结论', to: reportLink('compliance') }
})
async function attach(file: File, signal: AbortSignal) {
  await attachProjectFile(props.taskId, file, signal)
  if (!signal.aborted) await refreshArchive()
  return '附件文字已归档'
}
</script>

<style scoped src="./toolWorkbench.css"></style>
<style scoped>
.product-project { --tool-left: 1fr; --tool-right: 1fr; }
.project-summary { display: grid; gap: 13px; min-width: 0; }
.project-progress { display: grid; grid-template-columns: minmax(0,1fr) auto; align-items: center; gap: 15px; }
.stage-progress { display: grid; gap: 10px; grid-template-columns: repeat(4,minmax(0,1fr)); grid-column: 1 / -1; list-style: none; margin: 0; padding: 0; }
.stage-progress a { display: grid; gap: 4px; padding: 10px 0 0; border-top: 4px solid var(--tool-line); color: var(--tool-ink); font-weight: 700; }
.stage-progress .ready a { border-color: var(--tool-primary); }
.stage-progress small, .activity small, .project-progress p { color: var(--c-ink-2); font-weight: 400; }
.activity { list-style: none; padding: 0; }
.activity li { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; padding: 10px 0; border-top: 1px solid var(--tool-line); }
.copy { white-space: pre-wrap; max-height: 300px; overflow: auto; }
@media(max-width: 640px) { .stage-progress { grid-template-columns: repeat(2,minmax(0,1fr)); } .project-progress { grid-template-columns: minmax(0,1fr); } }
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

