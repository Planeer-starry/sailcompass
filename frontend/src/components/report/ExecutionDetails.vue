<template>
  <details open class="execution bento-card">
    <summary><AppIcon name="report" />执行记录与发布判断</summary>
    <p v-if="loading" role="status">正在读取任务记录…</p>
    <p v-if="error" role="alert">{{ error }} <button type="button" class="action-button" @click="emit('retry')">重试</button></p>
    <p v-if="data?.recoverable" class="recovery-notice" role="status">
      此次执行已中断 <button type="button" class="action-button" :disabled="busy" @click="emit('recover')">从断点继续</button>
    </p>
    <div v-else-if="task.status === 'running' && data?.cancellable_run" class="stop-run" @keydown.esc="confirmRun = ''">
      <button v-if="confirmRun !== data.cancellable_run" type="button" class="action-button"
        :disabled="busy || stopping" @click="confirmRun = data.cancellable_run">停止生成</button>
      <template v-else>
        <span>保留已完成段落。已发出的模型请求仍可能计费。</span>
        <button type="button" class="action-button" :disabled="stopping" @click="confirmRun = ''">继续生成</button>
        <button type="button" class="action-button confirm-stop" :disabled="busy || stopping" @click="stop">
          {{ stopping ? '正在停止…' : '确认停止' }}
        </button>
      </template>
      <span v-if="stopError" role="alert">{{ stopError }}</span>
    </div>
    <details v-if="data?.stops?.length" class="past-runs">
      <summary>执行中断记录（{{ data.stops.length }}）</summary>
      <p v-for="(event, index) in data.stops" :key="index">{{ evidenceTime(event.at) }} · {{ STAGE_LABELS[event.stage] }}
        · {{ event.reason === 'CANCELLED' ? '用户停止生成' : '执行超时或服务中断' }}</p>
    </details>
    <section aria-label="阶段与模型调用记录">
      <ol class="run-list">
        <li v-for="(stage, index) in stages" :key="stage.section" :data-review="stage.section === 'compliance'">
          <span class="step-number" aria-hidden="true">{{ index + 1 }}</span>
          <details class="run-detail">
            <summary>
              <AppIcon :name="STAGE_ICONS[stage.section]" />
              <strong>{{ STAGE_LABELS[stage.section] }}</strong>
              <span class="run-state" :data-state="stage.state">{{ stateLabel(stage.state, stage.current) }}<template v-if="stage.current?.finished_at"> · {{ duration(stage.current) }}</template></span>
            </summary>
            <p>{{ stage.section === 'compliance' ? '审查前三段的正文与版本' : '生成' + STAGE_LABELS[stage.section] + '段落' }}</p>
            <dl class="run-facts">
              <div><dt>开始</dt><dd>{{ evidenceTime(stage.current?.started_at) }}</dd></div>
              <div><dt>完成</dt><dd>{{ evidenceTime(stage.current?.finished_at) }}</dd></div>
              <div><dt>耗时</dt><dd>{{ duration(stage.current) }}</dd></div>
            </dl>
            <p v-if="stage.current?.input_versions && Object.keys(stage.current.input_versions).length">
              <strong>输入版本</strong> · {{ versionText(stage.current.input_versions) }}
            </p>
            <p v-else-if="stage.section === 'product' && task.info.product"><strong>输入</strong> · {{ task.info.product }}</p>
            <p v-if="stage.current?.output_version"><strong>输出版本</strong> · v{{ stage.current.output_version }}</p>
            <p v-if="stage.auditFindings.length"><strong>审查发现</strong> · {{ stage.auditFindings.length }} 项</p>
            <p><strong>输出摘要</strong> · {{ stage.output || '暂无记录' }}</p>
            <p v-if="stage.current?.error_code === 'TIMEOUT'">模型超时</p>
            <p v-if="stage.current?.demo">演示执行</p>
            <p v-if="stage.calls.length"><strong>模型调用</strong> · {{ stage.calls.length }} 次</p>
            <ul v-if="stage.calls.length">
              <li v-for="(call, callIndex) in stage.calls" :key="callIndex">
                {{ call.capability || '模型' }} · {{ call.status === 'success' ? '成功' : call.status || '未记录' }}
                <span v-if="call.latency_ms != null"> · {{ call.latency_ms }} ms</span>
                <span v-if="call.created_at"> · {{ evidenceTime(call.created_at) }}</span>
              </li>
            </ul>
            <p v-if="stage.section === 'listing' && data?.word_check">
              词库检查 · 规则版本 {{ data.word_check.version }} · 命中 {{ data.word_check.hits?.length ?? 0 }} 项
            </p>
            <p v-else-if="!stage.calls.length && !loading">无调用明细</p>
            <details v-if="stage.runs.length > 1" class="past-runs">
              <summary>历史执行（{{ stage.runs.length - 1 }} 次）</summary>
              <ul>
                <li v-for="(run, runIndex) in stage.runs.slice(1)" :key="run.execution_id || runIndex">
                  {{ evidenceTime(run.started_at) }} → {{ evidenceTime(run.finished_at) }} · {{ duration(run) }}
                  · {{ runStates[run.state] || run.state }}
                  <span v-if="run.phase"> · {{ phaseLabels[run.phase] || run.phase }}</span>
                  <span v-if="run.output_version"> · 输出 v{{ run.output_version }}</span>
                </li>
              </ul>
            </details>
          </details>
        </li>
      </ol>
      <details v-if="opportunityCalls.length" class="review-evidence" aria-label="机会评分调用">
        <summary>机会评分调用 · {{ opportunityCalls.length }} 次（不计入四段流程）</summary>
        <ul>
          <li v-for="(call, index) in opportunityCalls" :key="index">
            {{ call.status === 'success' ? '成功' : call.status === 'error' ? '失败' : call.status || '未记录' }}
            <span v-if="call.latency_ms != null"> · {{ call.latency_ms }} ms</span>
            <span v-if="call.created_at"> · {{ evidenceTime(call.created_at) }}</span>
          </li>
        </ul>
      </details>
    </section>
    <AgentTrace v-if="task.id" :key="task.id + task.status" :id="task.id" />
    <details v-if="data?.review" aria-label="发布判断" class="review-evidence">
      <summary>发布判断 <span>{{ task.compliance_review?.state === 'stale' ? '正文已更新，需重新核验'
        : task.compliance_review?.state !== 'current' && data.review.overall_status === 'PASS' ? '当前版本待核验'
        : reviewLabels[data.review.overall_status] }}</span></summary>
      <p v-if="data.review.rules_version != null">规则库快照版本 {{ data.review.rules_version }}</p>
      <p v-if="data.review.demo">演示数据 · 可用于流程展示</p>
      <ReportEvidence :findings="data.review.findings" :sources="data.review.evidence" />
    </details>
    <AgentAuditCenter v-if="data?.audits?.length" :key="task.id" :task-id="task.id" :task-status="task.status"
      :data="data" :review-state="task.compliance_review?.state" :busy="busy" @recheck="emit('recheck')" @edit="emit('edit', $event)" />
  </details>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import AgentTrace from './AgentTrace.vue'
