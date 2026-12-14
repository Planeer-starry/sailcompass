<template>
  <section ref="rootEl" class="compliance bento-card" aria-label="合规体检">
    <h2>合规风险明细 <span>{{ rows.length }} 项</span></h2>
    <div v-if="pendingCount > 0" class="pending-bar" role="status">
      <span class="pending-text">还有 {{ pendingCount }} 项红黄风险待处理</span>
      <button type="button" class="action-button locate-btn" @click="locateFirst">定位首项 <AppIcon name="arrow" /></button>
    </div>
    <div class="risk-filters">
      <label>
        <span>搜索风险</span>
        <input v-model="query" type="search" placeholder="风险名称或依据" />
      </label>
      <FieldSelect v-model="level" label="风险等级" :options="levels" />
      <FieldSelect v-model="status" label="处理状态筛选" :options="statuses" />
    </div>
    <p v-if="!filtered.length" class="filter-empty" role="status">没有符合筛选条件的风险项。</p>
    <table v-else class="compliance-table" role="table" aria-label="合规风险明细">
      <thead role="rowgroup">
        <tr role="row">
          <th scope="col" role="columnheader">风险项</th>
          <th scope="col" role="columnheader">等级</th>
          <th scope="col" role="columnheader">风险说明</th>
          <th scope="col" role="columnheader">处理状态</th>
        </tr>
      </thead>
      <tbody role="rowgroup">
        <template v-for="row in visibleRows" :key="row.row_key">
          <tr class="risk-row" role="row" :class="rowClass(row)">
            <th scope="row" role="rowheader" class="col-item">
              <button type="button" class="risk-toggle" :data-risk-row="row.row_key"
                :aria-expanded="expanded === row.row_key" @click="expanded = expanded === row.row_key ? '' : row.row_key">
                <AppIcon name="chevron" /> {{ row.item || '未命名风险项' }}
              </button>
            </th>
            <td role="cell" class="col-level">
              <span class="level-badge" :aria-label="`风险等级：${row.risk_level || '未标注'}`">{{ levelName(row.risk_level) }}</span>
            </td>
            <td role="cell" class="cell-text"><span>{{ conciseBasis(row) }}</span></td>
            <td role="cell" class="col-status">
              <ComplianceStatusSelect :row="row" :disabled="Boolean(updatingKey)" @change-status="changeStatus" />
            </td>
          </tr>
          <tr v-show="expanded === row.row_key" class="detail-row" role="row">
            <td colspan="4" role="cell">
              <dl class="risk-details">
                <div class="detail-wide"><dt>规则依据</dt><dd class="basis-text">{{ basisText(row) }}</dd></div>
                <div><dt>报告目标平台</dt><dd>{{ platform || '未记录' }}</dd></div>
                <div><dt>规则适用平台</dt><dd>未单独记录</dd></div>
                <div><dt>需人工核实</dt><dd>{{ row.need_verify || '未标注' }}</dd></div>
                <div class="detail-wide"><dt>整改建议</dt><dd>{{ row.action || '未提供' }}</dd></div>
                <div class="detail-wide">
                  <dt>相关内容、理由与来源</dt>
                  <dd v-if="expanded === row.row_key">
                    <ReportEvidence :findings="relatedFindings(row)" :sources="relatedSources(row)" />
                  </dd>
                </div>
              </dl>
              <ManualProcessing v-if="taskId && expanded === row.row_key" class="manual-panel"
                :task-id="taskId" :row-key="row.row_key" :row-name="row.item" :disabled="Boolean(updatingKey)" />
            </td>
          </tr>
        </template>
      </tbody>
    </table>
    <nav v-if="pageCount > 1" class="risk-pages" aria-label="风险明细分页">
      <button type="button" class="action-button" :disabled="page <= 1" @click="page--">上一页</button>
      <span role="status">第 {{ page }} / {{ pageCount }} 页 · {{ filtered.length }} 项</span>
      <button type="button" class="action-button" :disabled="page >= pageCount" @click="page++">下一页</button>
    </nav>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { ComplianceStatus } from '@/api/endpoints/compliance'
