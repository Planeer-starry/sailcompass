<template>
  <section ref="rootEl" class="compliance bento-card" aria-label="合规体检">
    <div v-if="pendingCount > 0" class="pending-bar" role="status" aria-live="polite">
      <span class="pending-text">还有 {{ pendingCount }} 项红黄风险待处理</span>
      <button type="button" class="locate-btn" @click="locateFirst">定位首项 <AppIcon name="arrow" /></button>
    </div>

    <div class="table-wrap">
      <table class="compliance-table">
        <caption class="table-caption">
          合规体检明细（{{ rows.length }} 项）
        </caption>
        <thead>
          <tr>
            <th scope="col">风险项</th>
            <th scope="col">等级</th>
            <th scope="col">依据</th>
            <th scope="col">整改建议</th>
            <th scope="col">需人工核实</th>
            <th scope="col">处理状态</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.row_key" :class="rowClass(row)">
            <th scope="row" class="col-item">{{ row.item || '未命名风险项' }}</th>
            <td><span class="level-badge" :aria-label="`风险等级：${row.risk_level || '未标注'}`">{{ row.risk_level || '—' }}</span></td>
            <td>
              <details class="basis">
                <summary class="basis-toggle">查看依据</summary>
                <p class="basis-text">{{ basisText(row) }}</p>
              </details>
            </td>
            <td class="cell-text">{{ row.action || '—' }}</td>
            <td class="cell-text">{{ row.need_verify || '—' }}</td>
            <td>
              <select
                class="status-select"
                :aria-label="`处理状态：${row.item || '未命名风险项'}`"
                :data-row-key="row.row_key"
                :value="row.action_status"
                :disabled="updatingKey === row.row_key"
                @change="onChange(row, $event)"
              >
                <option v-for="status in STATUSES" :key="status" :value="status">{{ status }}</option>
              </select>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <ul class="cards">
      <li v-for="row in rows" :key="row.row_key" class="card-item">
        <ComplianceCard
          :row="row"
          :disabled="updatingKey === row.row_key"
          @change-status="onCardChange"
        />
      </li>
    </ul>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { ComplianceStatus } from '@/api/endpoints/compliance'
import type { ComplianceRow } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import ComplianceCard from './ComplianceCard.vue'

const STATUSES: ComplianceStatus[] = ['待处理', '已整改', '不适用', '已确认']
const RISKY_LEVELS = ['红', '黄']
const PENDING_STATUS = '待处理'

const props = defineProps<{
  rows: ComplianceRow[]
  pending?: number
  updatingKey?: string | null
}>()
const emit = defineEmits<{ (e: 'change-status', rowKey: string, status: ComplianceStatus): void }>()

const rootEl = ref<HTMLElement | null>(null)

/** 未传 pending 时按“红黄 + 待处理”现算，与 store.pendingCount 口径一致。 */
const pendingCount = computed(
  () =>
    props.pending ??
    props.rows.filter(
      (row) => RISKY_LEVELS.includes(row.risk_level) && row.action_status === PENDING_STATUS,
    ).length,
)

function basisText(row: ComplianceRow): string {
  return row.basis.trim() || '尚无可核实依据'
}

function rowClass(row: ComplianceRow): string {
  if (row.risk_level.includes('红')) return 'row-red'
  if (row.risk_level.includes('黄')) return 'row-yellow'
  return ''
}

function onChange(row: ComplianceRow, event: Event): void {
  emit('change-status', row.row_key, (event.target as HTMLSelectElement).value as ComplianceStatus)
}

function onCardChange(rowKey: string, status: ComplianceStatus): void {
  emit('change-status', rowKey, status)
}

/** 滚动并聚焦首条未处理行；宽/窄屏各渲染一份 select，取实际可见的那个。 */
function locateFirst(): void {
  const first = props.rows.find(
    (row) => RISKY_LEVELS.includes(row.risk_level) && row.action_status === PENDING_STATUS,
  )
  if (!first) return
  const candidates = Array.from(
    rootEl.value?.querySelectorAll<HTMLSelectElement>('select[data-row-key]') ?? [],
  ).filter((select) => select.dataset.rowKey === first.row_key)
  const target = candidates.find((select) => select.getClientRects().length > 0) ?? candidates[0]
  if (!target) return
  if (typeof target.scrollIntoView === 'function') {
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    target.scrollIntoView({ block: 'center', behavior: reducedMotion ? 'auto' : 'smooth' })
  }
  target.focus({ preventScroll: true })
}

defineExpose({ locateFirst })
</script>

<style scoped>
.compliance {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  container-type: inline-size;
}

.pending-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0 var(--sp-2);
  padding: 2px var(--sp-3);
  border-inline-start: 3px solid var(--c-yellow);
  border-radius: var(--r-control);
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.locate-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 36px;
  padding: 0 var(--sp-2);
  border: 0;
  border-radius: var(--r-control);
  background: transparent;
  color: var(--c-yellow);
  font: inherit;
  font-weight: 650;
  cursor: pointer;
}
.locate-btn .app-icon { width: 14px; height: 14px; }
.locate-btn:hover { background: var(--c-card); }

.locate-btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.table-wrap {
  display: none;
  overflow-x: auto;
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.compliance-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.table-caption {
  padding: var(--sp-2) var(--sp-3);
  color: var(--c-ink-2);
  text-align: left;
}

.compliance-table th,
.compliance-table td {
  padding: var(--sp-2) var(--sp-3);
  border-top: 1px solid var(--c-line);
  text-align: left;
  vertical-align: top;
  overflow-wrap: anywhere;
}

.compliance-table thead th {
  color: var(--c-ink-2);
  font-weight: normal;
  white-space: nowrap;
}

.col-item {
  color: var(--c-ink);
  font-weight: normal;
}

.cell-text {
  color: var(--c-ink);
}

.level-badge {
  display: inline-block;
  padding: var(--sp-1) var(--sp-2);
  border-radius: var(--r-control);
  background: var(--c-selected);
  color: var(--c-ink-2);
}

.row-red .level-badge {
  background: var(--c-red-bg);
  color: var(--c-red);
}

.row-yellow .level-badge {
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
}

.basis-toggle {
  color: var(--c-primary);
  cursor: pointer;
}

.basis-text {
  margin: var(--sp-2) 0 0;
  color: var(--c-ink-2);
}

.status-select {
  width: 100%;
  min-height: var(--h-control);
  padding: 0 var(--sp-2);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-size: var(--fs-body);
}

.status-select:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.cards {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

@container (min-width: 860px) {
  .table-wrap {
    display: block;
  }

  .cards {
    display: none;
  }
}
</style>
