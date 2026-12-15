<template>
  <section v-if="plan || busy || problem" ref="panel" class="project-plan" tabindex="-1" aria-label="商品任务计划">
    <header>
      <strong>{{ plan?.mode === 'report' ? '完整四阶段报告' : '商品任务计划' }}</strong>
      <span role="status">{{ busy === 'preview' ? '正在规划' : busy === 'execute' ? '正在提交' : plan && labels[plan.status] }}</span>
    </header>
    <template v-if="plan">
      <p>{{ plan.intent }}</p>
      <ol>
        <li v-for="step in plan.steps" :key="step.tool">{{ step.label }}</li>
      </ol>
      <strong v-if="plan.demo" class="demo">演示内容 · 仅供体验</strong>
      <div v-for="(item, index) in plan.results" :key="index" class="result">
        <strong>{{ plan.steps.find(step => step.tool === item.tool)?.label || '任务结果' }}</strong>
        <p>{{ item.text }}</p>
      </div>
      <p v-if="plan.missing.length">待补充：{{ plan.missing.join('、') }}</p>
      <p v-if="plan.error" role="alert">{{ plan.error }}</p>
      <template v-if="plan.status === 'ready' && !uncertain">
        <p v-if="plan.mode === 'report'">仅按当前项目资料新建完整四阶段报告，附加指令不会传给模型。可能消耗分析额度。费用以实际调用为准。生成后仍需核对风险。</p>
        <p v-if="changed">输入已更改，请重新预览计划。</p>
        <button v-else type="button" class="action-button action-button--primary"
          :disabled="disabled || !!busy" @click="execute">
          {{ plan.mode === 'report' ? '确认生成完整报告' : '确认执行查询' }}
        </button>
      </template>
      <p v-if="plan.mode === 'report' && plan.status === 'running' && plan.progress != null">
        报告进度 · 已完成 {{ plan.progress }} / 4 个阶段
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
import { executePlan, planTask, refreshPlan, type ProjectPlan } from '@/api/endpoints/planner'

const props = defineProps<{ projectId: string; intent: string; open: boolean; disabled: boolean }>()
defineEmits<{ close: [] }>()
const plan = ref<ProjectPlan>()
const panel = ref<HTMLElement>()
const labels = { ready: '待确认', missing: '资料不足', running: '执行中', done: '执行结束', failed: '执行失败' }
const busy = ref<'' | 'preview' | 'execute' | 'sync'>('')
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

async function run(kind: 'preview' | 'execute' | 'sync') {
  if (busy.value) return
  const prior = plan.value
  if (kind !== 'preview' && !prior) return
  clearTimeout(timer)
  if (kind === 'preview') plan.value = undefined
  busy.value = kind
  problem.value = ''
  const current = new AbortController()
  request = current
  const timeout = setTimeout(() => current.abort(), 30000)
  try {
    const data = kind === 'preview' ? await planTask(props.projectId, props.intent, current.signal)
      : kind === 'execute' ? await executePlan(prior!, current.signal) : await refreshPlan(prior!.plan_id, current.signal)
    if (current !== request) return
    if (data.project_id !== props.projectId || (prior && kind !== 'preview' && data.plan_id !== prior.plan_id)) {
      throw new Error('Plan scope mismatch')
    }
    plan.value = kind === 'sync' && data.status === 'ready' && prior
      ? { ...data, confirmation: prior.confirmation } : data
    uncertain.value = false
  } catch (error) {
    if (current !== request) return
    const rejected = error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 408
    if (rejected) plan.value = undefined
    uncertain.value = !rejected && (uncertain.value || kind === 'execute')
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
function sync() { void run('sync') }
watch(() => props.open, schedule)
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
.project-plan p { margin: 6px 0; }
.project-plan [role=status], .project-plan a { color: var(--c-primary); }
.result { border-top: 1px solid var(--c-line); padding-top: 6px; }
.result p { white-space: pre-wrap; }
.project-plan [role=alert], .demo { color: var(--c-danger, #ab3740); }
</style>
