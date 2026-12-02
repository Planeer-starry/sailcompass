<template>
  <section class="export-block bento-card">
    <div class="export-summary">
      <div class="export-copy">
        <p class="export-hint">导出完整报告：Word / PDF / Markdown，可勾选要包含的段落。</p>
        <p v-if="!canExport" class="export-gate-hint" role="status" aria-live="polite">
          {{ complianceBlock || `${gate.reason.value}，处理后才能导出。` }}
        </p>
        <button v-if="locatePending" type="button" class="export-locate" @click="emit('locate-pending')">
          查看待处理项 <AppIcon name="arrow" />
        </button>
      </div>
      <button
        type="button"
        class="export-open"
        :class="{ 'export-open--pending': !canExport }"
        @click="openDialog"
      >
        <AppIcon name="download" /> 导出报告
      </button>
    </div>

    <Transition name="dialog-layer">
      <div v-if="open" class="dialog-backdrop" @click.self="close">
        <div ref="dialogEl" class="dialog dialog-layer-panel" role="dialog" aria-modal="true" aria-labelledby="export-title">
          <header class="dialog-head">
            <h2 id="export-title" class="dialog-title">导出报告</h2>
            <button type="button" class="dialog-close" aria-label="关闭导出窗口" @click="close">×</button>
          </header>

          <fieldset class="field-group">
            <legend class="group-legend">格式</legend>
            <label v-for="item in FORMATS" :key="item.value" class="choice">
              <input v-model="format" type="radio" name="export-format" :value="item.value" />
              <span>{{ item.label }}</span>
            </label>
          </fieldset>

          <fieldset class="field-group">
            <legend class="group-legend">段落</legend>
            <label v-for="item in sectionChoices" :key="item.section" class="choice">
              <input v-model="selected" type="checkbox" name="export-section" :value="item.section" />
              <span>{{ item.label }}</span>
            </label>
          </fieldset>

          <p v-if="blockReason" class="gate-reason" role="status">{{ blockReason }}</p>

          <div class="dialog-actions">
            <button type="button" class="btn-ghost" @click="close">取消</button>
            <button
              type="button"
              class="btn-primary"
              :disabled="!canSubmit || exporting"
              @click="doExport"
            >
              {{ exporting ? '正在导出…' : '导出' }}
            </button>
          </div>
        </div>
      </div>
    </Transition>

    <p
      v-if="toastMessage"
      class="toast"
      :role="toastKind === 'error' ? 'alert' : 'status'"
      :aria-live="toastKind === 'error' ? 'assertive' : 'polite'"
    >
      {{ toastMessage }}
    </p>
  </section>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { ApiError } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { exportTask, type ExportFormat } from '@/api/endpoints/export'
import type { TaskSection, TaskSections } from '@/api/endpoints/tasks'
import { isSerialWorkflow, LEGACY_STAGE_LABELS, reportStages, STAGE_LABELS } from '@/data/reportWorkflow'
import { useComplianceGate } from '@/composables/useComplianceGate'
import { useTaskStore } from '@/stores/task'

const props = defineProps<{
  taskId: string
  sections: TaskSections
  workflowVersion?: number
  complianceBlock?: string
  locatePending?: boolean
  /** 「导出本版」预选内容：键为段落，值为待导出正文。 */
  presetContents?: Record<string, string>
  presetSection?: TaskSection
}>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'locate-pending'): void }>()

const store = useTaskStore()
const gate = useComplianceGate(store)

const FORMATS: { value: ExportFormat; label: string }[] = [
  { value: 'docx', label: 'Word' },
  { value: 'pdf', label: 'PDF' },
  { value: 'md', label: 'Markdown' },
]

const serial = computed(() => isSerialWorkflow(props.workflowVersion))
const stages = computed(() => reportStages(props.workflowVersion))
const sectionChoices = computed(() => stages.value.map((section) => ({
  section,
  label: (serial.value ? STAGE_LABELS : LEGACY_STAGE_LABELS)[section],
})))

interface PresetContent {
  section: TaskSection
  content: string
  version?: number
}

const open = ref(false)
const exporting = ref(false)
const format = ref<ExportFormat>('docx')
const selected = ref<TaskSection[]>([...stages.value])
const toastMessage = ref('')
const toastKind = ref<'success' | 'error'>('success')
const localPreset = ref<PresetContent | null>(null)
const dialogEl = ref<HTMLElement | null>(null)

let toastTimer: ReturnType<typeof setTimeout> | null = null

const selectedVersions = computed(() => {
  const preset = localPreset.value
  return preset?.version && selected.value.includes(preset.section)
    ? { [preset.section]: preset.version } : undefined
})

const blockReason = computed(() => {
  if (selected.value.length === 0) return '请至少选择一个段落'
  if (selectedVersions.value) return ''
  if (props.complianceBlock) return props.complianceBlock
  if (!gate.canExport.value) return gate.reason.value
  return ''
})

const canExport = computed(() => !props.complianceBlock && gate.canExport.value)
const canSubmit = computed(() => !blockReason.value)
watch(stages, (order) => { selected.value = [...order] })

/** 导出本版：本地预选优先，其次使用父组件传入的预选内容。 */
function presetFor(section: TaskSection): string | null {
  if (localPreset.value?.section === section) return localPreset.value.content
  if (props.presetSection === section) return props.presetContents?.[section] ?? null
  return null
}