import type { ReportFinding, RuleEvidence } from '@/api/endpoints/reportExecution'
import type { ComplianceRow } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import ReportEvidence from '@/components/report/ReportEvidence.vue'
import { isPendingComplianceRisk } from '@/data/complianceRisk'
import ComplianceStatusSelect from './ComplianceStatusSelect.vue'
import ManualProcessing from './ManualProcessing.vue'

const props = defineProps<{ rows: ComplianceRow[]; pending?: number; updatingKey?: string | null;
  taskId?: string; platform?: string; findings?: ReportFinding[]; sources?: RuleEvidence[] }>()
const emit = defineEmits<{ 'change-status': [rowKey: string, status: ComplianceStatus] }>()
const rootEl = ref<HTMLElement | null>(null)
const query = ref('')
const level = ref('')
const status = ref('')
const expanded = ref('')
const page = ref(1)
const pageSize = 8
const levels = [{ value: '', label: '全部等级' }, ...['红', '黄', '绿'].map((value) => ({ value, label: levelName(value) }))]
const statuses = [{ value: '', label: '全部状态' }, ...['待处理', '已整改', '不适用', '已确认'].map((value) => ({ value, label: value }))]
const pendingCount = computed(() => props.pending ?? props.rows.filter(isPendingComplianceRisk).length)
const filtered = computed(() => {
  const term = query.value.trim().toLocaleLowerCase()
  return props.rows.filter((row) => (!level.value || row.risk_level === level.value)
    && (!status.value || row.action_status === status.value)
    && (!term || [row.item, row.basis, row.action].some((text) => text?.toLocaleLowerCase().includes(term))))
})
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize)))
const visibleRows = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))
watch([query, level, status], () => { page.value = 1; expanded.value = '' })
watch(pageCount, (count) => { page.value = Math.min(page.value, count) })

function levelName(value: string): string {
  return ({ 红: '高风险', 黄: '中风险', 绿: '低风险' })[value as '红' | '黄' | '绿'] ?? (value || '未标注')
}
function basisText(row: ComplianceRow): string {
  return row.basis?.trim() || '尚无可核实依据'
}
function conciseBasis(row: ComplianceRow): string {
  const text = basisText(row)
  return text.length > 86 ? text.slice(0, 86) + '…' : text
}
function rowClass(row: ComplianceRow): string {
  return ({ 红: 'row-red', 黄: 'row-yellow', 绿: 'row-green' })[row.risk_level as '红' | '黄' | '绿'] || ''
}
function relatedFindings(row: ComplianceRow): ReportFinding[] {
  const label = row.basis ? `${row.item} · ${row.basis}` : row.item
  return (props.findings ?? []).filter((finding) => finding.source === 'compliance'
    && (finding.basis === Array.from(label).slice(0, 220).join('') || (row.basis && finding.quote === row.basis)))
}
function relatedSources(row: ComplianceRow): RuleEvidence[] {
  return (props.sources ?? []).filter((source) => source.value && row.basis?.includes(source.value))
}
function changeStatus(rowKey: string, newStatus: ComplianceStatus): void {
  emit('change-status', rowKey, newStatus)
}
async function locate(row: ComplianceRow | undefined, details = false): Promise<boolean> {
  if (!row) return false
  query.value = ''
  level.value = ''
  status.value = ''
  await nextTick()
  page.value = Math.floor(props.rows.indexOf(row) / pageSize) + 1
  if (details) expanded.value = row.row_key
  await nextTick()
  const key = details ? 'riskRow' : 'rowKey'
  const target = [...(rootEl.value?.querySelectorAll<HTMLButtonElement>('button') ?? [])]
    .find((button) => button.dataset[key] === row.row_key)
  target?.scrollIntoView?.({ block: 'center' })
  target?.focus({ preventScroll: true })
  return Boolean(target)
}
function locateFirst(): Promise<boolean> {
  return locate(props.rows.find(isPendingComplianceRisk))
}
function locateReview(): Promise<boolean> {
  const needsReview = props.rows.filter((row) => row.need_verify === '是')
  return locate(needsReview.find((row) => row.action_status === '待处理') ?? needsReview[0], true)
}
defineExpose({ locateFirst, locateReview })
</script>

