<template>
  <article class="compare-product" :class="{ 'compare-product--own': own }" :aria-labelledby="`${id}-title`">
    <header class="product-head">
      <span class="product-icon"><AppIcon :name="own ? 'box' : 'compare'" /></span>
      <div class="product-title">
        <h3 :id="`${id}-title`">{{ title }}</h3>
        <p v-if="!expanded">{{ [product.name, product.brand, price].filter(Boolean).join(' · ') || '待录入商品资料' }}</p>
      </div>
      <span class="product-status" :data-complete="score === 100">
        <AppIcon v-if="score === 100" name="check" />{{ score === 100 ? '资料完整' : '待补充' }}
      </span>
      <button v-if="!own" type="button" class="action-button fold-button"
        :aria-label="`${expanded ? '折叠' : '展开'}${title}`" :aria-expanded="expanded" :aria-controls="`${id}-fields`"
        @click="emit('toggle')"><AppIcon name="chevron" /></button>
    </header>

    <div v-show="expanded" :id="`${id}-fields`" class="product-fields">
      <div class="product-identity">
        <div class="product-photo">
          <button v-if="product.image" type="button" class="photo-preview" :aria-label="`预览${title}图片`" @click="imageDialog?.showModal()">
            <img :src="product.image" alt="" />
          </button>
          <button v-else type="button" class="photo-preview empty-photo" :aria-label="`上传${title}图片`"
            :disabled="imageBusy" @click="picker?.click()"><AppIcon name="image" /><span>{{ imageBusy ? '读取中…' : '上传图片' }}</span></button>
          <input ref="picker" type="file" accept=".png,.jpg,.jpeg,.webp" :aria-label="`${title}图片文件`" hidden @change="pickImage" />
          <div v-if="product.image" class="photo-actions">
            <button type="button" :disabled="imageBusy" @click="picker?.click()">更换</button>
            <button type="button" :disabled="imageBusy" @click="product.image = ''; imageError = ''">移除</button>
          </div>
        </div>
        <div class="identity-fields">
          <label class="field">
            <span>商品名称 <span class="required">*</span></span>
            <input v-model="product.name" class="field-control" type="text" maxlength="100" required
              placeholder="例如 500 mL 通勤保温杯" :aria-invalid="Boolean(errors?.name)"
              :aria-describedby="errors?.name ? `${id}-name-error` : undefined" />
            <span v-if="errors?.name" :id="`${id}-name-error`" class="field-error">{{ errors.name }}</span>
          </label>
          <label class="field">
            <span>品牌</span>
            <input v-model="product.brand" class="field-control" type="text" maxlength="80" placeholder="品牌名称" />
          </label>
        </div>
      </div>
      <p v-if="imageError" role="alert" class="field-error">{{ imageError }}</p>

      <div>
        <label class="field" :for="`${id}-link`">商品链接</label>
        <div class="link-row">
          <input :id="`${id}-link`" v-model="product.source" type="url" class="field-control" maxlength="2048"
            placeholder="https://…" :aria-invalid="Boolean(errors?.source)"
            :aria-describedby="errors?.source ? `${id}-link-error` : undefined" />
          <button type="button" class="action-button" @click="emit('link')"><AppIcon name="link" /> 从链接导入</button>
        </div>
        <p v-if="errors?.source" :id="`${id}-link-error`" class="field-error">{{ errors.source }}</p>
      </div>

      <div class="price-fields">
        <label class="field">
          <span>报价</span>
          <input v-model="product.price" class="field-control" type="text" maxlength="14" placeholder="未录入"
            :inputmode="product.currency === 'JPY' ? 'numeric' : 'decimal'" :aria-invalid="Boolean(errors?.price)"
            :aria-describedby="errors?.price ? `${id}-price-error` : undefined" />
        </label>
        <div class="field">
          <label :for="`${id}-currency`">币种</label>
          <FieldSelect v-model="product.currency" :input-id="`${id}-currency`" class="currency-select" label="币种" :options="currencyOptions" />
        </div>
      </div>
      <p v-if="errors?.price" :id="`${id}-price-error`" class="field-error">{{ errors.price }}</p>
      <label class="field"><span>核心规格</span>
        <textarea v-model="product.specs" class="field-control" rows="2" maxlength="240" placeholder="容量、材质、重量等"></textarea>
      </label>
      <label class="field"><span>主要卖点</span>
        <textarea v-model="product.sellingPoints" class="field-control" rows="2" maxlength="240" placeholder="防漏、易清洗等"></textarea>
      </label>
      <details class="product-details">
        <summary>其他商品信息 <span>选填</span></summary>
        <textarea v-model="product.notes" aria-label="其他商品信息" class="field-control" rows="2" maxlength="500" placeholder="备注、采集时间或待核实信息"></textarea>
      </details>
      <details v-if="product.imported" class="product-details">
        <summary>查看已导入资料</summary>
        <p>{{ product.imported.source }}{{ product.imported.demo ? ' · 演示资料' : '' }}</p>
        <dl>
          <template v-for="entry in importedFields" :key="entry.label">
            <dt>{{ entry.label }}</dt><dd>{{ entry.value }}</dd>
          </template>
        </dl>
      </details>
      <div class="product-actions">
        <CompetitorBilingual :product="product" />
        <button type="button" class="action-button" :disabled="!canDuplicate" @click="emit('duplicate')">复制资料</button>
        <button v-if="!own" type="button" class="action-button remove-product"
          :aria-label="`删除${title}`" @click="emit('remove')"><AppIcon name="trash" /> 删除</button>
      </div>
    </div>
    <dialog v-if="product.image" ref="imageDialog" class="image-dialog" :aria-label="`${title}图片预览`" @click.self="imageDialog?.close()">
      <header><button class="action-button" type="button" aria-label="关闭图片预览" @click="imageDialog?.close()"><AppIcon name="close" /></button></header>
      <img :src="product.image" :alt="`${title}图片`" />
    </dialog>
  </article>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useId } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import CompetitorBilingual from './CompetitorBilingual.vue'
