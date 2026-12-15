<template>
  <section v-if="plan || busy || problem" ref="panel" class="project-plan" tabindex="-1" aria-label="商品任务计划">
    <header>
      <strong>{{ plan?.mode === 'report' ? '完整四阶段报告' : '商品任务计划' }}</strong>
      <span role="status">{{ busy === 'preview' ? '正在规划' : busy && busy !== 'sync' ? '正在提交' : timeline?.state === 'cancelled' ? '已取消' : plan && labels[plan.status] }}</span>
    </header>
    <template v-if="plan">
      <small>确定性规划 · {{ product || plan.project_id }}</small>
      <p>{{ plan.intent }}</p>
      <ol v-if="timeline?.steps.length">
        <li v-for="step in timeline.steps" :key="step.step_id">
          <details>
            <summary>{{ step.label }} · {{ states[step.status] || '未知' }}</summary>
            {{ step.tool_name }}<span v-if="step.duration_ms != null"> · {{ step.duration_ms }} ms</span>
            <p v-if="step.dependencies.length">依赖 {{ step.dependencies.join('、') }}</p>
            <p v-if="step.attempt">重试 {{ step.attempt }} 次</p>
            <p v-if="step.result_reference">结果 {{ step.result_reference }}</p>
            <p v-if="step.error_code" role="alert">{{ step.error_code }}</p>
          </details>
        </li>
      </ol>
      <ol v-else>
        <li v-for="step in plan.steps" :key="step.tool">{{ step.label }} · {{ step.tool }}</li>
      </ol>
      <small v-if="timeline">步骤由服务端根据任务记录汇总</small>
      <small v-else-if="plan.task_id">步骤详情暂不可用</small>
      <strong v-if="plan.demo" class="demo">演示内容 · 仅供体验</strong>
      <div v-for="(item, index) in plan.results" :key="index" class="result">
        <strong>{{ plan.steps.find(step => step.tool === item.tool)?.label || '任务结果' }}</strong>
        <p>{{ item.text }}</p>
        <details v-for="citation in item.citations" :key="citation.chunk_id">
          <summary>{{ citation.source_type === 'registry_reference' ? '规则库' : '用户资料' }} · {{ citation.name }}</summary>
          <p>{{ citation.excerpt }}</p>
          <small>{{ citation.market || '市场未知' }} · 版本 {{ citation.version ?? '未知' }} ·
            {{ citation.recorded_at ? new Date(citation.recorded_at * 1000).toLocaleDateString() : '时间未知' }}</small>
          <a v-if="citation.source_url && /^https?:\/\//i.test(citation.source_url)"
            :href="citation.source_url" target="_blank" rel="noopener noreferrer">查看来源</a>
          <button type="button" class="action-button" @click="copyCitation(citation)">复制引用</button>
          <small v-if="feedback.id === citation.chunk_id" role="status">{{ feedback.text }}</small>
        </details>
      </div>
      <p v-if="plan.missing.length">待补充：{{ plan.missing.join('、') }}</p>
      <p v-if="plan.error && timeline?.state !== 'cancelled'" role="alert">{{ plan.error }}</p>
      <button v-if="plan.task_id && ['running','failed'].includes(plan.status) && !problem"
        class="action-button" type="button" :disabled="!!busy || disabled" @click="control">
        {{ plan.status === 'running' ? '取消执行' : '从失败阶段重试' }}
      </button>
      <template v-if="plan.status === 'ready' && !uncertain && !problem">
        <p v-if="plan.mode === 'report'">仅按当前项目资料新建完整四阶段报告，附加指令不会传给模型。可能消耗分析额度。费用以实际调用为准。生成后仍需核对风险。</p>
        <p v-if="plan.estimated_cost != null">预计成本 {{ plan.estimated_cost }}</p>
        <p v-if="changed || !plan.confirmation">请按当前输入重新预览计划。</p>
        <button v-else type="button" class="action-button action-button--primary"
          :disabled="disabled || !!busy" @click="execute">
          {{ plan.mode === 'report' ? '确认生成完整报告' : '确认执行查询' }}
        </button>
      </template>
      <p v-if="plan.mode === 'report' && plan.status === 'running' && plan.progress != null">
        报告进度 · {{ plan.progress }} / 4
      </p>
      <RouterLink v-if="plan.task_id && plan.mode === 'report' && plan.status !== 'ready'"
        :to="{ name: 'Report', params: { taskId: plan.task_id } }" @click="$emit('close')">
        {{ plan.status === 'failed' ? '查看报告与重试选项' : '查看报告' }}
      </RouterLink>
    </template>
    <p v-if="problem" role="alert">{{ problem }}</p>
    <button v-if="plan && problem" type="button" class="action-button" :disabled="!!busy" @click="sync">同步任务状态</button>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { ApiError } from '@/api/client'
