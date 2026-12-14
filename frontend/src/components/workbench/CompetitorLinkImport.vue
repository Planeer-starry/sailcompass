<template>
  <section class="link-import" :class="flat ? 'link-import--flat' : 'bento-inset'" :aria-labelledby="`${fieldId}-heading`">
    <h3 :id="`${fieldId}-heading`" :class="{ 'visually-hidden': flat }"><AppIcon name="link" /> 从链接导入</h3>
    <label v-if="flat" :for="fieldId" class="flat-source-label">公开商品链接</label>
    <p v-else class="import-hint">粘贴公开商品页链接，导入后可核对{{ workbench ? '名称、规格与卖点' : '名称、报价、规格与卖点' }}。</p>
    <div class="import-controls">
      <input
        class="field-control"
        :id="fieldId"
        type="url"
        :aria-label="workbench ? '商品链接' : own ? '自家商品链接' : '竞品商品链接'"
        placeholder="https://…"
        maxlength="2048"
        :value="product.source"
        :aria-invalid="Boolean(sourceError)"
        :aria-describedby="sourceError ? `${fieldId}-validation` : undefined"
        @input="emit('updateSource', ($event.target as HTMLInputElement).value)"
        @keydown.enter.prevent="startImport"
      />
      <button class="action-button action-button--primary" type="button" :disabled="pending || !product.source.trim()" @click="startImport">
        {{ pending ? '读取中…' : '导入资料' }}
      </button>
    </div>
    <p v-if="sourceError" :id="`${fieldId}-validation`" class="import-error">{{ sourceError }}</p>
    <p v-if="pending" role="status" class="import-state">正在读取商品链接…</p>
    <p v-else-if="error" role="alert" class="import-error">{{ error }}</p>
    <p v-else-if="notice" role="status" class="import-state">{{ notice }}</p>
    <p v-else-if="flat && !preview" class="import-state">等待导入</p>

    <fieldset v-if="preview" class="import-preview bento-inset">
      <legend class="visually-hidden">核对导入资料</legend>
      <strong aria-hidden="true">核对导入资料</strong>
      <p>{{ demo ? '当前是演示资料。' : '' }}已填写的字段默认保留，勾选后才覆盖。</p>
      <p v-if="!workbench && !preview.price">
        未获取到可核实的报价，可手动填写。
        <a :href="importedUrl" target="_blank" rel="noopener noreferrer">查看商品原页</a>
      </p>
      <label v-for="choice in choices" :key="choice.key">
        <input v-model="selected" type="checkbox" :value="choice.key" />
        <span>
          <strong>{{ choice.label }}</strong>
          <span>{{ choice.value }}</span>
          <small v-if="currentFields[choice.key] && currentFields[choice.key] !== choice.value">
            当前 {{ currentFields[choice.key] }}
          </small>
        </span>
      </label>
      <div class="preview-actions">
        <button type="button" class="action-button action-button--primary" :disabled="!selected.length" @click="apply">填入所选资料</button>
        <button type="button" class="action-button" @click="discardPreview">放弃预览</button>
      </div>
    </fieldset>
  </section>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, useId, watch } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'
import { competitorRequestError, importCompetitor } from '@/api/endpoints/competitors'
import { formatPrice, priceInMinorUnits, quoteToDraft, sourceUrl, type ImportPatch, type ProductDraft } from '@/data/competitorProducts'

const props = defineProps<{ product: Omit<ProductDraft, 'id'>; own?: boolean; workbench?: boolean; flat?: boolean; sourceError?: string }>()
const emit = defineEmits<{
  updateSource: [value: string]
  apply: [patch: ImportPatch, demo: boolean]
}>()

const fieldId = useId()
const pending = ref(false)
const error = ref('')
const notice = ref('')
const preview = ref<ImportPatch | null>(null)
const importedUrl = ref('')
const demo = ref(false)
let request: AbortController | undefined

const importFields = [
  { key: 'name', label: '商品名称' },
  { key: 'price', label: '报价和币种' },
  { key: 'specs', label: '核心规格' },
  { key: 'sellingPoints', label: '主要卖点' },
] as const

type ImportField = (typeof importFields)[number]['key']
const selected = ref<ImportField[]>([])

function priceLabel(price = '', currency?: ProductDraft['currency']): string {
  if (!price.trim() || !currency) return ''
  const units = priceInMinorUnits(price, currency)
  return units === null ? `${currency} ${price}` : formatPrice(units, currency)
}

const currentFields = computed(() => ({
  name: props.product.name.trim(),
  price: priceLabel(props.product.price, props.product.currency),
  specs: props.product.specs.trim(),
  sellingPoints: props.product.sellingPoints.trim(),
}))