import { completeness, currencyOptions, type CompareProduct, type ProductErrors } from '@/data/comparisonWorkspace'
import { formatPrice, priceInMinorUnits } from '@/data/competitorProducts'

defineProps<{ title: string; own?: boolean; expanded: boolean; errors?: ProductErrors; canDuplicate: boolean }>()
const emit = defineEmits<{ toggle: []; link: []; duplicate: []; remove: [] }>()
const product = defineModel<CompareProduct>({ required: true })
const id = useId()
const score = computed(() => completeness(product.value))
const price = computed(() => {
  const units = priceInMinorUnits(product.value.price, product.value.currency)
  return units === null ? '' : formatPrice(units, product.value.currency)
})
const picker = ref<HTMLInputElement>()
const imageDialog = ref<HTMLDialogElement>()
const imageBusy = ref(false)
const imageError = ref('')
let disposed = false
onBeforeUnmount(() => { disposed = true })

const importedFields = computed(() => {
  const fields = product.value.imported?.fields
  if (!fields) return []
  return [
    { label: '名称', value: fields.name }, { label: '品牌', value: fields.brand },
    { label: '报价', value: fields.price && `${fields.currency} ${fields.price}` },
    { label: '来源', value: fields.source }, { label: '规格', value: fields.specs },
    { label: '卖点', value: fields.sellingPoints }, { label: '备注', value: fields.notes },
  ].filter(({ value }) => value)
})

async function pickImage(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || imageBusy.value) return
  imageError.value = ''
  if (!/\.(png|jpe?g|webp)$/i.test(file.name) || file.size > 8 * 1024 * 1024) {
    imageError.value = '请选择不超过 8 MB 的 JPG、PNG 或 WebP 图片。'
    return
  }
  imageBusy.value = true
  try {
    const bitmap = await createImageBitmap(file)
    try {
      if (disposed) return
      const scale = Math.min(1, 960 / Math.max(bitmap.width, bitmap.height))
      const canvas = document.createElement('canvas')
      canvas.width = Math.max(1, Math.round(bitmap.width * scale))
      canvas.height = Math.max(1, Math.round(bitmap.height * scale))
      const context = canvas.getContext('2d')
      if (!context) throw new Error('Image preview unavailable')
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
      product.value.image = canvas.toDataURL('image/webp', .76)
    } finally {
      bitmap.close()
    }
  } catch {
    if (!disposed) imageError.value = '无法读取这张图片，请更换文件。'
  } finally {
    imageBusy.value = false
  }
}
</script>

