<template>
  <section class="photo-fill bento-card" :class="{ 'is-busy': busy }">
    <h3 class="fill-title">拍照填表</h3>
    <div class="photo-sources" role="group" aria-label="照片类型">
      <button type="button" class="source-button" :aria-pressed="source === 'table'" :disabled="busy" @click="source = 'table'">
        <AppIcon name="report" /> 商品资料表
      </button>
      <button type="button" class="source-button" :aria-pressed="source === 'product'" :disabled="busy" @click="source = 'product'">
        <AppIcon name="image" /> 商品照片
      </button>
    </div>
    <ProductTableFill v-if="source === 'table'" :model-value="modelValue" :read-document="readDocument" :disabled="disabled"
      @apply="(fields, uncertain) => emit('apply', fields, uncertain)" />
    <template v-else>
      <FileDrop :accept="readDocument ? imageFileTypes + ',' + documentFileTypes : imageFileTypes"
        :title="readDocument ? '拖入商品照片或资料' : '拖入商品照片'"
        :hint="readDocument ? '照片最大 20 MB，识别后核对。文档或表格最大 8 MB，填写空白字段。' : 'JPG 或 PNG，最大 20 MB，核对识别结果后写入。'"
        :button-label="readDocument ? '选择文件' : '选择产品图'" :max-bytes="fileLimit"
        :disabled="busy || disabled" :read="importFile" />

      <p v-if="busy" class="progress" role="status" aria-live="polite">正在识别产品图，请稍候…</p>
      <p v-if="error" class="fill-error" role="alert">{{ error }}</p>

      <div v-if="diff.length" class="diff">
        <p class="diff-title">识别结果对比（默认不勾选，勾选后才会写入）</p>
        <ul class="diff-list">
          <li v-for="item in diff" :key="item.key" class="diff-row">
            <label class="diff-check">
              <input v-model="selected" type="checkbox" :value="item.key" />
              <span class="diff-label">{{ item.label }}</span>
            </label>
            <p class="diff-values">
              <span class="old">{{ item.before || '（未填）' }}</span>
              <span class="arrow">→</span>
              <span class="new">{{ item.after }}</span>
              <span v-if="item.uncertain" class="uncertain">识别不确定，请核对</span>
            </p>
          </li>
        </ul>
        <p v-if="demo" class="fill-note">当前为示例识别数据，请核对后再写入。</p>
        <div class="diff-actions">
          <button type="button" class="btn-primary" :disabled="!selected.length || disabled" @click="confirm">
            写入勾选字段
          </button>
          <button type="button" class="btn-ghost" @click="clear">丢弃结果</button>
        </div>
      </div>

      <p v-if="appliedAt" class="fill-note" role="status" aria-live="polite">已写入 {{ appliedCount }} 项，请在下方表单核对。</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { ApiError } from '@/api/client'
import { analyzeImage, type AnalyzeResult } from '@/api/endpoints/images'
import type { TaskInfo } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import { documentFileTypes, imageFileTypes, isImageFile } from '@/api/endpoints/fileIntake'
import ProductTableFill from './ProductTableFill.vue'
import { useRecognitionNotice } from '@/composables/useRecognitionNotice'
import { usePhotoSourceStore } from '@/stores/photoSource'

const MAX_SIZE = 20 * 1024 * 1024
const ALLOWED_TYPES = ['image/jpeg', 'image/png']

type FillField = keyof TaskInfo
type PhotoField = 'product' | 'selling_points' | 'params' | 'category'

const FIELD_LABELS: Record<PhotoField, string> = {
  product: '产品名称',
  selling_points: '核心卖点',
  params: '产品参数',
  category: '产品种类',
}

interface DiffItem {
  key: PhotoField
  label: string
  before: string
  after: string
  value: string | string[]
  uncertain: boolean
}

const props = withDefaults(defineProps<{
  modelValue: TaskInfo
  initialSource?: 'product' | 'table'
  disabled?: boolean
  readDocument?: (file: File, signal: AbortSignal) => string | void | Promise<string | void>
}>(), {
  initialSource: 'product',
})
const emit = defineEmits<{
  (e: 'apply', fields: Partial<TaskInfo>, aiFields: FillField[]): void
}>()

const busy = ref(false)
useRecognitionNotice(busy, '商品照片')
const error = ref('')
const diff = ref<DiffItem[]>([])
const selected = ref<PhotoField[]>([])
const demo = ref(false)
const appliedAt = ref(0)
const appliedCount = ref(0)
const source = ref(props.initialSource)
let active: AbortController | undefined

const photoSource = usePhotoSourceStore()

onBeforeUnmount(() => active?.abort())

function matches(name: string, key: PhotoField): boolean {
  return name === key || name === FIELD_LABELS[key]
}