const choices = computed(() => importFields.flatMap(({ key, label }) => {
  const record = preview.value
  if (!record || (props.workbench && key === 'price')) return []
  const value = key === 'price' ? priceLabel(record.price, record.currency) : record[key]
  return value ? [{ key, label, value }] : []
}))

function recognisedText(value: unknown, max: number): string | undefined {
  if (typeof value !== 'string') return
  return value.trim().slice(0, max) || undefined
}

function discardPreview(): void {
  preview.value = null
  selected.value = []
  importedUrl.value = ''
  demo.value = false
}

function cancelRequest(): void {
  request?.abort()
  request = undefined
  pending.value = false
}

watch(() => props.product.source, () => {
  cancelRequest()
  discardPreview()
  error.value = ''
  notice.value = ''
}, { flush: 'sync' })

watch(currentFields, (fields, previous) => {
  selected.value = selected.value.filter((key) => fields[key] === previous[key])
})

async function startImport(): Promise<void> {
  if (pending.value || !props.product.source.trim()) return
  discardPreview()
  error.value = ''
  notice.value = ''
  const url = sourceUrl(props.product.source)
  if (!url || url.length > 2048) {
    error.value = '请粘贴有效的 HTTP 或 HTTPS 商品链接。'
    return
  }

  const controller = new AbortController()
  request = controller
  pending.value = true
  try {
    const response = await importCompetitor(url, controller.signal)
    if (request !== controller || url !== sourceUrl(props.product.source)) return
    const record = response?.product
    if (!record) throw new Error('Missing product')
    demo.value = response.demo === true
    preview.value = {
      name: recognisedText(record.name, 100),
      specs: recognisedText(record.specs, 240),
      sellingPoints: recognisedText(record.selling_points, 240),
      ...quoteToDraft(record.quote),
    }
    if (!choices.value.length) {
      discardPreview()
      error.value = '未识别到可填入的商品资料，可以继续手动录入。'
      return
    }
    importedUrl.value = url
    selected.value = choices.value.filter(({ key }) => !currentFields.value[key]).map(({ key }) => key)
  } catch (cause) {
    if (request === controller) error.value = competitorRequestError(cause, '链接导入', '请手动录入或稍后重试。')
  } finally {
    if (request === controller) {
      request = undefined
      pending.value = false
    }
  }
}

function apply(): void {
  const record = preview.value
  const fields = selected.value
  if (!record || !fields.length || importedUrl.value !== sourceUrl(props.product.source)) return
  const patch: ImportPatch = {}
  if (fields.includes('name') && record.name) patch.name = record.name
  if (fields.includes('specs') && record.specs) patch.specs = record.specs
  if (fields.includes('sellingPoints') && record.sellingPoints) patch.sellingPoints = record.sellingPoints
  if (fields.includes('price') && record.price && record.currency) {
    patch.price = record.price
    patch.currency = record.currency
  }
  emit('apply', patch, demo.value)
  const appliedDemo = demo.value
  const needsPrice = !props.workbench && !record.price && !props.product.price.trim()
  discardPreview()
  notice.value = appliedDemo ? '已填入演示资料，请核对实际商品信息。'
    : needsPrice ? '已填入所选资料。报价未获取，请核对商品原页后手动填写。'
      : '资料已填入，可以继续核对和编辑。'
}

onUnmounted(cancelRequest)
</script>

<style scoped>
.link-import {
  --bento-surface: var(--bento-tint);
  display: grid;
  gap: var(--sp-2);
  min-width: 0;
  padding: var(--sp-3);
}
.link-import--flat { padding: 0; gap: 4px; }
.flat-source-label { font-weight: 650; }
.link-import--flat .import-preview { background: var(--c-bg); }

.link-import h3 {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  margin: 0;
  color: var(--c-primary);
  font-size: var(--fs-body);
}

.import-hint, .import-state, .import-error, .import-preview > p {
  margin: 0;
  color: var(--c-ink-2);
}

.import-error { color: var(--c-red); }

.import-controls, .preview-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.import-controls > input {
  flex: 1 1 160px;
}

.link-import input:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.import-preview {
  display: grid;
  gap: var(--sp-2);
  min-width: 0;
  margin: 0;
  padding: var(--sp-3);
}


.import-preview label {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-2);
  min-height: var(--h-control);
  padding: var(--sp-2) 0;
  border-bottom: 1px solid var(--c-line);
  overflow-wrap: anywhere;
}

.import-preview label span { display: grid; min-width: 0; }
.import-preview small { color: var(--c-ink-2); }
@media (prefers-reduced-motion: no-preference) {
  .import-preview { animation: panel-arrival var(--motion-enter) both; }
}
</style>
