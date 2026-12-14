<template>
  <div class="file-intake" :class="{ 'file-intake--active': dragDepth > 0 && !locked, 'file-intake--prominent': prominent }"
    @dragenter="onEnter" @dragover="onOver" @dragleave="onLeave" @drop="onDrop">
    <input ref="picker" type="file" :accept="accept" :disabled="locked" hidden @change="onPick" />
    <div class="file-intake-row">
      <AppIcon name="upload" />
      <div class="file-intake-copy">
        <strong>{{ loading ? '正在读取附件…' : title }}</strong>
        <small v-if="hint">{{ hint }}</small>
      </div>
      <div class="file-intake-actions">
        <button ref="button" type="button" class="action-button" :class="{ 'action-button--primary': prominent }"
          :disabled="locked" @click="picker?.click()">{{ buttonLabel || '选择文件' }}</button>
        <slot name="actions" :locked="locked" />
      </div>
    </div>
    <progress v-if="prominent && loading" class="file-intake-progress" aria-label="正在上传并读取附件"></progress>
    <p v-if="feedback" class="file-intake-status" :class="{ 'file-intake-error': failed }"
      :role="failed ? 'alert' : 'status'">{{ feedback }}</p>
    <slot name="details" />
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps<{
  accept: string
  title: string
  hint?: string
  buttonLabel?: string
  prominent?: boolean
  disabled?: boolean
  maxBytes?: number | ((file: File) => number)
  read: (file: File, signal: AbortSignal) => string | void | Promise<string | void>
}>()

const picker = ref<HTMLInputElement>()
const button = ref<HTMLButtonElement>()
const dragDepth = ref(0)
const loading = ref(false)
const feedback = ref('')
const failed = ref(false)
const locked = computed(() => loading.value || props.disabled)
let request: AbortController | undefined

function hasFiles(event: DragEvent): boolean {
  return !!event.dataTransfer && Array.from(event.dataTransfer.types).includes('Files')
}

function onEnter(event: DragEvent) {
  if (!hasFiles(event)) return
  event.preventDefault()
  dragDepth.value += 1
}

function onOver(event: DragEvent) {
  if (!hasFiles(event)) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = locked.value ? 'none' : 'copy'
}

function onLeave() {
  dragDepth.value = Math.max(0, dragDepth.value - 1)
}

function onDrop(event: DragEvent) {
  dragDepth.value = 0
  const files = event.dataTransfer?.files
  if (!files?.length) return
  event.preventDefault()
  event.stopPropagation()
  void openFile(files)
}

function onPick(event: Event) {
  const input = event.target as HTMLInputElement
  if (input.files) void openFile(input.files)
  input.value = ''
}

async function openFile(files: FileList) {
  if (locked.value || !files.length) return
  clearFeedback()
  const file = files[0]
  const limit = typeof props.maxBytes === 'function' ? props.maxBytes(file) : props.maxBytes ?? 8 * 1024 * 1024
  const name = file.name.toLowerCase()
  const accepted = props.accept.split(',').some((extension) => name.endsWith(extension.trim()))
  if (files.length !== 1 || !accepted || file.size < 1 || file.size > limit) {
    failed.value = true
    feedback.value = files.length !== 1 ? '请每次导入一个文件。' : !accepted ? '文件格式不受支持，请查看上方可用格式。'
      : file.size < 1 ? '文件内容为空。' : `文件超过 ${limit / (1024 * 1024)} MB，请拆分或压缩后重试。`
    return
  }
  const active = new AbortController()
  request = active
  loading.value = true
  try {
    const message = await props.read(file, active.signal)
    if (!active.signal.aborted) feedback.value = message ?? ''
  } catch (cause) {
    if (active.signal.aborted) return
    failed.value = true
    feedback.value = cause instanceof Error ? cause.message : '读取失败，请重新导入。'
  } finally {
    if (request === active) {
      request = undefined
      loading.value = false
    }
  }
}

onBeforeUnmount(() => request?.abort())
function clearFeedback(): void {
  feedback.value = ''
  failed.value = false
}
defineExpose({ focus: () => button.value?.focus(), clearFeedback })
</script>

<style scoped>
.file-intake {
  display: grid;
  gap: var(--sp-1);
  min-width: 0;
  padding: var(--sp-2) var(--sp-3);
  border: 1px dashed var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--bento-tint);
}
.file-intake--active { border-color: var(--c-primary); background: var(--c-selected); }
.file-intake-row { display: flex; flex-wrap: wrap; gap: var(--sp-2); align-items: center; }
.file-intake-actions { display: flex; flex-wrap: wrap; align-items: center; gap: var(--sp-2); }
.file-intake-row > .app-icon { color: var(--c-primary); }
.file-intake-copy { display: grid; flex: 1 1 10rem; min-width: 0; color: var(--c-primary); }
.file-intake-copy small, .file-intake-status { color: var(--c-ink-2); overflow-wrap: anywhere; }
.file-intake-status { margin: 0; }
.file-intake-error { color: var(--c-red); }
.file-intake-progress { width: 100%; height: 7px; accent-color: var(--glacier-deep); }
.file-intake--prominent { align-content: center; min-height: 132px; gap: var(--sp-2); padding: var(--sp-4); border-radius: calc(var(--r-card) - 4px); }
.file-intake--prominent .file-intake-row { display: grid; justify-items: center; gap: var(--sp-2); text-align: center; }
.file-intake--prominent .file-intake-row > .app-icon { box-sizing: content-box; padding: var(--sp-2); border: 1px solid var(--c-white); border-radius: var(--r-control); background: var(--surface-emblem); font-size: 23px; }
.file-intake--prominent .file-intake-copy { color: var(--c-ink); }
.file-intake--prominent .file-intake-copy strong { font-size: var(--fs-section); line-height: var(--lh-section); }
.file-intake--prominent .action-button { min-width: 7rem; }
.file-intake--prominent .file-intake-status { text-align: center; }
@container (min-width: 481px) {
  .file-intake--prominent { min-height: 108px; }
  .file-intake--prominent .file-intake-row { grid-template-columns: auto minmax(0, 1fr) auto; justify-items: start; gap: var(--sp-3); text-align: start; }
  .file-intake--prominent .file-intake-status { text-align: start; }
}
</style>
