<template>
  <div class="table-fill">
    <PhotoPicker v-model="photo" photo-label="商品表格" :title="readDocument ? '拖入商品表格或照片' : undefined"
      :hint="readDocument ? '文档或表格最大 8 MB。拍照时请拍清表头和商品行，照片最大 20 MB。' : '拍清表头和商品行，JPG 或 PNG，最大 20 MB。'"
      :document-types="readDocument ? documentFileTypes : undefined" :read-document="importDocument" :disabled="disabled" />
    <div v-if="photo" class="actions">
      <button type="button" class="action primary" :disabled="busy || disabled" @click="run">
        {{ busy ? '正在识别表格…' : result ? '重新识别表格' : '识别表格' }}
      </button>
      <button v-if="busy" type="button" class="action" @click="cancel">取消识别</button>
    </div>
    <p v-if="busy" class="intro" role="status">正在读取表头和商品行…</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>

    <section v-if="result" class="table-review" aria-labelledby="table-review-title">
      <h4 id="table-review-title">核对表格识别结果</h4>
      <p v-if="result.demo" class="warning">当前为演示识别结果。</p>
      <ul v-if="warnings.length" class="warning">
        <li v-for="(warning, index) in warnings" :key="index">{{ warning }}</li>
      </ul>
      <p v-if="!products.length" class="error" role="alert">没有识别到商品行，请重新拍摄含表头和商品资料的区域。</p>
      <div v-else-if="products.length > 1" class="product-select">
        <label for="ptf-row">选择本次要填入的商品</label>
        <FieldSelect v-model="activeIndex" input-id="ptf-row" label="选择本次要填入的商品"
          :options="productOptions" :menu-max-height="320" :menu-max-width="540" />
      </div>

      <template v-if="product">
        <p v-if="!rows.length" class="intro" role="status">可填字段与表单现有值一致，或该行没有可填资料。</p>
        <template v-else>
          <p class="intro">已预选识别明确的空白字段。改动已有资料或低置信字段时，请手动勾选。</p>
          <ul class="field-list">
            <li v-for="row in rows" :key="row.key" class="field-row">
              <label>
                <input type="checkbox" v-model="selected" :value="row.key" :disabled="!row.valid" />
                {{ FIELD_LABELS[row.key] }}
              </label>
              <div class="field-values">
                <span v-if="row.before" class="old">当前 {{ row.before }}</span>
                <strong>{{ row.after }}</strong>
                <span v-if="row.uncertain" class="warning badge">请核对</span>
                <span v-if="!row.valid" class="warning badge">请手动选择标准选项</span>
              </div>
              <p v-if="row.evidence" class="evidence">表格原文 {{ row.evidence }}</p>
            </li>
          </ul>
        </template>
      </template>
      <div class="actions">
        <button v-if="rows.length" type="button" class="action primary" :disabled="!selected.length || disabled" @click="apply">
          一键填入{{ selected.length ? `（${selected.length} 项）` : '' }}
        </button>
        <button type="button" class="action" @click="result = null">丢弃识别结果</button>
      </div>
    </section>
    <p v-if="notice" class="notice" role="status">{{ notice }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { documentFileTypes } from '@/api/endpoints/fileIntake'
import { recognizeProductTable, type ProductTableRow } from '@/api/endpoints/photoIntake'
import type { TaskInfo } from '@/api/endpoints/tasks'
import FieldSelect from '@/components/common/FieldSelect.vue'
import PhotoPicker from '@/components/common/PhotoPicker.vue'
import { usePhotoRecognition } from '@/composables/usePhotoRecognition'
import { useCatalogStore } from '@/stores/catalog'

type Field = keyof TaskInfo
const FIELD_LABELS: Record<Field, string> = {
  product: '产品名称', selling_points: '核心卖点', params: '产品参数', category: '产品种类',
  platform: '目标平台', market: '目标站点', languages: '目标语言',
}

const props = defineProps<{
  modelValue: TaskInfo
  disabled?: boolean
  readDocument?: (file: File, signal: AbortSignal) => string | void | Promise<string | void>
}>()
const emit = defineEmits<{ apply: [patch: Partial<TaskInfo>, uncertain: Field[]] }>()
const catalog = useCatalogStore()
const { photo, result, busy, error, run, cancel } = usePhotoRecognition(
  recognizeProductTable, '当前服务尚未开通表格识别。可在下方手动填写产品资料。', '商品资料表',
)

async function importDocument(file: File, signal: AbortSignal) {
  const message = await props.readDocument?.(file, signal)
  if (message && !signal.aborted) photo.value = null
  return message
}
const notice = ref('')
const activeIndex = ref('')
const selected = ref<Field[]>([])
const products = computed(() => Array.isArray(result.value?.products)
  ? result.value.products.filter((item) => item?.fields && typeof item.fields === 'object' && !Array.isArray(item.fields)) : [])
const productOptions = computed(() => [
  { value: '', label: '请选择商品' },
  ...products.value.map((item, index) => ({ value: String(index), label: productLabel(item, index) })),
])
const warnings = computed(() => Array.isArray(result.value?.warnings) ? result.value.warnings.filter((item) => typeof item === 'string' && item.trim()) : [])
const product = computed(() => activeIndex.value === '' ? null : products.value[Number(activeIndex.value)] ?? null)

function display(value: unknown): string {
  if (typeof value === 'string') return value.trim()
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string').join('、') : ''
}

function supported(key: Field, value: string | string[]): boolean {
  switch (key) {
    case 'category': return typeof value === 'string' && catalog.categories.includes(value)
    case 'platform': return catalog.platforms.some((group) => typeof value === 'string' && group.items.includes(value))
    case 'market': return catalog.markets.some((group) => typeof value === 'string' && group.items.includes(value))
    case 'languages':
      return Array.isArray(value) && value.length <= 3 && value.every((lang) => catalog.languages.some(({ value }) => value === lang))
    default: return typeof value === 'string'
  }
}

const rows = computed(() => {
  const item = product.value
  if (!item) return []
  return (Object.keys(FIELD_LABELS) as Field[]).flatMap((key) => {
    const raw = item.fields[key]
    const value = typeof raw === 'string' ? raw.trim() : Array.isArray(raw)
      ? [...new Set(raw.map((entry) => typeof entry === 'string' ? entry.trim() : '').filter(Boolean))] : ''
    const before = display(props.modelValue[key])
    const after = display(value)
    if (!after || before === after) return []
    return [{
      key, value, before, after,
      valid: supported(key, value),
      uncertain: !Array.isArray(item.uncertain) || item.uncertain.includes(key),
      evidence: display(item.evidence?.[key]),
    }]
  })
})

watch(result, () => {
  activeIndex.value = products.value.length === 1 ? '0' : ''
  if (result.value) notice.value = ''
})
watch(product, () => {
  selected.value = result.value?.demo ? [] : rows.value.filter((row) => row.valid && !row.before && !row.uncertain).map(({ key }) => key)
})
watch(() => props.modelValue, (current, previous) => {
  selected.value = selected.value.filter((key) => display(current[key]) === display(previous[key]))
})
watch(photo, (file) => { if (file) notice.value = '' })

function productLabel(item: ProductTableRow, index: number): string {
  return display(item.label) || display(item.fields.product) || `商品 ${index + 1}`
}

function apply(): void {
  const chosen = rows.value.filter(({ key, valid }) => valid && selected.value.includes(key))
  if (!chosen.length) return
  const patch = Object.fromEntries(chosen.map(({ key, value }) => [key, value])) as Partial<TaskInfo>
  emit('apply', patch, chosen.filter(({ uncertain }) => uncertain).map(({ key }) => key))
  photo.value = null
  notice.value = `已填入 ${chosen.length} 项商品资料，可在下方继续核对和编辑。`
}
</script>

<style scoped>
.table-fill, .table-review, .product-select { display: grid; gap: var(--sp-2); min-width: 0; }
.table-review { padding-top: var(--sp-3); border-top: 1px solid var(--c-line); }
h4, p, ul { margin: 0; overflow-wrap: anywhere; }
.intro, .old, .evidence { color: var(--c-ink-2); }
.notice { color: var(--c-green); }
.error { color: var(--c-red); }
.warning { padding: var(--sp-1) var(--sp-2); border-radius: var(--r-control); background: var(--c-yellow-bg); color: var(--c-yellow); }
ul.warning { padding-inline-start: var(--sp-8); }
.badge { flex: none; }
.field-list { display: grid; gap: var(--sp-2); padding: 0; list-style: none; }
.field-row { display: grid; gap: var(--sp-1); padding: 0 var(--sp-3) var(--sp-2); border: 1px solid var(--c-line); border-radius: var(--r-control); }
label { font-weight: 650; }
.field-row label { display: flex; align-items: center; gap: var(--sp-2); min-height: var(--h-control); cursor: pointer; }
.field-row input { margin: 0; accent-color: var(--c-primary); }
.field-values { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--sp-2); min-width: 0; white-space: pre-wrap; }
.field-values strong, .field-values .old { min-width: 0; overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.action { min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); color: var(--c-ink); background: var(--c-card); font: inherit; cursor: pointer; }
.primary { color: var(--c-card); background: var(--c-primary); border-color: var(--c-primary); font-weight: 650; }
.action:hover:not(:disabled) { border-color: var(--c-primary); }
.primary:hover:not(:disabled) { background: var(--c-primary-hover); }
.action:disabled { background: var(--c-disabled); color: var(--c-ink-2); border-color: var(--c-line); cursor: default; }
.action:focus-visible, input:focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
