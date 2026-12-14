<template>
  <section class="status-summary bento-card" aria-label="报告状态摘要">
    <div class="summary-layout">
      <div class="status-grid" aria-live="polite">
        <div>
          <span>Agent 执行</span>
          <strong :class="{ 'is-error': task.status === 'failed' }">{{ executionLabel }}</strong>
          <button v-if="serial" type="button" class="audit-link" @click="emit('trace')">
            {{ executionDetail }} <AppIcon name="arrow" />
          </button>
          <small v-else>{{ executionDetail }}</small>
        </div>
        <div>
          <span>合规审查</span>
          <strong :data-verdict="stale ? 'NEEDS_REVIEW' : verdict">{{ reviewText }}</strong>
          <small>{{ reviewScope }}</small>
        </div>
        <div>
          <span>当前报告</span>
          <strong :data-verdict="verdict === 'BLOCKED' && !stale ? verdict : undefined">{{ releaseText }}</strong>
          <small>{{ task.demo ? '仅供流程演示' : '不代表平台批准' }}</small>
        </div>
      </div>
      <div class="risk-summary">
        <div class="risk-summary-head">
          <h2>{{ stale ? '上次核验风险' : '合规风险' }} <b>{{ available ? rows.length : '—' }}</b> 项</h2>
          <button v-if="pending && !stale && ready" type="button" class="risk-link" @click="emit('locate')">
            处理 {{ pending }} 项红黄风险 <AppIcon name="arrow" />
          </button>
          <button v-else-if="serial && ready" type="button" class="risk-link" @click="emit('review')">
            {{ stale ? '查看核验要求' : '查看核验明细' }} <AppIcon name="arrow" />
          </button>
        </div>
        <div class="risk-spectrum" aria-hidden="true">
          <span v-for="entry in visibleLevels" :key="entry.level"
            :data-level="entry.level" :style="{ flexGrow: entry.count }"></span>
        </div>
        <dl class="risk-metrics">
          <div v-for="metric in metrics" :key="metric.label" :data-level="metric.level">
            <dt>{{ metric.label }}</dt>
            <dd>{{ available ? metric.count : '—' }}</dd>
          </div>
        </dl>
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
import { hasCurrentReview, isSerialWorkflow, reportStages } from '@/data/reportWorkflow'

const props = defineProps<{ task: Task; rows: ComplianceRow[]; ready: boolean; pending: number;
  verdict?: ReviewStatus; releaseText: string; stale?: boolean; loading?: boolean; error?: boolean }>()
const emit = defineEmits<{ locate: []; trace: []; review: [] }>()

const serial = computed(() => isSerialWorkflow(props.task.workflow_version))
const available = computed(() => props.rows.length > 0 || (!props.stale && Boolean(props.verdict))
  || (!serial.value && props.ready && Boolean(props.task.sections.compliance?.trim())))
const executionLabel = computed(() => props.task.status === 'done' ? '执行完成'
  : props.task.status === 'failed' ? '执行中断' : '正在执行')
const executionDetail = computed(() => {
  const stages = reportStages(props.task.workflow_version)
  const states = deriveSectionStates(props.task)
  return `${stages.filter((stage) => states[stage] === 'done').length} / ${stages.length} 段已完成`
})
const reviewText = computed(() => {
  if (props.stale) return '待重新核验'
  if (props.error) return '读取失败'
  if (props.loading) return '正在读取'
  if (props.verdict) return reviewLabels[props.verdict]
  return serial.value ? '等待核验' : '旧版流程'
})
const reviewScope = computed(() => {
  if (!serial.value) return '按风险明细审阅'
  if (props.stale) return '正文已更新'
  return hasCurrentReview(props.task.compliance_review) ? '已核对三段正文' : '待核对三段正文'
})
const levels = [{ label: '高风险', level: '红' }, { label: '中风险', level: '黄' }, { label: '低风险', level: '绿' }]
const metrics = computed(() => {
  const known = levels.map((entry) => ({ ...entry, count: props.rows.filter((row) => row.risk_level === entry.level).length }))
  const other = props.rows.length - known.reduce((total, item) => total + item.count, 0)
  if (other > 0) known.push({ label: '未分级', level: '其他', count: other })
  return [...known, { label: '需核实', level: '', count: props.rows.filter((row) => row.need_verify === '是').length }]
})
const visibleLevels = computed(() => metrics.value.filter((metric) => metric.level && metric.count > 0))
</script>

