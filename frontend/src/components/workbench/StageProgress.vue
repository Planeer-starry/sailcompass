<template>
  <section class="stage-progress bento-card" aria-label="生成进度">
    <div class="progress-head" role="status">
      <span>{{ statusLabel }}</span>
      <span class="progress-count">已完成 {{ completed }} / {{ rows.length }} 段</span>
    </div>
    <ol v-if="serial || task?.status !== 'done'" class="steps">
      <li
        v-for="row in rows"
        :key="row.section"
        class="step"
        :class="`step--${row.state}`"
        :data-state="row.state"
        :aria-current="row.state === 'running' ? 'step' : undefined"
      >
        <span class="step-icon" aria-hidden="true">
          <span v-if="row.state === 'running'" class="step-spinner"></span>
          <AppIcon v-else :name="row.state === 'done' ? 'check' : row.state === 'failed' ? 'alert' : STAGE_ICONS[row.section]" />
        </span>
        <span class="step-name">{{ row.label }}</span>
        <span class="step-badge">{{ STATE_TEXT[row.state] }}</span>
        <p v-if="serial && row.section === 'compliance'" class="step-scope">核验前三步的产出</p>
        <p v-if="row.state === 'failed'" class="step-reason">
          失败原因：{{ task?.error || '生成未能完成，可重试' }}
        </p>
      </li>
    </ol>
    <div v-if="task?.status === 'failed'" class="failure">
      <p v-if="!hasFailedRow" class="step-reason">
        失败原因：{{ task.error || '生成未能完成，可重试' }}
      </p>
      <button type="button" class="retry-btn" @click="emit('retry', failureStage || undefined)">
        重试
      </button>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Task } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import { deriveSectionStates, type SectionState } from '@/composables/useTaskStream'
import { isSerialWorkflow, LEGACY_STAGE_LABELS, reportStages, STAGE_ICONS, STAGE_LABELS } from '@/data/reportWorkflow'

const props = defineProps<{ task: Task | null }>()
const emit = defineEmits<{ (e: 'retry', fromStage?: string): void }>()

const STATE_TEXT: Record<SectionState, string> = {
  waiting: '等待',
  running: '生成中',
  done: '已完成',
  failed: '失败',
}

const serial = computed(() => isSerialWorkflow(props.task?.workflow_version))
const rows = computed(() => {
  const states = deriveSectionStates(props.task)
  const labels = serial.value ? STAGE_LABELS : LEGACY_STAGE_LABELS
  return reportStages(props.task?.workflow_version).map((section) => ({
    section,
    label: labels[section],
    state: states[section] ?? 'waiting',
  }))
})

const failureStage = computed(() =>
  props.task?.status === 'failed' ? props.task.stage : '',
)
const hasFailedRow = computed(() => rows.value.some((row) => row.state === 'failed'))
const completed = computed(() => rows.value.filter((row) => row.state === 'done').length)
const statusLabel = computed(() => {
  if (props.task?.status === 'done') return '生成完成'
  if (props.task?.status === 'failed') return '生成中断'
  const running = rows.value.find((row) => row.state === 'running')
  if (serial.value && running?.section === 'compliance') return '正在核验前三步'
  return running ? `正在生成${running.label}` : '正在准备报告'
})
</script>

<style scoped>
.stage-progress {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-4);
}

.steps {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--sp-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.step {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--sp-2);
  min-width: 0;
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  transition: border-color var(--motion-fast), background var(--motion-fast);
}

.progress-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--sp-1) var(--sp-3);
  font-weight: 700;
}

.progress-count {
  color: var(--c-ink-2);
  font-weight: 400;
}

.step-icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 24px;
  height: 24px;
  color: var(--c-ink-2);
}

.step-spinner {
  width: 16px;
  height: 16px;
  border: 2px solid var(--c-selected-line);
  border-top-color: var(--c-primary);
  border-radius: 50%;
  animation: spin 800ms linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.step-name {
  color: var(--c-ink);
  overflow-wrap: anywhere;
}

.step-badge {
  margin-left: auto;
  flex: 0 0 auto;
  font-size: var(--fs-body);
  color: var(--c-ink-2);
}

.step--running {
  border-color: var(--c-primary);
  background: var(--c-selected);
}

.step--running .step-badge {
  color: var(--c-primary);
}

.step--done .step-badge,
.step--done .step-icon {
  color: var(--c-green);
}

.step--failed {
  border-color: var(--c-red);
  background: var(--c-red-bg);
}

.step--failed .step-badge,
.step--failed .step-icon {
  color: var(--c-red);
}

.step-reason {
  flex: 1 1 100%;
  margin: var(--sp-2) 0 0;
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.step-scope { flex-basis: 100%; margin: 0; color: var(--c-ink-2); font-size: 12px; }

.failure {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--sp-3);
}

.failure .step-reason {
  flex: 1 1 220px;
  margin: 0;
}

.retry-btn {
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-primary);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-primary);
  font-size: var(--fs-body);
  cursor: pointer;
}

.retry-btn:hover {
  background: var(--c-selected);
}

.retry-btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

@media (max-width: 950px) {
  .steps { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 767px) {
  .steps { grid-template-columns: minmax(0, 1fr); }
}
</style>
