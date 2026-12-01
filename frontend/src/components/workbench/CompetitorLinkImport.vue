<template>
  <section class="link-import" :aria-labelledby="`${fieldId}-heading`">
    <h3 :id="`${fieldId}-heading`"><AppIcon name="link" /> 从链接导入</h3>
    <p class="import-hint">贴入公开商品页链接，核对识别结果后再填入。</p>
    <div class="import-controls">
      <input
        :id="fieldId"
        type="url"
        aria-label="竞品商品链接"
        placeholder="https://…"
        maxlength="2048"
        :value="product.source"
        :aria-invalid="Boolean(sourceError)"
        :aria-describedby="sourceError ? `${fieldId}-validation` : undefined"
        @input="emit('updateSource', ($event.target as HTMLInputElement).value)"
        @keydown.enter.prevent="startImport"
      />
      <button type="button" :disabled="pending || !product.source.trim()" @click="startImport">
        {{ pending ? '读取中…' : '导入资料' }}
      </button>
    </div>
    <p v-if="sourceError" :id="`${fieldId}-validation`" class="import-error">{{ sourceError }}</p>
    <p v-if="pending" role="status" class="import-state">正在读取商品链接…</p>
    <p v-else-if="error" role="alert" class="import-error">{{ error }}</p>
    <p v-else-if="notice" role="status" class="import-state">{{ notice }}</p>

    <fieldset v-if="preview" class="import-preview">
      <legend>核对导入资料</legend>
      <p>已填写的字段默认保留，勾选后才覆盖。</p>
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
        <button type="button" class="apply-button" :disabled="!selected.length" @click="apply">填入所选资料</button>
        <button type="button" class="discard-button" @click="discardPreview">放弃预览</button>
      </div>
    </fieldset>
  </section>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, useId, watch } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'
import { competitorRequestError, importCompetitor } from '@/api/endpoints/competitors'
import { formatPrice, priceInMinorUnits, quoteToDraft, sourceUrl, type ImportPatch, type ProductDraft } from '@/data/competitorProducts'

const props = defineProps<{ product: ProductDraft; sourceError?: string }>()
const emit = defineEmits<{
  updateSource: [value: string]
  apply: [patch: ImportPatch]
}>()

const fieldId = useId()
const pending = ref(false)
const error = ref('')
const notice = ref('')
const preview = ref<ImportPatch | null>(null)
const importedUrl = ref('')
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
  if (!record) return []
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
  emit('apply', patch)
  discardPreview()
  notice.value = '资料已填入，可以继续核对和编辑。'
}

onUnmounted(cancelRequest)
</script>

<style scoped>
.link-import {
  display: grid;
  gap: var(--sp-2);
  min-width: 0;
  padding: var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-selected);
}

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
  min-width: 0;
  min-height: var(--h-control);
  padding: 8px 10px;
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font: inherit;
}

.link-import button {
  min-height: var(--h-control);
  padding: 0 var(--sp-3);
  border: 1px solid var(--c-primary);
  border-radius: var(--r-control);
  background: var(--c-primary);
  color: var(--c-card);
  font: inherit;
  font-weight: 700;
  cursor: pointer;
}

.link-import button:disabled {
  border-color: var(--c-line);
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: default;
}

.link-import .discard-button {
  border-color: var(--c-line);
  background: var(--c-card);
  color: var(--c-primary);
}

.link-import :is(input, button):focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.import-preview {
  display: grid;
  gap: var(--sp-2);
  min-width: 0;
  margin: 0;
  padding: var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
}

.import-preview legend { padding: 0 var(--sp-1); font-weight: 750; }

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
</style>
