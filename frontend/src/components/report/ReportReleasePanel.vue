<template>
  <section class="gate-card bento-card" :data-gate="release.state">
    <header class="review-head">
      <span class="review-icon"><AppIcon name="shield" /></span>
      <div>
        <h2 id="review-panel-title">审阅与导出</h2>
        <p role="status">{{ release.label }}</p>
      </div>
      <button type="button" class="action-button review-toggle" :aria-expanded="expanded"
        aria-controls="report-review-tools" @click="emit('toggle')">
        {{ expanded ? '收起操作' : '展开操作' }} <AppIcon name="chevron" />
      </button>
    </header>
    <ul class="gate-checks" aria-label="当前版导出条件">
      <li v-if="serial" :data-ok="!complianceBlock">
        <AppIcon :name="complianceBlock ? 'alert' : 'check'" />
        <span>前三段版本</span>
        <button type="button" @click="emit('review')">
          {{ complianceBlock ? '待核验' : '已核验' }} <AppIcon name="chevron" />
        </button>
      </li>
      <li :data-ok="pending === 0 && !complianceBlock && !pendingMismatch">
        <AppIcon :name="pending || complianceBlock || pendingMismatch ? 'alert' : 'check'" />
        <span>红黄风险</span>
        <span v-if="complianceBlock || pendingMismatch">{{ pendingMismatch ? '需刷新' : '待核验' }}</span>
        <button v-else-if="pending" type="button" @click="emit('locate')">
          {{ pending }} 项待处理 <AppIcon name="chevron" />
        </button>
        <span v-else>{{ redYellowCount ? '全部已处理' : '无待处理项' }}</span>
      </li>
      <li v-if="serial" :data-ok="accepted">
        <AppIcon :name="accepted ? 'check' : 'alert'" />
        <span>发布判断</span>
        <button type="button" @click="emit('decision')">
          {{ complianceBlock ? '待复核' : verdict ? reviewLabels[verdict] : loading ? '读取中' : '未取得' }}
          <AppIcon name="chevron" />
        </button>
      </li>
    </ul>
    <button v-if="serial && complianceBlock" class="gate-retry" type="button"
      :disabled="busy" @click="emit('recheck')"><AppIcon name="refresh" /> 重新核验</button>
    <button v-else-if="pendingMismatch" class="gate-retry" type="button" :disabled="busy"
      @click="emit('refresh')"><AppIcon name="refresh" /> 刷新报告</button>
    <button v-else-if="serial && release.state === 'unavailable'" class="gate-retry"
      type="button" @click="emit('retry')"><AppIcon name="refresh" /> 重试读取判断</button>
    <slot />
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { reviewLabels, type ReviewStatus } from '@/api/endpoints/reportExecution'
import AppIcon from '@/components/common/AppIcon.vue'
import type { ReportRelease } from './reportRelease'

const props = defineProps<{
  release: ReportRelease
  serial: boolean
  expanded: boolean
  verdict?: ReviewStatus
  complianceBlock: string
  pending: number
  redYellowCount: number
  loading: boolean
  pendingMismatch: boolean
  busy: boolean
}>()
const emit = defineEmits<{ toggle: []; review: []; locate: []; decision: []; recheck: []; refresh: []; retry: [] }>()
const accepted = computed(() => !props.complianceBlock && (props.verdict === 'PASS' || props.verdict === 'WARNING'))
</script>

<style scoped>
.gate-card { padding: 16px; min-width: 0; }
.review-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 0 0 13px;
  border-bottom: 1px solid var(--c-line);
}
.review-head h2 { margin: 0; font-size: 16px; line-height: 23px; }
.review-head p { margin: 1px 0 0; color: var(--c-primary); font-size: 13px; }
.review-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex: none;
  border-radius: 12px;
  background: var(--c-selected);
  color: var(--c-primary);
  font-size: 19px;
}
[data-gate="ready"] .review-icon { background: var(--c-green-bg); color: var(--c-green); }
[data-gate="ready"] .review-head p { color: var(--c-green); }
[data-gate="blocked"] .review-icon, [data-gate="review"] .review-icon { background: var(--c-yellow-bg); color: var(--c-yellow); }
[data-gate="blocked"] .review-head p, [data-gate="review"] .review-head p { color: var(--c-yellow); }
.review-toggle { display: none; }
.review-toggle .app-icon { rotate: 90deg; }
.review-toggle[aria-expanded="true"] .app-icon { rotate: -90deg; }
.gate-checks { list-style: none; margin: 0; padding: 8px 0; display: grid; gap: 2px; font-size: 13px; }
.gate-checks li { display: grid; align-items: center; grid-template-columns: auto minmax(0, 1fr) auto; gap: 7px; min-height: 32px; }
.gate-checks li > .app-icon { color: var(--c-yellow); font-size: 16px; }
.gate-checks li[data-ok="true"] > .app-icon { color: var(--c-green); stroke-width: 2.3; }
.gate-checks li > span:last-child { color: var(--c-ink-2); padding-inline-end: 13px; }
.gate-checks button, .gate-retry {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 5px 0;
  min-height: 32px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--c-primary);
  font: inherit;
  font-weight: 650;
  cursor: pointer;
}
.gate-checks button:hover, .gate-retry:hover { text-decoration: underline; }
button:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.gate-card :deep(.export-block) { border-radius: 0; padding: 12px 0 0; border-width: 1px 0 0; box-shadow: none; }
.gate-card :deep(.export-summary) { flex-direction: column; align-items: stretch; gap: 9px; }
.gate-card :deep(.export-hint), .gate-card :deep(.export-gate-hint) { font-size: 13px; line-height: 1.6; }
.gate-card :deep(.export-locate) { min-height: 32px; }
@media (max-width: 1179px) {
  .review-toggle { display: inline-flex; margin-inline-start: auto; }
  .gate-checks li { min-height: 40px; }
}
</style>