import { controlPlan, executePlan, planSteps, planTask, refreshPlan, type PlanTimeline, type ProjectPlan } from '@/api/endpoints/planner'

const props = defineProps<{ projectId: string; intent: string; open: boolean; disabled: boolean; product?: string; owner?: string }>()
const timeline = ref<PlanTimeline>()
const feedback = ref({ id:'', text:'' })
async function copyCitation(item: NonNullable<ProjectPlan['results'][number]['citations']>[number]) {
  const value = [props.product || props.projectId, item.name, item.excerpt, '版本 ' + (item.version ?? '未知'),
    item.recorded_at ? new Date(item.recorded_at * 1000).toLocaleString() : '时间未知', item.chunk_id,
    item.source_url && /^https?:\/\//i.test(item.source_url) ? item.source_url : ''].filter(Boolean).join('\n')
  try {
    await navigator.clipboard.writeText(value)
    feedback.value = { id:item.chunk_id, text:'已复制' }
  } catch { feedback.value = { id:item.chunk_id, text:'无法访问剪贴板，请选择文字复制' } }
}
const states: Record<string, string> = { pending:'等待', running:'执行中', completed:'已完成', failed:'失败', cancelled:'已取消' }
const cacheKey = 'sc:plan:' + JSON.stringify([props.owner, props.projectId])
function remember(id?: string) {
  if (!props.owner) return
  try {
    if (id) sessionStorage.setItem(cacheKey, id)
    else sessionStorage.removeItem(cacheKey)
  } catch { /* Storage is optional. */ }
}
defineEmits<{ close: [] }>()
const plan = ref<ProjectPlan>()
const panel = ref<HTMLElement>()
const labels = { ready: '待确认', missing: '资料不足', running: '执行中', done: '执行结束', failed: '执行失败' }
type Operation = 'preview' | 'execute' | 'sync' | 'cancel' | 'retry'
const busy = ref<Operation | ''>('')
const problem = ref('')
const uncertain = ref(false)
const locked = computed(() => !!busy.value || plan.value?.status === 'running' || uncertain.value)
const changed = computed(() => plan.value?.intent !== props.intent)
let request: AbortController | undefined
let timer: ReturnType<typeof setTimeout> | undefined

function schedule() {
  clearTimeout(timer)
  if (props.open && plan.value?.status === 'running' && !problem.value) timer = setTimeout(sync, 1800)
}

async function run(kind: Operation, restoreId?: string) {
  if (busy.value) return
  const prior = plan.value
  if (kind !== 'preview' && !prior && !restoreId) return
  clearTimeout(timer)
  if (kind === 'preview') { plan.value = undefined; timeline.value = undefined }
  busy.value = kind
  problem.value = ''
  const current = new AbortController()
  request = current
  const timeout = setTimeout(() => current.abort(), 30000)
  try {
    if (kind === 'execute') remember(prior!.plan_id)
    if (kind === 'cancel' || kind === 'retry') await controlPlan(prior!.plan_id, kind, current.signal)
    const data = kind === 'preview' ? await planTask(props.projectId, props.intent, current.signal)
      : kind === 'execute' ? await executePlan(prior!, current.signal) : await refreshPlan(restoreId || prior!.plan_id, current.signal)
    if (current !== request) return
    if (data.project_id !== props.projectId || (prior && kind !== 'preview' && data.plan_id !== prior.plan_id)) {
      throw new Error('Plan scope mismatch')
    }
    if (restoreId && restoreId !== data.plan_id) throw new Error('Unexpected plan')
    plan.value = kind === 'sync' && data.status === 'ready' && prior
      ? { ...data, confirmation: prior.confirmation } : data
    uncertain.value = false
    if (data.task_id || data.status === 'done') {
      if (prior?.status !== data.status) timeline.value = undefined
      remember(data.plan_id)
      const steps = await planSteps(data.plan_id, current.signal).catch(() => null)
      if (current === request) timeline.value = steps?.plan_id === data.plan_id && steps.task_id === data.task_id ? steps : undefined
    }
  } catch (error) {
    if (current !== request) return
    const rejected = error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 408
    if (rejected && (error.status === 401 || error.status === 404 || error.status === 403)) {
      plan.value = undefined
      remember()
    }
    uncertain.value = !rejected && (uncertain.value || ['execute','cancel','retry'].includes(kind))
    problem.value = rejected ? error.message
      : uncertain.value ? '未确认执行结果，请先同步状态，避免重复提交。'
      : error instanceof ApiError ? error.message : '暂时无法获取任务，请稍后重试。'
  } finally {
    clearTimeout(timeout)
    if (current === request) {
      busy.value = ''
      schedule()
      if (kind !== 'sync') void nextTick(() => panel.value?.focus())
    }
  }
}

function preview() {
  if (locked.value || props.disabled) return
  if (!props.intent) {
    plan.value = undefined
    problem.value = '在下方输入“查看市场和风险”或“生成完整报告”，再预览任务计划。'
    void nextTick(() => panel.value?.focus())
    return
  }
  void run('preview')
}

function execute() {
  if (props.disabled || locked.value || changed.value || plan.value?.status !== 'ready') return
  void run('execute')
}
function control() {
  if (busy.value || props.disabled || !plan.value?.task_id) return
  const cancel = plan.value.status === 'running'
  if (window.confirm(cancel ? '确定取消当前报告任务？' : '从失败阶段重试可能消耗额度，确认继续？')) void run(cancel ? 'cancel' : 'retry')
}
function sync() { void run('sync') }
watch(() => props.open, open => {
  if (open && props.owner && !plan.value && !busy.value) {
    try {
      const saved = sessionStorage.getItem(cacheKey)
      if (saved) { void run('sync', saved); return }
    } catch { /* Storage is optional. */ }
  }
  schedule()
}, { immediate: true })
onUnmounted(() => {
  clearTimeout(timer)
  request?.abort()
  request = undefined
})
defineExpose({ preview, locked })
</script>

<style scoped>
.project-plan {
  margin-top: 12px;
  padding: 14px;
  background: var(--c-surface, white);
  color: var(--c-ink);
  border: 1px solid var(--c-line);
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}
.project-plan header { display: flex; justify-content: space-between; gap: 8px; }
.project-plan ol { padding-left: 20px; margin: 8px 0; }
.project-plan li { padding: 4px 0; border-bottom: 1px solid #dceaf1; }
.project-plan summary { cursor: pointer; color: #286f9c; }
.project-plan small { color: #486678; }
.project-plan p { margin: 6px 0; }
.project-plan [role=status], .project-plan a { color: var(--c-primary); }
.result { border-top: 1px solid var(--c-line); padding-top: 6px; }
.result p { white-space: pre-wrap; }
.project-plan [role=alert], .demo { color: var(--c-danger, #ab3740); }
</style>
