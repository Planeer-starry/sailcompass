<template>
  <section class="status-summary" aria-label="报告状态摘要">
    <div class="status-grid bento-card" aria-live="polite">
      <div><span>Agent 执行</span><strong>{{ executionLabel }}</strong><small v-if="executionDetail">{{ executionDetail }}</small></div>
      <div><span>合规审查</span><strong :data-verdict="verdict">{{ reviewText }}</strong><small v-if="verdict">{{ verdict }}</small></div>
      <div><span>最终报告</span><strong :data-verdict="verdict === 'BLOCKED' ? verdict : undefined">{{ releaseText }}</strong></div>
    </div>
    <div class="risk-summary bento-card">
      <h2>合规风险摘要</h2>
      <div class="risk-summary-body">
        <dl class="risk-metrics">
          <div v-for="metric in metrics" :key="metric.label" :data-level="metric.level">
            <dt>{{ metric.label }}</dt><dd>{{ available ? metric.count : '—' }}</dd>
          </div>
        </dl>
        <button v-if="pending" type="button" class="action-button" @click="emit('locate')">
          处理 {{ pending }} 项红黄风险 <AppIcon name="arrow" />
        </button>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'
import { reviewLabels, type ReviewStatus } from '@/api/endpoints/reportExecution'
import type { ComplianceRow, Task } from '@/api/endpoints/tasks'
import { deriveSectionStates } from '@/composables/useTaskStream'
import { reportStages } from '@/data/reportWorkflow'

const props = defineProps<{ task: Task; rows: ComplianceRow[]; ready: boolean; pending: number;
  verdict?: ReviewStatus; releaseText: string; stale?: boolean }>()
const emit = defineEmits<{ locate: [] }>()

const available = computed(() => props.rows.length > 0 || Boolean(props.verdict)
  || (props.task.workflow_version !== 2 && props.ready && Boolean(props.task.sections.compliance?.trim())))
const executionLabel = computed(() => props.task.status === 'done' ? '执行完成'
  : props.task.status === 'failed' ? '执行中断' : '等待或执行中')
const executionDetail = computed(() => {
  const stages = reportStages(props.task.workflow_version)
  const states = deriveSectionStates(props.task)
  return `${stages.filter((stage) => states[stage] === 'done').length} / ${stages.length} 段已完成`
})
const reviewText = computed(() => props.stale ? '待重新核验' : props.verdict ? reviewLabels[props.verdict] : '待检查 / 未知')
const metrics = computed<{ label: string; count: number; level?: string }[]>(() => [
  { label: '风险总数', count: props.rows.length },
  ...[{ label: '高风险', level: '红' }, { label: '中风险', level: '黄' }, { label: '低风险', level: '绿' }]
    .map((entry) => ({ ...entry, count: props.rows.filter((row) => row.risk_level === entry.level).length })),
  { label: '需人工核实', count: props.rows.filter((row) => row.need_verify === '是').length },
])
</script>

<style scoped>
.status-summary { display: grid; gap: var(--sp-3); }
.status-grid, .risk-summary { padding: clamp(13px, 2vw, 20px); background: var(--c-card); }
.status-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }
.status-grid > div { display: grid; align-content: start; gap: 4px; padding-inline: clamp(8px, 2vw, 20px); }
.status-grid > div:first-child { padding-inline-start: 0; }
.status-grid > div + div { border-inline-start: 1px solid var(--c-line); }
.status-grid :is(span, small), .risk-metrics dt { color: var(--c-ink-2); font-size: 12px; }
.status-grid strong { overflow-wrap: anywhere; font-size: clamp(14px, 1.4vw, 18px); }
.status-grid strong[data-verdict="PASS"] { color: var(--c-green); }
.status-grid strong[data-verdict="BLOCKED"] { color: var(--c-red); }
.status-grid strong:is([data-verdict="WARNING"], [data-verdict="NEEDS_REVIEW"]) { color: var(--c-yellow); }
.risk-summary h2 { font-size: 16px; margin: 0 0 10px; }
.risk-summary-body { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 20px; }
.risk-metrics { flex: 1 1 280px; display: grid; gap: 8px; grid-template-columns: repeat(5, minmax(0, 1fr)); margin: 0; }
.risk-metrics > div { min-width: 0; }
.risk-metrics dd { margin: 2px 0 0; font-weight: 720; font-size: clamp(20px, 2vw, 26px); font-variant-numeric: tabular-nums; }
[data-level="红"] dd { color: var(--c-red); }
[data-level="黄"] dd { color: var(--c-yellow); }
[data-level="绿"] dd { color: var(--c-green); }
@media (max-width: 430px) {
  .status-grid > div:last-child { padding-inline-end: 0; }
  .risk-metrics { grid-template-columns: repeat(4, minmax(0, 1fr)) minmax(0, 1.2fr); }
  .risk-metrics dt { font-size: 11px; }
}
</style>

