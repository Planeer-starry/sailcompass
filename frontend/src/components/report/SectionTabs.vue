<template>
  <section class="section-tabs" :class="{ 'section-tabs--legacy': !serial }" aria-label="报告段落">
    <div class="tabs-desktop">
      <div ref="tabRow" class="tab-row" :class="{ 'has-indicator': serial }"
        role="tablist" aria-label="报告段落" @keydown="onKey">
        <span v-if="serial" class="tab-indicator-track" aria-hidden="true">
          <span class="tab-indicator" :style="{ transform: 'translateX(' + activeIndex * 100 + '%)' }" />
        </span>
        <button v-for="(item, index) in items" :key="item.section" type="button" class="tab" role="tab"
          :aria-selected="item.section === activeSection" :aria-controls="panelId"
          :aria-description="item.stateLabel" :title="item.stateLabel"
          :tabindex="item.section === activeSection ? 0 : -1"
          :class="{ 'tab--active': item.section === activeSection, 'tab--done': item.done }"
          :data-state="item.state" @click="select(item.section)">
          <span class="progress-dot" :data-index="index + 1" aria-hidden="true">
            <AppIcon v-if="item.review || item.state === 'failed'" name="alert" />
            <AppIcon v-else-if="item.done && item.section !== activeSection" name="check" />
          </span>
          <span class="tab-label">{{ item.label }}</span>
          <span v-if="item.review" class="tab-review">待复核</span>
        </button>
      </div>
    </div>

    <div v-if="!serial" class="tabs-mobile">
      <label class="tabs-mobile-label" for="section-select">当前段落</label>
      <FieldSelect :model-value="activeSection" input-id="section-select" label="当前段落"
        :options="sectionOptions" @update:model-value="select" />
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { TaskSection, TaskSections } from '@/api/endpoints/tasks'
import FieldSelect from '@/components/common/FieldSelect.vue'
import AppIcon from '@/components/common/AppIcon.vue'
import type { SectionState } from '@/composables/useTaskStream'
import { isSerialWorkflow, LEGACY_STAGE_LABELS, reportStages, STAGE_LABELS } from '@/data/reportWorkflow'

const props = withDefaults(
  defineProps<{
    sections: TaskSections
    activeSection: TaskSection
    needsReview?: string[]
    workflowVersion?: number
    sectionStates?: Partial<Record<TaskSection, SectionState>>
    panelId?: string
  }>(),
  { needsReview: () => [] },
)
const emit = defineEmits<{ (e: 'change', section: TaskSection): void }>()

const LISTING_LABEL = '上架文案（商品详情页内容）'
const serial = computed(() => isSerialWorkflow(props.workflowVersion))
const tabRow = ref<HTMLElement>()
const activeIndex = computed(() => Math.max(0, reportStages(props.workflowVersion).indexOf(props.activeSection)))

const stateLabels = { done: '已生成', failed: '生成中断', running: '生成中', waiting: '等待生成' }
const items = computed(() => reportStages(props.workflowVersion).map((section) => {
  const state = props.sectionStates?.[section] ?? (props.sections[section]?.trim() ? 'done' : 'waiting')
  const review = props.needsReview.includes(section)
  return {
    section,
    label: serial.value ? STAGE_LABELS[section] : section === 'listing' ? LISTING_LABEL : LEGACY_STAGE_LABELS[section],
    state, stateLabel: review ? '待复核' : stateLabels[state], done: state === 'done', review,
  }
}))
const sectionOptions = computed(() => items.value.map(({ section, label, review }) => ({
  value: section,
  label: review ? `${label}（待复核）` : label,
})))

function select(section: TaskSection): void {
  if (section !== props.activeSection) emit('change', section)
}

function onKey(event: KeyboardEvent): void {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
  const tabs = [...(tabRow.value?.querySelectorAll<HTMLButtonElement>('[role="tab"]') ?? [])]
  const current = tabs.indexOf(event.target as HTMLButtonElement)
  if (current < 0) return
  const count = tabs.length
  const index = event.key === 'Home' ? 0 : event.key === 'End' ? count - 1
    : event.key === 'ArrowLeft' ? (current + count - 1) % count
    : event.key === 'ArrowRight' ? (current + 1) % count : -1
  if (index < 0) return
  event.preventDefault()
  tabs[index].focus({ preventScroll: true })
  select(items.value[index].section)
}
</script>

<style scoped>
.section-tabs {
  min-width: 0;
  padding: 5px;
  border-radius: var(--r-card);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  box-shadow: var(--shadow-card);
  container-type: inline-size;
}
.tabs-mobile { display: none; }
.tab-row {
  position: relative;
  isolation: isolate;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0;
}
.section-tabs--legacy .tab-row { grid-template-columns: 1fr 1.65fr 1fr 1fr; }
.tab-indicator-track { position: absolute; inset: 0; overflow: clip; pointer-events: none; }
.tab-indicator {
  position: absolute;
  inset: 0 auto 0 0;
  width: 25%;
  border-radius: var(--r-control);
  background: var(--c-rail);
}
.tab {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  align-content: center;
  align-items: center;
  gap: 3px 7px;
  min-width: 0;
  min-height: 50px;
  padding: 7px 4px;
  border: 0;
  border-radius: var(--r-control);
  background: transparent;
  color: var(--c-ink-2);
  font: inherit;
  line-height: 1.35;
  font-weight: 650;
  overflow-wrap: anywhere;
  cursor: pointer;
}
.tab--done { color: var(--c-ink); }
.tab:hover:not(.tab--active) { background: var(--c-selected); }
.tab:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.tab--active { background: var(--c-rail); color: var(--c-white); }
.has-indicator .tab--active { background: transparent; }
.progress-dot {
  display: inline-grid;
  place-items: center;
  width: 22px;
  height: 22px;
  flex: none;
  border-radius: 50%;
  background: var(--c-bg);
  color: var(--c-ink-2);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.progress-dot:empty::before { content: attr(data-index); }
.tab--done .progress-dot { color: var(--c-primary); background: var(--c-selected); }
.progress-dot .app-icon { font-size: 15px; stroke-width: 2; }
.tab--active .progress-dot { background: var(--glacier-light); color: var(--glacier-ink); }
[data-state="running"] .progress-dot { box-shadow: 0 0 0 2px var(--glacier-primary); }
[data-state="failed"] .progress-dot { color: var(--c-red); background: var(--c-red-bg); }
.tab-review { padding: 2px 5px; border-radius: 5px; background: var(--c-yellow-bg); color: var(--c-yellow); font-size: 11px; }
.tabs-mobile-label { color: var(--c-ink-2); }
@container (max-width: 575px) {
  .tab { flex-direction: column; font-size: 13px; gap: 4px; padding-inline: 2px; }
  .tab-review { font-size: 10px; }
  .progress-dot { height: 19px; width: 19px; font-size: 11px; }
}
@container (max-width: 358px) {
  .tab { font-size: 12px; padding-inline: 0; }
}
@media (max-width: 767px) {
  .section-tabs--legacy .tabs-desktop { display: none; }
  .tabs-mobile { display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: center; gap: var(--sp-2); }
}
@media (prefers-reduced-motion: no-preference) {
  .tab-indicator {
    transition: transform 280ms var(--ease-spring);
  }
  .tab, .progress-dot { transition: color var(--motion-fast), background-color var(--motion-fast); }
}
</style>