<style scoped>
.compare-product { display: grid; align-content: start; min-width: 0; border: 1px solid var(--c-line); border-radius: var(--r-card); background: #fff; }
.compare-product--own { background: #eaf6fc; border-color: #bdddea; }
.product-head { display: flex; align-items: center; gap: 10px; padding: 14px 16px; min-width: 0; }
.product-icon { display: grid; place-items: center; flex: none; width: 36px; height: 36px; border-radius: 10px; background: #eaf6fc; color: #20678b; }
.compare-product--own .product-icon { background: #d7edf7; }
.product-title { flex: 1; min-width: 0; }
.product-title h3 { margin: 0; font-size: 15px; }
.product-title p { margin: 2px 0 0; font-size: 12px; color: var(--c-ink-2); overflow-wrap: anywhere; }
.product-status { display: inline-flex; align-items: center; gap: 4px; flex: none; border-radius: 20px; padding: 3px 8px; background: #f0f5f8; color: #365b6e; font-size: 12px; white-space: nowrap; }
.product-status[data-complete="true"] { color: var(--c-green); background: var(--c-green-bg); }
.fold-button { min-height: 36px; width: 36px; padding: 0; flex: none; }
.fold-button[aria-expanded="true"] .app-icon { rotate: 90deg; }
.product-fields { display: grid; gap: 12px; padding: 14px 16px 16px; border-top: 1px solid var(--c-line); }
.product-identity { display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 12px; }
.identity-fields, .field { display: grid; gap: 4px; min-width: 0; }
.identity-fields { gap: 10px; }
.field { color: var(--c-ink); font-weight: 650; font-size: 13px; }
.field-control { width: 100%; min-width: 0; font-weight: 400; background-color: #fff; scroll-margin-top: calc(var(--topbar-h) + 16px); }
textarea.field-control { min-height: 64px; resize: vertical; }
.link-row, .price-fields { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px; align-items: end; }
.link-row { margin-top: 4px; }
.link-row > button { white-space: nowrap; padding-inline: 10px; }
.price-fields { grid-template-columns: minmax(0, 1fr) minmax(110px, 43%); }
.price-fields :deep(.currency-select) { padding-inline: 8px; font-weight: 400; }
.price-fields :deep(.currency-select > span) { overflow-wrap: anywhere; line-height: 1.25; }
.required, .field-error { color: var(--c-red); }
.field-error { margin: 0; font-size: 12px; font-weight: 500; }
.field-control[aria-invalid="true"] { border-color: var(--c-red); }
.photo-preview { width: 100%; aspect-ratio: 1; display: grid; place-content: center; overflow: hidden; cursor: pointer; border: 1px solid var(--c-line); border-radius: var(--r-control); padding: 0; background: #f7fbfd; color: var(--c-primary); }
.photo-preview img { display: block; width: 100%; height: 100%; object-fit: contain; }
.photo-preview:has(img) { display: block; }
.empty-photo { gap: 5px; justify-items: center; border-style: dashed; font: inherit; font-size: 12px; }
.empty-photo .app-icon { width: 22px; height: 22px; }
.photo-actions { display: flex; justify-content: space-between; }
.photo-actions button { min-height: 28px; padding: 0 2px; border: 0; background: transparent; color: var(--c-primary); cursor: pointer; font: inherit; font-size: 12px; }
.product-details { border-top: 1px solid var(--c-line); }
.product-details summary { padding: 8px 0; cursor: pointer; color: var(--c-primary); font-weight: 600; }
.product-details summary span, .product-details p, .product-details dt { color: var(--c-ink-2); font-size: 12px; }
.product-details p, .product-details dl { margin: 0 0 8px; }
.product-details dl { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 5px 10px; }
.product-details dd { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.product-actions { display: flex; flex-wrap: wrap; gap: 6px; align-items: start; }
.product-actions :deep(.bilingual) { padding: 0; border: 0; box-shadow: none; background: transparent; max-width: 100%; }
.product-actions .remove-product { color: var(--c-red); }
.image-dialog { width: min(720px, calc(100% - 28px)); max-height: 90dvh; padding: 12px; border: 1px solid var(--c-line); border-radius: var(--r-card); }
.image-dialog::backdrop { background: #17364a88; }
.image-dialog header { display: flex; justify-content: end; margin-bottom: 8px; }
.image-dialog img { display: block; max-width: 100%; max-height: 74dvh; margin: auto; }
@media (max-width: 400px) { .product-identity { grid-template-columns: 66px minmax(0, 1fr); gap: 8px; } .product-fields, .product-head { padding-inline: 12px; } }
</style>