import { cancelReport, evidenceTime, reviewLabels, type ReportExecution } from '@/api/endpoints/reportExecution'
import type { ReviewSource, Task, TaskSection } from '@/api/endpoints/tasks'
import { deriveSectionStates } from '@/composables/useTaskStream'
import { REPORT_STAGES, STAGE_ICONS, STAGE_LABELS } from '@/data/reportWorkflow'
import AppIcon from '@/components/common/AppIcon.vue'
import ReportEvidence from './ReportEvidence.vue'
import AgentAuditCenter from './AgentAuditCenter.vue'

const props = defineProps<{ task: Task; data?: ReportExecution; error: string; loading: boolean; busy?: boolean }>()
const emit = defineEmits<{ retry: []; recover: []; refresh: []; recheck: []; edit: [source: ReviewSource] }>()
const confirmRun = ref('')
const stopping = ref(false)
const stopError = ref('')

async function stop() {
  const id = confirmRun.value
  if (!id || id !== props.data?.cancellable_run || props.task.status !== 'running' || props.busy || stopping.value) return
  stopping.value = true
  stopError.value = ''
  try {
    const response = await cancelReport(props.task.id, id)
    if (!response.stopped) throw new Error()
    emit('refresh')
  } catch {
    stopError.value = '未能确认停止，请刷新任务状态后重试。'
  } finally {
    confirmRun.value = ''
    stopping.value = false
  }
}
const opportunityCalls = computed(() => props.data?.calls?.filter(call => call.section === 'opportunity_score') ?? [])
const states = { done: '已完成', running: '执行中', failed: '执行中断', waiting: '等待执行' }
const runStates: Record<string, string> = { completed: '已完成', running: '执行中', failed: '执行失败', interrupted: '执行中断' }
const phaseLabels: Record<string, string> = { generate: '生成', repair: '定向修订', revalidate: '依赖更新', 're-audit': '复审', 'human-recheck': '人工发起复审' }

function versionText(versions: NonNullable<ReportExecution['runs'][number]['input_versions']>): string {
  return Object.entries(versions).map(([name, version]) => `${STAGE_LABELS[name as TaskSection]} v${version}`).join(' · ')
}

