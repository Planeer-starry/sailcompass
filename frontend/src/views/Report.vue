<template>
  <section class="report">
    <header class="report-head">
      <p class="kicker">生成结果</p>
      <h1 class="title">{{ task?.info.product || '出海四项报告' }}</h1>
      <p v-if="task?.demo" class="demo-notice">{{ task.demo_notice || '当前为演示数据，仅供预览。' }}</p>
    </header>

    <p v-if="showLoading" class="report-state" role="status">正在载入任务…</p>
    <p v-else-if="store.error" class="report-state report-state--error" role="alert">{{ store.error }}</p>

    <template v-else>
      <StageProgress :task="task" @retry="onRetry" />

      <ProductSummary v-if="store.ready && task?.info" :info="task.info" />

      <SectionTabs
        :sections="sections"
        :active-section="activeSection"
        @change="onSectionChange"
      />

      <div class="section-body">
        <MarkdownView v-if="activeContent" :content="activeContent" />
        <p v-else class="section-empty">{{ stateHint }}</p>
      </div>

      <div id="compliance-region" class="region-slot compliance-region" data-slot="compliance">
        <p v-if="complianceError" class="compliance-error" role="alert">{{ complianceError }}</p>
        <ComplianceTable
          v-if="complianceRows.length"
          :rows="complianceRows"
          :pending="store.pendingCount"
          :updating-key="complianceUpdating"
          @change-status="onComplianceChange"
        />
      </div>
    </template>

    <footer id="export-region" class="region-slot export-region" data-slot="export">
      <ExportDialog v-if="task" :task-id="task.id" :sections="sections" />
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import type { Task, TaskSection, TaskSections } from '@/api/endpoints/tasks'
import StageProgress from '@/components/workbench/StageProgress.vue'
import ProductSummary from '@/components/report/ProductSummary.vue'
import SectionTabs from '@/components/report/SectionTabs.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import ComplianceTable from '@/components/compliance/ComplianceTable.vue'
import ExportDialog from '@/components/report/ExportDialog.vue'
import type { ComplianceRow } from '@/api/endpoints/tasks'
import type { ComplianceStatus } from '@/api/endpoints/compliance'
import { useTaskStore } from '@/stores/task'
import { SECTION_ORDER, deriveSectionStates, useTaskStream } from '@/composables/useTaskStream'

const route = useRoute()
const store = useTaskStore()

const loaded = ref(false)

const taskId = computed<string | null>(() => {
  const id = route.params.taskId
  return typeof id === 'string' && id ? id : null
})

const task = computed<Task | null>(() => store.current)
const sections = computed<TaskSections>(() => store.sections)
const activeSection = computed<TaskSection>(() => store.section)
const activeContent = computed(() => store.sections[activeSection.value] ?? '')
const sectionStates = computed(() => deriveSectionStates(task.value))
const showLoading = computed(() => !loaded.value || store.loading)

const stateHint = computed(() => {
  const state = sectionStates.value[activeSection.value]
  if (state === 'running') return '该段落正在生成，完成后自动更新。'
  if (state === 'waiting') return '该段落尚未生成。'
  if (state === 'failed') return '该段落生成失败，可点击上方「重试」。'
  return '该段落暂无内容。'
})

function isSection(value: unknown): value is TaskSection {
  return typeof value === 'string' && (SECTION_ORDER as readonly string[]).includes(value)
}

watch(
  () => route.params.section,
  (value) => {
    if (isSection(value)) store.section = value
  },
  { immediate: true },
)

async function boot(id: string): Promise<void> {
  const switched = store.current?.id !== id
  loaded.value = false
  await store.loadTask(id)
  // 切到新任务且 URL 未指定段落时回到首段；显式段落参数优先。
  if (switched && !isSection(route.params.section)) store.section = 'insight'
  loaded.value = true
}

watch(
  taskId,
  (id) => {
    if (id) void boot(id)
  },
  { immediate: true },
)

const stream = useTaskStream(taskId, {
  onUpdate: (updated) => {
    store.setTask(updated)
    loaded.value = true
  },
})

async function onRetry(fromStage?: string): Promise<void> {
  await store.retry(fromStage)
  stream.restart()
}

function onSectionChange(section: TaskSection): void {
  store.section = section
}

const complianceRows = computed<ComplianceRow[]>(() => store.current?.compliance_rows ?? [])
const complianceUpdating = ref<string | null>(null)
const complianceError = ref('')

/** 状态变更即落库并回填 pending；失败保留原值并提示。 */
async function onComplianceChange(rowKey: string, status: ComplianceStatus): Promise<void> {
  complianceError.value = ''
  complianceUpdating.value = rowKey
  try {
    await store.setComplianceStatus(rowKey, status)
  } catch (err) {
    complianceError.value = err instanceof Error ? err.message : '状态更新失败，请重试。'
  } finally {
    complianceUpdating.value = null
  }
}

</script>

<style scoped>
.report {
  display: flex;
  flex-direction: column;
  gap: var(--sp-6);
  max-width: 860px;
}

.report-head {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.kicker {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-title);
  line-height: var(--lh-title);
  overflow-wrap: anywhere;
}

.demo-notice {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.report-state {
  margin: 0;
  padding: var(--sp-3) var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.report-state--error {
  background: var(--c-red-bg);
  border-color: var(--c-red);
  color: var(--c-red);
}

.section-empty {
  margin: 0;
  padding: var(--sp-4);
  background: var(--c-card);
  border: 1px dashed var(--c-line);
  border-radius: var(--r-card);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.region-slot:empty {
  display: none;
}

.compliance-error {
  margin: 0 0 var(--sp-2);
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}
</style>