function buildDiff(result: AnalyzeResult, info: TaskInfo): DiffItem[] {
  const uncertain = result.uncertain ?? []
  const items: DiffItem[] = []

  const push = (key: PhotoField, after: string, value: string | string[]): void => {
    if (!after) return
    items.push({
      key,
      label: FIELD_LABELS[key],
      before: show(info[key]),
      after,
      value,
      uncertain: uncertain.some((name) => matches(name, key)),
    })
  }

  push('product', (result.product ?? '').trim(), (result.product ?? '').trim())
  push('category', (result.category ?? '').trim(), (result.category ?? '').trim())

  const points = (result.selling_points ?? []).map((item) => item.trim()).filter(Boolean)
  push('selling_points', points.join('；'), points.join('；'))

  const params = Object.entries(result.params ?? {})
    .filter(([, value]) => value !== null && value !== undefined && String(value).trim())
    .map(([key, value]) => `${key} ${String(value).trim()}`)
    .join('、')
  push('params', params, params)

  return items
}

function show(value: string | string[]): string {
  return Array.isArray(value) ? value.join('、') : value
}

/** 识别成功后读取本地文件生成预览 dataURL；读取失败静默降级为空串（预览仅作展示）。 */
function readPreview(file: File): Promise<string> {
  return new Promise((resolve) => {
    const reader = new FileReader()
    reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : '')
    reader.onerror = () => resolve('')
    reader.readAsDataURL(file)
  })
}

function fileLimit(file: File): number {
  return isImageFile(file) ? MAX_SIZE : 8 * 1024 * 1024
}

async function importFile(file: File, signal: AbortSignal) {
  if (isImageFile(file)) return readProductPhoto(file)
  const message = await props.readDocument?.(file, signal)
  if (message && !signal.aborted) clear()
  return message
}

async function readProductPhoto(file: File): Promise<void> {
  if (busy.value) return
  clear()
  error.value = ''
  appliedAt.value = 0
  if (file.type && !ALLOWED_TYPES.includes(file.type)) {
    error.value = '仅支持 JPG/PNG 图片'
    return
  }
  if (!file.type) file = new File([file], file.name, { type: /\.png$/i.test(file.name) ? 'image/png' : 'image/jpeg' })
  busy.value = true
  const request = new AbortController()
  active = request
  try {
    const result = await analyzeImage(file, request.signal)
    if (request.signal.aborted) return
    diff.value = buildDiff(result, props.modelValue)
    selected.value = []
    demo.value = result.demo
    // 非 demo 识别成功时后端已保存原图；demo 响应不含 source_asset_id，store 保持不动。
    if (typeof result.source_asset_id === 'number') {
      const preview = await readPreview(file)
      if (!request.signal.aborted) photoSource.set(result.source_asset_id, preview)
    }
    if (!diff.value.length) error.value = '没有识别到可填入的资料，换一张更清晰的产品图试试'
  } catch (err) {
    if (!request.signal.aborted) error.value = err instanceof ApiError ? err.message : '识别失败，请稍后重试'
  } finally {
    active = undefined
    busy.value = false
  }
}

function confirm(): void {
  const fields: Partial<TaskInfo> = {}
  const aiFields: FillField[] = []
  for (const item of diff.value) {
    if (!selected.value.includes(item.key)) continue
    fields[item.key] = item.value as string
    aiFields.push(item.key)
  }
  if (!aiFields.length) return
  appliedAt.value = Date.now()
  appliedCount.value = aiFields.length
  emit('apply', fields, aiFields)
  diff.value = []
  selected.value = []
}

function clear(): void {
  diff.value = []
  selected.value = []
  error.value = ''
}
</script>

<style scoped>
.photo-fill {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-4);
}

.photo-fill.is-busy {
  pointer-events: none;
  opacity: 0.7;
}

.photo-sources { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.source-button { display: inline-flex; align-items: center; gap: var(--sp-2); min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-ink-2); font: inherit; cursor: pointer; }
.source-button[aria-pressed="true"] { background: var(--c-selected); color: var(--c-primary); border-color: var(--c-primary); font-weight: 700; }
.source-button:focus-visible { outline: none; box-shadow: var(--focus-ring); }

.fill-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.progress,
.fill-note {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.fill-error {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.diff-title {
  margin: 0 0 var(--sp-2);
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  font-weight: 600;
}

.diff-list {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.diff-row {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  padding: var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
}

.diff-check {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  cursor: pointer;
}

.diff-label {
  font-weight: 600;
  color: var(--c-ink);
}

.diff-values {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--sp-2);
  margin: 0;
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.old {
  color: var(--c-ink-2);
  text-decoration: line-through;
}

.arrow {
  color: var(--c-ink-2);
}

.new {
  color: var(--c-ink);
}

.uncertain {
  padding: 0 var(--sp-2);
  border-radius: var(--r-control);
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
}

.diff-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-3);
  margin-top: var(--sp-3);
}

.btn-primary,
.btn-ghost {
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border-radius: var(--r-control);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  cursor: pointer;
}

.btn-primary {
  border: 1px solid var(--c-primary);
  background: var(--c-primary);
  color: var(--c-card);
}

.btn-primary:hover:not(:disabled) {
  background: var(--c-primary-hover);
}

.btn-primary:disabled {
  border-color: var(--c-disabled);
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.btn-ghost {
  border: 1px solid var(--c-input-line);
  background: var(--c-card);
  color: var(--c-ink);
}

.btn-ghost:hover {
  background: var(--c-bg);
}

.btn-primary:focus-visible,
.btn-ghost:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}
</style>