<style scoped>
.status-summary { min-width: 0; container-type: inline-size; }
.summary-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.36fr) minmax(0, 1fr);
  gap: clamp(16px, 2.4cqi, 28px);
  padding: 14px clamp(16px, 2.2cqi, 28px);
  align-items: center;
}
.status-grid { display: grid; grid-template-columns: 1fr 1fr 1.1fr; }
.status-grid > div { min-width: 0; display: grid; justify-items: start; align-content: start; gap: 3px; }
.status-grid > div + div { border-inline-start: 1px solid var(--c-line); padding-inline-start: clamp(8px, 1.8cqi, 24px); }
.status-grid :is(span, small), .risk-metrics dt { color: var(--c-ink-2); font-size: 12px; line-height: 18px; }
.status-grid strong { overflow-wrap: anywhere; font-size: clamp(15px, 1.75cqi, 18px); line-height: 1.42; }
.status-grid strong[data-verdict="PASS"] { color: var(--c-green); }
.status-grid strong[data-verdict="BLOCKED"], .status-grid .is-error { color: var(--c-red); }
.status-grid strong:is([data-verdict="WARNING"], [data-verdict="NEEDS_REVIEW"]) { color: var(--c-yellow); }
.risk-summary { min-width: 0; display: grid; gap: 8px; }
.risk-summary-head, .risk-metrics { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 3px 8px; }
.risk-summary h2 { font-size: 14px; margin: 0; font-weight: 600; }
.risk-summary h2 b { margin-inline: 3px; font-size: 17px; font-variant-numeric: tabular-nums; }
.audit-link, .risk-link {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  border: 0;
  border-radius: 6px;
  font: inherit;
  color: var(--c-primary);
  cursor: pointer;
}
.audit-link { margin-block: -6px; padding: 6px 0; background: none; font-size: 12px; line-height: 18px; }
.risk-link { margin-block: -4px; padding: 4px 8px; background: var(--c-selected); font-size: 13px; font-weight: 650; }
.audit-link:hover, .risk-link:hover { text-decoration: underline; }
button:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.risk-spectrum { display: flex; gap: 3px; height: 7px; border-radius: 6px; overflow: hidden; }
.risk-spectrum:empty { background: var(--c-line); }
.risk-spectrum span { flex: 0 1 0; background: var(--glacier-muted); }
.risk-metrics { margin: 0; }
.risk-metrics > div { display: flex; align-items: center; gap: 5px; white-space: nowrap; }
.risk-metrics dd { margin: 0; font-weight: 700; font-size: 14px; font-variant-numeric: tabular-nums; }
[data-level="红"] { --level-color: #cc5361; --level-text: var(--c-red); }
[data-level="黄"] { --level-color: #eda740; --level-text: var(--c-yellow); }
[data-level="绿"] { --level-color: #3b9f89; --level-text: var(--c-green); }
[data-level="其他"] { --level-color: var(--glacier-muted); }
.risk-spectrum [data-level], .risk-metrics [data-level]:not([data-level=""])::before { background: var(--level-color); }
.risk-metrics [data-level]:not([data-level=""])::before { content: ''; width: 7px; height: 7px; border-radius: 50%; }
.risk-metrics dd { color: var(--level-text, var(--c-ink)); }
@container (max-width: 765px) {
  .summary-layout { grid-template-columns: minmax(0, 1fr); gap: 12px; padding: 14px; }
  .risk-summary { border-top: 1px solid var(--c-line); padding-top: 10px; }
}
@container (max-width: 435px) {
  .summary-layout { padding: 12px; }
  .status-grid strong { font-size: 13px; }
  .status-grid small, .audit-link, .risk-metrics dt { font-size: 11px; }
  .status-grid .app-icon { display: none; }
  .risk-metrics > div { gap: 3px; }
  .risk-link { font-size: 12px; }
}
</style>