function stateLabel(state: keyof typeof states, run?: ReportExecution['runs'][number]): string {
  return state === 'running' && run?.state === 'running' && run.phase && run.phase !== 'generate'
    ? `${phaseLabels[run.phase] || '执行'}中` : states[state]
}
function duration(run?: ReportExecution['runs'][number]): string {
  return run?.finished_at != null ? `${Math.max(0, run.finished_at - run.started_at).toFixed(1)} 秒` : '未记录'
}
const stages = computed(() => {
  const status = deriveSectionStates(props.task)
  return REPORT_STAGES.map((section) => {
    const runs = (props.data?.runs ?? []).filter((run) => run.section === section).sort((a, b) => b.started_at - a.started_at)
    const excerpt = (props.task.sections[section] ?? '').split('\n')
      .map((line) => line.trim().replace(/^(?:[-*+]\s+|>\s*)/, ''))
      .find((line) => line && !/^[#|`]/.test(line))
    return { section, state: status[section] ?? 'waiting', runs, current: runs[0],
      calls: (props.data?.calls ?? []).filter((call) => call.section === section),
      auditFindings: (props.data?.audits?.at(-1)?.findings ?? []).filter(finding => finding.source === section),
      output: excerpt && excerpt.length > 125 ? excerpt.slice(0, 125) + '…' : excerpt }
  })
})
</script>

<style scoped>
.execution { padding: var(--bento-padding); min-width: 0; background: var(--c-card); }
summary { cursor: pointer; font-weight: 650; color: var(--c-ink); list-style: none; }
summary::-webkit-details-marker { display: none; }
summary::before {
  content: '';
  display: inline-block;
  width: 6px;
  height: 6px;
  margin: 0 8px 2px 2px;
  border: solid currentColor;
  border-width: 0 1.5px 1.5px 0;
  rotate: -45deg;
}
details[open] > summary::before { rotate: 45deg; }
summary:hover { color: var(--c-primary); }
summary .app-icon { margin-inline: .35em; vertical-align: middle; color: var(--c-primary); }
.run-list { display: grid; gap: 6px; padding: 0; margin: 14px 0 0; list-style: none; }
.run-list > li { position: relative; display: grid; grid-template-columns: 27px minmax(0, 1fr); align-items: start; gap: 10px; }
.run-list > li:not(:last-child)::before { position: absolute; content: ''; inset: 25px auto -7px 13px; width: 1px; background: var(--c-line); }
.step-number { display: grid; place-items: center; width: 27px; height: 27px; margin-top: 8px;
  border-radius: 50%; background: var(--c-selected); color: var(--c-primary); font-size: 12px; font-weight: 700; }
.run-detail { padding: 9px 12px; border: 1px solid var(--c-line); border-radius: var(--r-control); min-width: 0; }
[data-review="true"] .run-detail { border-color: var(--c-primary); background: var(--c-selected); }
.run-detail[open] { border-color: var(--c-primary); }
.run-state { float: inline-end; padding-inline-start: 6px; font-size: 12px; font-weight: 550; color: var(--c-ink-2); }
.run-state[data-state="done"] { color: var(--c-green); }
.run-state[data-state="failed"] { color: var(--c-red); }
.run-detail p, .run-detail ul { font-size: var(--fs-body); margin: 8px 0; overflow-wrap: anywhere; }
.run-facts { display: flex; flex-wrap: wrap; gap: 8px 18px; margin: 6px 0; font-size: var(--fs-body); }
.run-facts dt { color: var(--c-ink-2); }
.run-facts dd { margin: 2px 0 0; }
.past-runs { margin: 8px 0 0; }
.stop-run { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; font-size: var(--fs-body); }
.stop-run [role="alert"], .stop-run .confirm-stop { color: var(--c-red); }
.review-evidence { border-top: 1px solid var(--c-line); margin-top: 14px; padding-top: 12px; }
.review-evidence summary span { margin-inline-start: 8px; color: var(--c-primary); font-size: 13px; }
.review-evidence p { margin: 5px 0; }

@media (prefers-reduced-motion: no-preference) {
  summary { transition: color var(--motion-fast); }
  summary::before { transition: rotate 250ms var(--ease-arrive); }
  .run-detail { transition: border-color var(--motion-fast), background-color var(--motion-fast); }


  @supports selector(::details-content) and (interpolate-size: allow-keywords) {
    details { interpolate-size: allow-keywords; }
    details::details-content {
      block-size: 0;
      opacity: 0;
      overflow: clip;
      transition: block-size 270ms var(--ease-arrive), opacity 205ms var(--ease-arrive),
        content-visibility 270ms allow-discrete;
    }
    details[open]::details-content { block-size: auto; opacity: 1; }
  }
}
</style>

