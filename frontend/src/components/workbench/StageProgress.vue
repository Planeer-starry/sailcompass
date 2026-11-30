<template>
  <section class="stage-progress" aria-label="生成进度">
    <ol class="steps">
      <li
        v-for="row in rows"
        :key="row.section"
        class="step"
        :class="`step--${row.state}`"
        :data-state="row.state"
      >
        <span class="step-name">{{ row.label }}</span>
        <span class="step-badge">{{ STATE_TEXT[row.state] }}</span>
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
import {
  SECTION_LABELS,
  SECTION_ORDER,
  deriveSectionStates,
  type SectionState,
} from '@/composables/useTaskStream'

const props = defineProps<{ task: Task | null }>()
const emit = defineEmits<{ (e: 'retry', fromStage?: string): void }>()

const STATE_TEXT: Record<SectionState, string> = {
  waiting: '等待',
  running: '生成中',
  done: '已完成',
  failed: '失败',
}

const rows = computed(() => {
  const states = deriveSectionStates(props.task)
  return SECTION_ORDER.map((section) => ({
    section,
    label: SECTION_LABELS[section],
    state: states[section],
  }))
})

const failureStage = computed(() =>
  props.task?.status === 'failed' ? props.task.stage : '',
)
const hasFailedRow = computed(() => rows.value.some((row) => row.state === 'failed'))
</script>

<style scoped>
.stage-progress {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.steps {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.step {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex: 1 1 160px;
  min-width: 0;
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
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

.step--done .step-badge {
  color: var(--c-green);
}

.step--failed {
  border-color: var(--c-red);
  background: var(--c-red-bg);
}

.step--failed .step-badge {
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
</style>