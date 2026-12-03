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
    <ProductTableFill v-if="source === 'table'" :model-value="modelValue" @apply="(fields, uncertain) => emit('apply', fields, uncertain)" />
    <template v-else>
      <p class="fill-hint">
        上传产品图（JPG/PNG，≤20MB），识别结果会先和当前表单逐项对比，勾选后才写入。
      </p>

      <label class="upload">
        <input
          ref="fileRef"
          type="file"
          accept="image/jpeg,image/png"
          :disabled="busy"
          @change="onFileChange"
        />
        <AppIcon name="camera" />
        <span class="upload-text">{{ busy ? '识别中…' : '选择产品图' }}</span>
      </label>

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
          <button type="button" class="btn-primary" :disabled="!selected.length" @click="confirm">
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

const props = withDefaults(defineProps<{ modelValue: TaskInfo; initialSource?: 'product' | 'table' }>(), {
  initialSource: 'product',
})
const emit = defineEmits<{
  (e: 'apply', fields: Partial<TaskInfo>, aiFields: FillField[]): void
}>()

const fileRef = ref<HTMLInputElement | null>(null)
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

async function onFileChange(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  if (busy.value) return
  clear()
  error.value = ''
  appliedAt.value = 0
  if (!ALLOWED_TYPES.includes(file.type)) {
    error.value = '仅支持 JPG/PNG 图片'
    input.value = ''
    return
  }
  if (file.size > MAX_SIZE) {
    error.value = '图片不能超过 20MB'
    input.value = ''
    return
  }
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
    input.value = ''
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

.fill-hint,
.progress,
.fill-note {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.upload {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: var(--sp-2);
  align-self: flex-start;
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px dashed var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-bg);
  color: var(--c-primary);
  font-size: var(--fs-body);
  cursor: pointer;
}

.upload input {
  position: absolute;
  inset: 0;
  width: 100%;
  opacity: 0;
  cursor: pointer;
}

.upload:hover {
  border-color: var(--c-primary);
  background: var(--c-selected);
}

.upload:has(input:focus-visible) {
  box-shadow: var(--focus-ring);
}

.upload-text {
  font-weight: 600;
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
