<template>
  <article class="compliance-card" :class="levelClass">
    <header class="card-head">
      <h3 class="risk-item">{{ row.item || '未命名风险项' }}</h3>
      <span class="level-badge" :aria-label="`风险等级：${row.risk_level || '未标注'}`">{{ row.risk_level || '—' }}</span>
    </header>

    <details class="card-basis">
      <summary class="basis-toggle">查看依据</summary>
      <p class="basis-text">{{ basisText }}</p>
    </details>

    <dl class="card-fields">
      <dt>整改建议</dt>
      <dd>{{ row.action || '—' }}</dd>
      <dt>需人工核实</dt>
      <dd>{{ row.need_verify || '—' }}</dd>
    </dl>

    <div class="card-status">
      <span class="status-label">处理状态</span>
      <ComplianceStatusSelect :row="row" :disabled="disabled" @change-status="(key, status) => emit('change-status', key, status)" />
    </div>
  </article>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { ComplianceStatus } from '@/api/endpoints/compliance'
import type { ComplianceRow } from '@/api/endpoints/tasks'
import ComplianceStatusSelect from './ComplianceStatusSelect.vue'

const props = defineProps<{ row: ComplianceRow; disabled?: boolean }>()
const emit = defineEmits<{ (e: 'change-status', rowKey: string, status: ComplianceStatus): void }>()

const basisText = computed(() => props.row.basis.trim() || '尚无可核实依据')
const levelClass = computed(() => {
  if (props.row.risk_level.includes('红')) return 'level-red'
  if (props.row.risk_level.includes('黄')) return 'level-yellow'
  return 'level-ok'
})

</script>

<style scoped>
.compliance-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-3) var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-left: 4px solid var(--c-line);
  border-radius: var(--r-card);
}

.compliance-card.level-red {
  border-left-color: var(--c-red);
}

.compliance-card.level-yellow {
  border-left-color: var(--c-yellow);
}

.compliance-card.level-ok {
  border-left-color: var(--c-green);
}

.card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--sp-3);
}

.risk-item {
  margin: 0;
  min-width: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
  overflow-wrap: anywhere;
}

.level-badge {
  flex: 0 0 auto;
  padding: var(--sp-1) var(--sp-2);
  border-radius: var(--r-control);
  background: var(--c-selected);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.level-red .level-badge {
  background: var(--c-red-bg);
  color: var(--c-red);
}

.level-yellow .level-badge {
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
}

.level-ok .level-badge {
  background: var(--c-green-bg);
  color: var(--c-green);
}

.card-basis {
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  padding: var(--sp-2) var(--sp-3);
}

.basis-toggle {
  color: var(--c-primary);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  cursor: pointer;
}

.basis-text {
  margin: var(--sp-2) 0 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.card-fields {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: var(--sp-1) var(--sp-3);
  margin: 0;
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.card-fields dt {
  color: var(--c-ink-2);
}

.card-fields dd {
  margin: 0;
  color: var(--c-ink);
  overflow-wrap: anywhere;
}

.card-status {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: var(--sp-3);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.status-label {
  color: var(--c-ink-2);
}

</style>