const contents = computed<Record<string, string>>(() => {
  const picked: Record<string, string> = {}
  for (const section of selected.value) {
    picked[section] = presetFor(section) ?? props.sections[section] ?? ''
  }
  return picked
})

function openDialog(): void {
  open.value = true
}

function openWithPreset(section: TaskSection, content: string, version?: number): void {
  localPreset.value = { section, content, version }
  selected.value = [section]
  open.value = true
}

function close(): void {
  open.value = false
  localPreset.value = null
  emit('close')
}

defineExpose({ openWithPreset })

useFocusTrap(dialogEl, open, close)

function showToast(message: string, kind: 'success' | 'error' = 'success'): void {
  toastKind.value = kind
  toastMessage.value = message
  if (toastTimer !== null) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => {
    toastMessage.value = ''
    toastTimer = null
  }, 4000)
}

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

/** 将导出的业务错误码映射为面向用户的中文提示；未知错误回退后端 message。 */
function exportErrorMessage(err: unknown): string {
  if (!(err instanceof ApiError)) return '导出失败，请稍后重试'
  if (err.status === 422) {
    if (err.code === 'MISSING_COMPLIANCE_SNAPSHOT') {
      return '该版本缺少合规快照，请恢复该版本并重跑合规'
    }
    if (err.code === 'VERSION_NOT_FOUND') {
      return '所选的段落历史版本不存在，请刷新历史版本后重试'
    }
    if (err.code === 'COMPLIANCE_PENDING') {
      const pending = (err.details as { pending?: number } | undefined)?.pending
      return typeof pending === 'number' ? `还有 ${pending} 项红黄风险待处理` : err.message
    }
  }
  return err.message || '导出失败，请稍后重试'
}

async function doExport(): Promise<void> {
  if (!canSubmit.value || exporting.value) return
  exporting.value = true
  try {
    const sections = stages.value.filter((section) => selected.value.includes(section))
    const versions = selectedVersions.value
    // 选择历史版本时按 versions 导出（服务端据此核对合规快照）；否则沿用当前正文 contents。
    const { blob, filename } = await exportTask(props.taskId, versions
      ? { format: format.value, sections, versions }
      : { format: format.value, sections, contents: contents.value })
    downloadBlob(blob, filename)
    close()
    showToast(`已导出 ${filename}`)
  } catch (err) {
    // 422 等后端拒绝对话框保持打开，按错误码展示可操作提示。
    showToast(exportErrorMessage(err), 'error')
  } finally {
    exporting.value = false
  }
}

onUnmounted(() => {
  if (toastTimer !== null) clearTimeout(toastTimer)
})
</script>

<style scoped>
.export-block {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-3) var(--sp-4);
}

.export-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
}

.export-copy {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  min-width: 0;
}

.export-hint {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.export-gate-hint {
  margin: 0;
  color: var(--c-yellow);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.export-open {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--sp-2);
  flex: 0 0 auto;
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-primary);
  border-radius: var(--r-control);
  background: var(--c-primary);
  color: var(--c-card);
  font-size: var(--fs-body);
  font-weight: 600;
  cursor: pointer;
}

.export-open:hover {
  background: var(--c-primary-hover);
}

.export-open--pending {
  border-color: var(--c-line);
  background: var(--c-disabled);
  color: var(--c-ink);
}

.export-open--pending:hover {
  border-color: var(--c-input-line);
  background: var(--c-bg);
}

.export-locate {
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  gap: var(--sp-1);
  min-height: var(--h-control);
  padding: 0 var(--sp-2);
  margin-left: calc(-1 * var(--sp-2));
  border: 0;
  border-radius: var(--r-control);
  background: transparent;
  color: var(--c-primary);
  font: inherit;
  cursor: pointer;
}

.export-locate:hover {
  background: var(--c-selected);
}

.export-open:focus-visible,
.export-locate:focus-visible,
.dialog-close:focus-visible,
.btn-primary:focus-visible,
.btn-ghost:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.dialog-backdrop {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--sp-4);
  background: rgb(18 45 82 / 39%);
}

.dialog {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  width: min(420px, 100%);
  max-height: calc(100vh - var(--sp-8));
  overflow-y: auto;
  padding: var(--sp-4);
  border: 1px solid #fff;
  background: var(--surface-day);
  border-radius: var(--r-card);
  box-shadow: 0 24px 64px #173e7440;
}

.dialog-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
}

.dialog-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.dialog-close {
  flex: 0 0 auto;
  width: var(--h-control);
  height: var(--h-control);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: 1;
  cursor: pointer;
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  border: none;
}

.group-legend {
  padding: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.choice {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  min-height: var(--h-control);
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.gate-reason {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--sp-2);
}

.btn-ghost,
.btn-primary {
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border-radius: var(--r-control);
  font-size: var(--fs-body);
  cursor: pointer;
}

.btn-ghost {
  border: 1px solid var(--c-line);
  background: var(--c-card);
  color: var(--c-ink);
}

.btn-primary {
  border: 1px solid var(--c-primary);
  background: var(--c-primary);
  color: var(--c-card);
}

.btn-primary:disabled {
  border-color: var(--c-disabled);
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.toast {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

@media (max-width: 767px) {
  .export-summary {
    flex-direction: column;
    align-items: stretch;
  }

  .export-open {
    width: 100%;
  }
}
</style>
