<template>
  <details class="selection-panel">
    <summary>导入市场观测数据 <small v-if="loading" role="status">正在读取导入记录…</small><small v-else-if="datasets.length">{{ stale ? '上次读取' : '已保存' }} {{ datasets.length }} 份数据集</small></summary>
    <form class="dataset-form" @submit.prevent="publish">
      <p class="muted">上传自行核对的数据。表格需包含商品名称、日期和 0–100 指数或其他观测列。每次导入一份同来源数据。</p>
      <div class="dataset-fields">
        <div class="dataset-field"><span>指标类型</span>
          <FieldSelect v-model="kind" label="指标类型" :options="metricOptions" />
        </div>
        <label class="dataset-field">来源名称 <input v-model.trim="source" class="field-control" required maxlength="120" placeholder="例如 店铺公开搜索报告" /></label>
        <label class="dataset-field">来源链接（选填） <input v-model.trim="url" class="field-control" type="url" placeholder="https://…" maxlength="2048" /></label>
        <label class="dataset-field">采集方法 <input v-model.trim="method" class="field-control" required maxlength="240" placeholder="例如 同站点、同口径的日度搜索指数" /></label>
      </div>
      <FileDrop ref="drop" :accept="tableFileTypes" title="拖入 Excel / CSV 表格"
        hint="可选列：类目、关键词、竞品数量、最低价、最高价、币种、计划售价、单位总成本。"
        :disabled="saving" :read="read" />
      <div class="actions">
        <button class="action-button action-button--primary" type="submit" :disabled="saving || !rows.length">
          {{ saving ? '正在保存…' : '保存到选品工作台' }}
        </button>
        <span v-if="rows.length" class="muted">{{ fileName }} · {{ rows.length }} 条待确认 · {{ market }} / {{ platform }}</span>
      </div>
      <p v-if="notice" :role="error ? 'alert' : 'status'" :class="error ? 'selection-error' : 'muted'">{{ notice }}</p>
    </form>
    <div v-if="datasets.length" class="dataset-list">
      <h3>已导入数据集</h3>
      <ul>
        <li v-for="batch in datasets" :key="batch.id">
          <div><strong>{{ batch.source }}</strong><small>{{ batch.market }} / {{ batch.platform }} · {{ batch.count }} 条 · {{ batch.from }} 至 {{ batch.to }}</small></div>
          <button class="action-button" type="button" :disabled="saving || stale || loading" @click="discard(batch.id)">
            {{ removing === batch.id ? '确认移除' : '移除' }}
          </button>
        </li>
      </ul>
    </div>
  </details>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { tableFileTypes, extractFile } from '@/api/endpoints/fileIntake'
import { removeDataset, saveDataset, type DatasetInfo, type SelectionObservation } from '@/api/endpoints/selection'
import { fileRows, productFileFields } from '@/data/fileFields'
import FileDrop from '@/components/common/FileDrop.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import { selectionMessage } from './selectionFeedback'

const props = defineProps<{ market: string; platform: string; datasets: DatasetInfo[]; loading?: boolean; stale?: boolean }>()
const emit = defineEmits<{ change: [] }>()
const metricOptions = [
  { value: 'search_interest', label: '搜索热度指数' },
  { value: 'market_signal', label: '市场需求观测指数' },
] as const
const kind = ref<(typeof metricOptions)[number]['value']>('search_interest')
const source = ref('')
const method = ref('')
const url = ref('')
const rows = shallowRef<SelectionObservation[]>([])
const fileName = ref('')
const saving = ref(false)
const notice = ref('')
const error = ref(false)
const removing = ref('')
const drop = ref<InstanceType<typeof FileDrop>>()
let request: AbortController | undefined
let scopeRevision = 0

watch([() => props.market, () => props.platform], () => {
  scopeRevision++
  rows.value = []
  fileName.value = ''
  drop.value?.clearFeedback()
})
onBeforeUnmount(() => request?.abort())

async function read(file: File, signal: AbortSignal) {
  const revision = scopeRevision
  rows.value = []
  const dataset = await extractFile(file, signal)
  if (signal.aborted || revision !== scopeRevision) return
  if (dataset.truncated) throw new Error('文件内容被截断，请拆分后重试。')
  const parsed = fileRows(dataset, {
    product: productFileFields.product, category: ['商品类目', ...productFileFields.category], keyword: ['关键词', '搜索词'],
    day: ['日期', '统计日期', 'date'], value: ['指数', '搜索热度', '需求指数', '热度指数'],
    low: ['最低价', '价格下限'], high: ['最高价', '价格上限'], currency: ['币种', '货币'],
    sale_price: ['计划售价', '售价'], unit_cost: ['单位总成本', '单件成本'],
    competitors: ['竞品数', '竞品数量', '可比商品数'],
  }, (headers) => headers.includes('product') && headers.includes('day'))
  if (!parsed.length || parsed.length > 1000 || parsed.some((row) => !row.product || !row.day)) {
    throw new Error('请提供 1–1000 条包含商品名称和日期的有效记录。')
  }
  rows.value = parsed.map((row) => ({ ...row, product: row.product!, day: row.day!.replace(/\//g, '-'),
    currency: row.currency?.toUpperCase() }))
  fileName.value = file.name
  return '已读取表格，请核对来源与市场范围。'
}

async function publish() {
  if (saving.value || !rows.value.length) return
  notice.value = ''
  error.value = false
  if (!props.market.trim() || !props.platform.trim()) {
    error.value = true
    notice.value = '请先填写榜单的目标市场和销售平台。'
    return
  }
  const controller = new AbortController()
  request = controller
  saving.value = true
  try {
    const batch = await saveDataset({
      market: props.market, platform: props.platform, kind: kind.value,
      source: source.value, source_url: url.value, method: method.value, rows: rows.value,
    }, controller.signal)
    if (controller.signal.aborted) return
    rows.value = []
    drop.value?.clearFeedback()
    notice.value = `已保存 ${batch.count} 条观测。`
    emit('change')
  } catch (cause) {
    if (controller.signal.aborted) return
    error.value = true
    notice.value = selectionMessage(cause, '数据保存失败。')
  } finally {
    saving.value = false
    request = undefined
  }
}

async function discard(id: string) {
  if (removing.value !== id) { removing.value = id; return }
  saving.value = true
  try {
    await removeDataset(id)
    notice.value = '已移除该数据集。'
    error.value = false
    emit('change')
  } catch (cause) {
    error.value = true
    notice.value = selectionMessage(cause, '移除失败。')
  } finally {
    removing.value = ''
    saving.value = false
  }
}
</script>

<style scoped>
.dataset-form, .dataset-fields, .dataset-field, .dataset-list { display: grid; gap: 8px; min-width: 0; }
.dataset-form, .dataset-list { margin-top: 12px; }
.dataset-fields { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.dataset-field { gap: 4px; font-weight: 650; }
.dataset-field :deep(.field-control) { min-width: 0; }
summary { cursor: pointer; font-weight: 650; }
summary small { margin-inline-start: 8px; color: var(--c-ink-2); font-weight: 400; }
.dataset-list ul { list-style: none; padding: 0; margin: 0; }
.dataset-list li { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 8px 0; border-top: 1px solid var(--c-line); overflow-wrap: anywhere; }
.dataset-list small { display: block; color: var(--c-ink-2); }
.dataset-list h3 { margin: 0; font-size: 14px; }
p { margin: 0; }
@media (max-width: 620px) { .dataset-fields { grid-template-columns: minmax(0, 1fr); } }
</style>