<style scoped>
.compliance { display: grid; gap: var(--sp-3); padding: var(--bento-padding); container-type: inline-size; background: var(--c-card); }
.compliance h2 { margin: 0; font-size: 17px; }
.compliance h2 span { color: var(--c-ink-2); font-size: 13px; font-weight: 500; margin-inline-start: 5px; }
.pending-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px; padding: 7px 12px;
  border-inline-start: 3px solid var(--c-yellow); border-radius: var(--r-control); background: var(--c-yellow-bg); color: var(--c-yellow); }
.locate-btn { min-height: 34px; }
.risk-filters { display: grid; grid-template-columns: minmax(0, 1.6fr) repeat(2, minmax(0, 1fr)); gap: 8px; align-items: end; }
.risk-filters label { display: grid; gap: 4px; font-size: 12px; color: var(--c-ink-2); }
.risk-filters label input { width: 100%; min-height: 42px; padding: 8px 10px; border: 1px solid var(--c-input-line);
  border-radius: var(--r-control); color: var(--c-ink); background: var(--c-card); font: inherit; font-size: var(--fs-body); }
.filter-empty { padding: 15px 0; color: var(--c-ink-2); }
.compliance-table { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: var(--fs-body); }
.compliance-table :is(th, td) { text-align: start; padding: 10px 8px; overflow-wrap: anywhere; vertical-align: middle; }
.compliance-table thead { background: var(--c-selected); color: var(--c-ink-2); }
.compliance-table thead th:nth-child(1) { width: 29%; }
.compliance-table thead th:nth-child(2) { width: 14%; }
.compliance-table thead th:nth-child(4) { width: 22%; }
.compliance-table tbody tr { border-bottom: 1px solid var(--c-line); }
.risk-toggle { display: inline-flex; align-items: flex-start; gap: 4px; border: 0; padding: 4px 0; background: none;
  color: var(--c-primary); font: inherit; font-weight: 650; text-align: start; cursor: pointer; }
.risk-toggle .app-icon { flex: none; margin-top: 2px; }
.risk-toggle[aria-expanded="true"] .app-icon { rotate: 90deg; }
.level-badge { display: inline-block; padding: 4px 7px; border-radius: 6px; font-size: 12px; white-space: nowrap;
  color: var(--c-ink-2); background: var(--c-selected); }
.row-red .level-badge { color: var(--c-red); background: var(--c-red-bg); }
.row-yellow .level-badge { color: var(--c-yellow); background: var(--c-yellow-bg); }
.row-green .level-badge { color: var(--c-green); background: var(--c-green-bg); }
.detail-row { background: var(--c-selected); }
.risk-details { margin: 0; padding: 4px 6px; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.detail-wide { grid-column: 1 / -1; }
.risk-details dt { font-weight: 650; color: var(--c-ink); }
.risk-details dd { margin: 4px 0 0; color: var(--c-ink-2); }
.manual-panel { margin: 10px 6px 4px; }
.risk-pages { display: flex; min-width: 0; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 5px 10px; font-size: 13px; }
@container (max-width: 550px) {
  .risk-filters { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .risk-filters label { grid-column: 1 / -1; }
  .compliance-table, .compliance-table tbody { display: block; }
  .compliance-table thead { position: absolute; overflow: hidden; clip-path: inset(50%); width: 1px; height: 1px; }
  .compliance-table .risk-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: start; gap: 0 8px; padding: 7px 0; }
  .col-item, .cell-text { min-width: 0; }
  .col-status { grid-column: 1 / -1; justify-self: start; min-width: min(125px, 100%); }
  .cell-text { grid-column: 1 / -1; }
  .compliance-table .risk-row > * { padding: 4px 0; }
  .detail-row, .detail-row td { display: block; }
  .detail-row[style*="display: none"] { display: none; }
}
</style>
