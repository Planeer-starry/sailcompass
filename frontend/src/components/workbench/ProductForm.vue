<template>
  <form class="product-form" novalidate @submit.prevent="onSubmit">
    <p v-if="error" class="form-error" role="alert">{{ error }}</p>

    <div class="field">
      <label class="field-label" for="pf-product">产品名称 <span class="required">*</span></label>
      <input
        id="pf-product"
        ref="productRef"
        v-model="product"
        class="control"
        type="text"
        aria-required="true"
        :aria-invalid="Boolean(error)"
        placeholder="例如：实木餐桌、蓝牙耳机、宠物饮水机"
      />
      <p class="field-help">写清是什么、有什么特点</p>
    </div>

    <div class="field product-detail">
      <label class="field-label" for="pf-selling-points">核心卖点</label>
      <textarea
        id="pf-selling-points"
        v-model="sellingPoints"
        class="control textarea"
        rows="3"
        placeholder="例如：12 小时保温、防漏、适合通勤（只写卖点，规格填下方参数）"
      ></textarea>
      <p class="field-help">写功效、场景、人群等卖点；容量、尺寸、材质等规格请填参数框</p>
    </div>

    <div class="field product-detail">
      <label class="field-label" for="pf-params">产品参数</label>
      <textarea
        id="pf-params"
        v-model="params"
        class="control textarea"
        rows="3"
        placeholder="例如：容量 500ml、高 22cm、重 280g"
      ></textarea>
      <p class="field-help">容量、尺寸、材质等关键参数</p>
    </div>

    <div class="field">
      <label class="field-label" for="pf-category">产品种类</label>
      <FieldSelect input-id="pf-category" label="产品种类" described-by="pf-category-help"
        :model-value="modelValue.category" :options="categoryOptions"
        :menu-max-height="320" :menu-max-width="540" shared-transition @update:model-value="patch('category', $event)" />
      <p id="pf-category-help" class="field-help">拿不准就选「{{ RECOMMEND_CATEGORY }}」</p>
    </div>

    <div class="field-row">
      <div class="field">
        <label class="field-label" for="pf-platform">目标平台</label>
        <FieldSelect input-id="pf-platform" label="目标平台" described-by="pf-platform-help"
          :model-value="modelValue.platform" :options="platformOptions" :menu-max-height="320"
          shared-transition @update:model-value="patch('platform', $event)" />
        <p id="pf-platform-help" class="field-help">在哪个渠道卖，例如 Amazon</p>
      </div>
      <div class="field">
        <label class="field-label" for="pf-market">目标站点 / 市场</label>
        <FieldSelect input-id="pf-market" label="目标站点 / 市场" described-by="pf-market-help"
          :model-value="modelValue.market" :options="marketOptions" :menu-max-height="320"
          shared-transition @update:model-value="patch('market', $event)" />
        <p id="pf-market-help" class="field-help">卖给哪个国家或地区，例如美国</p>
      </div>
    </div>

    <fieldset class="field languages">
      <legend class="field-label">目标语言（最多 {{ MAX_LANGUAGES }} 种，已选 {{ modelValue.languages.length }}/{{ MAX_LANGUAGES }}）</legend>
      <LanguageChips :languages="catalog.languages" :selected="modelValue.languages"
        :limit="MAX_LANGUAGES" @toggle="toggleLanguage" />
      <p v-if="atLimit" class="field-help">已达到 {{ MAX_LANGUAGES }} 种语言上限，取消一个后可再选。</p>
    </fieldset>

    <div class="actions">
      <button type="submit" class="btn-primary" :disabled="submitting">
        {{ submitting ? '生成中…' : '生成出海报告' }}
        <AppIcon v-if="!submitting" name="arrow" />
      </button>
      <slot name="actions-extra" />
      <button type="button" class="btn-ghost" @click="openClear">清空资料</button>
    </div>

    <Transition name="dialog-layer">
      <div v-if="clearOpen" class="modal-backdrop" @click.self="closeClear">
        <div ref="clearModalEl" class="modal dialog-layer-panel" role="dialog" aria-modal="true" aria-labelledby="pf-clear-title">
          <h3 id="pf-clear-title" class="modal-title">清空产品资料？</h3>
          <p class="modal-text">将清空表单中的 7 项资料。已保存的资料可从草稿箱继续编辑。</p>
          <div class="modal-actions">
            <button type="button" class="btn-ghost" @click="closeClear">取消</button>
            <button type="button" class="btn-danger" @click="confirmClear">确认清空</button>
          </div>
        </div>
      </div>
    </Transition>
  </form>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import type { TaskInfo } from '@/api/endpoints/tasks'
import type { CatalogGroup } from '@/api/endpoints/catalog'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import LanguageChips from '@/components/common/LanguageChips.vue'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { useCatalogStore } from '@/stores/catalog'

const MAX_LANGUAGES = 3
const RECOMMEND_CATEGORY = '帮我推荐'
const REQUIRED_MESSAGE = '请填写产品名'

