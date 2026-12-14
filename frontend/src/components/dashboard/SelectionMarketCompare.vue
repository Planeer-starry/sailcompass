<template>
  <section class="selection-panel" aria-labelledby="selection-market-compare">
    <header class="selection-head"><div><h2 id="selection-market-compare">市场与渠道对比</h2>
      <p class="muted">按同一时间窗查找同名、同类目的商品。请查看每组来源及口径，独立归一化的指数适合观察各自走势。</p></div></header>
    <form class="contrast-form" @submit.prevent="compare">
      <label>对比市场 <input v-model.trim="market" class="field-control" list="compare-selection-markets" required maxlength="80" /></label>
      <label>对比渠道 <input v-model.trim="platform" class="field-control" list="compare-selection-platforms" required maxlength="80" /></label>
      <button type="submit" class="action-button" :disabled="loading">{{ loading ? '正在查询…' : '查询对比数据' }}</button>
    </form>
    <datalist id="compare-selection-markets"><option v-for="name in markets" :key="name" :value="name" /></datalist>
    <datalist id="compare-selection-platforms"><option v-for="name in platforms" :key="name" :value="name" /></datalist>
    <p v-if="error" role="alert" class="selection-error">{{ error }}</p>
    <p v-if="checked && !alternate && !error" class="muted" role="status">该市场与渠道暂无对应商品的可比观测。</p>
    <div v-if="alternate" class="contrast-charts">
      <div v-for="sample in [item, alternate]" :key="sample.id">
        <strong>{{ sample.market }} / {{ sample.platform }}</strong>
        <p class="muted">{{ sample.series[0].source }} · {{ sample.series[0].method }}</p>
        <SalesHistoryChart v-if="sample.series[0].points.length" :sales="chart(sample)" :indexed="sample.series[0].kind !== 'observed_sales'"
          :title="seriesLabels[sample.series[0].kind]" :unit="sample.series[0].kind === 'observed_sales' ? '件 / 日' : '指数 · 0–100'" />
        <p v-else class="muted">该来源暂无历史序列。</p>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { queryOpportunities, type Opportunity, type SelectionQuery } from '@/api/endpoints/selection'
import { seriesLabels } from '@/data/productSelection'
import { useCatalogStore } from '@/stores/catalog'
import SalesHistoryChart from './SalesHistoryChart.vue'

const props = defineProps<{ item: Opportunity; query: SelectionQuery }>()
const catalog = useCatalogStore()
const market = ref('')
const platform = ref(props.item.platform)
const loading = ref(false)
const checked = ref(false)
const error = ref('')
const alternate = shallowRef<Opportunity>()
const markets = computed(() => [...new Set(catalog.markets.flatMap(({ items }) => items))])
const platforms = computed(() => [...new Set([...catalog.platforms.flatMap(({ items }) => items), 'Shopify', 'Etsy'])])
let request: AbortController | undefined
onMounted(() => { void catalog.load() })
onBeforeUnmount(() => request?.abort())

function chart(sample: Opportunity) { return sample.series[0].points.map(({ day, value }) => ({ day, units: value })) }

async function compare() {
  const controller = new AbortController()
  request = controller
  loading.value = true
  checked.value = false
  alternate.value = undefined
  error.value = ''
  try {
    const { days, weights } = props.query
    const data = await queryOpportunities({ days, weights, market: market.value, platform: platform.value, query: props.item.product }, controller.signal)
    if (controller.signal.aborted) return
    if (data.market === props.item.market && data.platform === props.item.platform) throw new Error('请更换对比市场或销售渠道。')
    alternate.value = data.items.find((entry) => ['product', 'category', 'keyword'].every((key) => {
      const field = key as 'product' | 'category' | 'keyword'
      return entry[field].toLowerCase() === props.item[field].toLowerCase()
    }))
    checked.value = true
  } catch (cause) {
    if (!controller.signal.aborted) error.value = cause instanceof Error ? cause.message : '暂时无法查询对比数据。'
  } finally { if (!controller.signal.aborted) loading.value = false }
}
</script>

<style scoped src="./selection.css"></style>
<style scoped>
.contrast-form, .contrast-charts { display: grid; grid-template-columns: minmax(0,1fr) minmax(0,1fr) auto; gap: 9px; align-items: end; }
.contrast-form label, .contrast-charts > div { display: grid; gap: 4px; min-width: 0; }
.contrast-charts { grid-template-columns: repeat(2,minmax(0,1fr)); align-items: start; }
.contrast-charts > div { border: 1px solid #dceaf1; border-radius: var(--r-control); padding: 9px; }
@media(max-width: 650px) { .contrast-form, .contrast-charts { grid-template-columns: minmax(0,1fr); } }
</style>
