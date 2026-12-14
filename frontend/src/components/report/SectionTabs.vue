<template>
  <section class="section-tabs" aria-label="报告段落">
    <div class="tabs-desktop">
      <ol class="progress" aria-hidden="true">
        <li
          v-for="(item, index) in items"
          :key="item.section"
          class="progress-step"
          :class="stepClass(item)"
        >
          <span class="progress-dot">{{ index + 1 }}</span>
          <span v-if="index < items.length - 1" class="progress-line" :class="{ 'progress-line--done': item.done }"></span>
        </li>
      </ol>
      <div ref="tabRow" class="tab-row" :class="{ 'has-indicator': indicator, 'is-switching': animatingIndicator }" role="tablist">
        <span v-if="indicator" class="tab-indicator-track" aria-hidden="true">
          <span class="tab-indicator" :style="indicator" />
        </span>
        <button
          v-for="item in items"
          :key="item.section"
          type="button"
          class="tab"
          role="tab"
          :aria-selected="item.section === activeSection"
          :class="{ 'tab--active': item.section === activeSection, 'tab--done': item.done }"
          @click="select(item.section)"
        >
          {{ item.label }}
          <span v-if="item.review" class="tab-review">待复核</span>
        </button>
      </div>
    </div>

    <div class="tabs-mobile">
      <label class="tabs-mobile-label" for="section-select">当前段落</label>
      <FieldSelect :model-value="activeSection" input-id="section-select" label="当前段落"
        :options="sectionOptions" @update:model-value="select" />
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { TaskSection, TaskSections } from '@/api/endpoints/tasks'
import FieldSelect from '@/components/common/FieldSelect.vue'
import type { SectionState } from '@/composables/useTaskStream'
import { isSerialWorkflow, LEGACY_STAGE_LABELS, reportStages, STAGE_LABELS } from '@/data/reportWorkflow'

const props = withDefaults(
  defineProps<{
    sections: TaskSections
    activeSection: TaskSection
    needsReview?: string[]
    workflowVersion?: number
    sectionStates?: Partial<Record<TaskSection, SectionState>>
  }>(),
  { needsReview: () => [] },
)
const emit = defineEmits<{ (e: 'change', section: TaskSection): void }>()

const LISTING_LABEL = '上架文案（商品详情页内容）'
const tabRow = ref<HTMLElement>()
const indicator = ref<{ transform: string; width: string; height: string }>()
const animatingIndicator = ref(false)

function syncIndicator(animate = false): void {
  const tab = tabRow.value?.querySelector<HTMLElement>('[aria-selected="true"]')
  if (!tab?.offsetWidth) {
    indicator.value = undefined
    return
  }
  animatingIndicator.value = animate && Boolean(indicator.value)
  indicator.value = {
    transform: `translate(${tab.offsetLeft}px, ${tab.offsetTop}px)`,
    width: `${tab.offsetWidth}px`,
    height: `${tab.offsetHeight}px`,
  }
}

watch(() => props.activeSection, () => syncIndicator(true), { flush: 'post' })
watch(tabRow, (row, _, onCleanup) => {
  if (!row) return
  syncIndicator()
  if (typeof ResizeObserver === 'undefined') return
  const resize = new ResizeObserver(() => syncIndicator())
  resize.observe(row)
  onCleanup(() => resize.disconnect())
}, { flush: 'post' })

const items = computed(() => {
  const serial = isSerialWorkflow(props.workflowVersion)
  return reportStages(props.workflowVersion).map((section) => ({
    section,
    label: serial ? STAGE_LABELS[section] : section === 'listing' ? LISTING_LABEL : LEGACY_STAGE_LABELS[section],
    done: props.sectionStates ? props.sectionStates[section] === 'done' : Boolean(props.sections[section]?.trim()),
    review: props.needsReview.includes(section),
  }))
})
const sectionOptions = computed(() => items.value.map(({ section, label, review }) => ({
  value: section,
  label: review ? `${label}（待复核）` : label,
})))

function select(section: TaskSection): void {
  if (section !== props.activeSection) emit('change', section)
}

function stepClass(item: { section: TaskSection; done: boolean }): string {
  if (item.section === props.activeSection) return 'progress-step--active'
  return item.done ? 'progress-step--done' : ''
}
</script>

<style scoped>
.section-tabs {
  padding: var(--sp-3) var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.tabs-desktop {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
}

.tabs-mobile {
  display: none;
}

.progress {
  display: flex;
  align-items: center;
  margin: 0;
  padding: 0;
  list-style: none;
}

.progress-step {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex: 1 1 auto;
  min-width: 0;
}

.progress-step:last-child {
  flex: 0 0 auto;
}

.progress-dot {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 24px;
  height: 24px;
  border: 1px solid var(--c-line);
  border-radius: 50%;
  background: var(--c-card);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.progress-line {
  flex: 1 1 auto;
  min-width: var(--sp-2);
  height: 2px;
  background: var(--c-line);
}

.progress-line--done {
  background: var(--c-primary);
}

.progress-step--active .progress-dot {
  border-color: var(--c-primary);
  background: var(--c-primary);
  color: var(--c-card);
}

.progress-step--done .progress-dot {
  border-color: var(--c-green);
  color: var(--c-green);
}

.tab-row {
  position: relative;
  isolation: isolate;
  display: flex;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.tab-indicator-track {
  position: absolute;
  inset: 0;
  overflow: clip;
  pointer-events: none;
}

.tab-indicator {
  position: absolute;
  inset: 0 auto auto 0;
  border: 1px solid var(--c-primary);
  border-radius: var(--r-control);
  background: var(--c-selected);
  pointer-events: none;
}

.tab {
  position: relative;
  z-index: 1;
  flex: 1 1 160px;
  min-width: 0;
  min-height: var(--h-control);
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: transparent;
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
  cursor: pointer;
}

.tab:hover {
  background: var(--c-selected);
}

.tab:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.tab--active {
  border-color: var(--c-primary);
  background: var(--c-selected);
  color: var(--c-primary);
}

.tab--done {
  border-color: var(--c-green);
}

.tab--active.tab--done {
  border-color: var(--c-primary);
}

.has-indicator .tab--active {
  border-color: transparent;
  background: transparent;
}

@media (prefers-reduced-motion: no-preference) {
  .is-switching .tab-indicator {
    transition: transform 340ms var(--ease-spring), width 240ms var(--ease-arrive), height 240ms var(--ease-arrive);
  }

  .tab, .progress-dot {
    transition: color var(--motion-fast), border-color var(--motion-fast), background-color var(--motion-fast);
  }
}

@media (prefers-reduced-motion: reduce) {
  .tab-indicator, .tab, .progress-dot { transition-property: none; }
}

.tab-review {
  margin-left: var(--sp-2);
  padding: 0 var(--sp-2);
  border-radius: var(--r-control);
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  white-space: nowrap;
}

.tabs-mobile-label {
  flex: 0 0 auto;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

@media (max-width: 767px) {
  .tabs-desktop {
    display: none;
  }

  .tabs-mobile {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: var(--sp-2);
  }
}
</style>