const props = withDefaults(defineProps<{ modelValue: TaskInfo; submitting?: boolean }>(), {
  submitting: false,
})
const emit = defineEmits<{
  (e: 'update:modelValue', value: TaskInfo): void
  (e: 'submit', value: TaskInfo): void
  (e: 'clear'): void
}>()

const catalog = useCatalogStore()
const categoryOptions = computed(() => [
  { value: '', label: RECOMMEND_CATEGORY },
  ...catalog.categories.map((value) => ({ value, label: value })),
])
const platformOptions = computed(() => groupedOptions(catalog.platforms, '未选（按站点推断）'))
const marketOptions = computed(() => groupedOptions(catalog.markets, '未选'))
const error = ref('')
const clearOpen = ref(false)
const productRef = ref<HTMLInputElement | null>(null)
const clearModalEl = ref<HTMLElement | null>(null)

useFocusTrap(clearModalEl, clearOpen, closeClear)

onMounted(() => {
  void catalog.load()
})

function patch<K extends keyof TaskInfo>(key: K, value: TaskInfo[K]): void {
  emit('update:modelValue', { ...props.modelValue, [key]: value })
}

const product = computed({
  get: () => props.modelValue.product,
  set: (value: string) => {
    patch('product', value)
    if (error.value) error.value = ''
  },
})

const sellingPoints = computed({
  get: () => props.modelValue.selling_points,
  set: (value: string) => patch('selling_points', value),
})

const params = computed({
  get: () => props.modelValue.params,
  set: (value: string) => patch('params', value),
})

const atLimit = computed(() => props.modelValue.languages.length >= MAX_LANGUAGES)

function toggleLanguage(value: string): void {
  const selected = props.modelValue.languages
  if (selected.includes(value)) {
    patch(
      'languages',
      selected.filter((item) => item !== value),
    )
  } else if (!atLimit.value) {
    patch('languages', [...selected, value])
  }
}

function groupedOptions(groups: CatalogGroup[], initialLabel: string) {
  return [
    { value: '', label: initialLabel },
    ...groups.flatMap(({ group, items }) => items.map((value) => ({ value, label: value, group }))),
  ]
}

async function onSubmit(): Promise<void> {
  if (props.submitting) return
  if (!props.modelValue.product.trim()) {
    error.value = REQUIRED_MESSAGE
    await nextTick()
    productRef.value?.focus()
    return
  }
  error.value = ''
  emit('submit', props.modelValue)
}

function openClear(): void {
  clearOpen.value = true
}

function closeClear(): void {
  clearOpen.value = false
}

function confirmClear(): void {
  error.value = ''
  clearOpen.value = false
  emit('clear')
  emit('update:modelValue', {
    product: '',
    selling_points: '',
    params: '',
    category: '',
    platform: '',
    market: '',
    languages: [],
  })
}
</script>

<style scoped>
.product-form {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--sp-4);
}

.product-form > :not(.product-detail) {
  grid-column: 1 / -1;
}

.form-error {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  min-width: 0;
}

.field-row {
  display: flex;
  gap: var(--sp-4);
}

.field-row > .field {
  flex: 1 1 0;
}

.field-label {
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  font-weight: 600;
  color: var(--c-ink);
}

.required {
  color: var(--c-red);
}

.control {
  width: 100%;
  min-height: var(--h-control);
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.control:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.textarea {
  min-height: calc(var(--h-control) * 2);
  resize: vertical;
}

.field-help {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.languages {
  margin: 0;
  padding: 0;
  border: 0;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-3);
  padding-top: var(--sp-4);
  border-top: 1px solid var(--c-line);
}

.btn-primary,
.btn-ghost,
.btn-danger {
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border-radius: var(--r-control);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  cursor: pointer;
}

.btn-primary {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--sp-2);
  border: 1px solid var(--c-primary);
  background: var(--surface-action);
  color: var(--c-card);
  font-weight: 600;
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
  border: 1px solid var(--c-selected-line);
  background: var(--surface-day);
  color: var(--c-primary);
}

.btn-ghost:hover {
  background: var(--c-selected);
}

.btn-danger {
  border: 1px solid var(--c-red);
  background: var(--c-red);
  color: var(--c-card);
}

.btn-primary:focus-visible,
.btn-ghost:focus-visible,
.btn-danger:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--sp-4);
  background: rgb(18 45 82 / 34%);
}

.modal {
  width: min(420px, 100%);
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-6);
  border: 1px solid #fff;
  background: var(--surface-day);
  border-radius: var(--r-card);
  box-shadow: 0 24px 64px #173e7440;
}

.modal-title {
  margin: 0;
  font-size: var(--fs-section);
  line-height: var(--lh-section);
  color: var(--c-ink);
}

.modal-text {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--sp-3);
}

@media (max-width: 767px) {
  .product-form {
    grid-template-columns: minmax(0, 1fr);
  }

  .field-row {
    flex-direction: column;
  }
}
</style>
