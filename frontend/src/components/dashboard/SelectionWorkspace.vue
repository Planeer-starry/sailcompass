<template>
  <section v-if="!session.user" class="selection-panel selection-empty" aria-label="选品工作台">
    <AppIcon name="insight" />
    <div><h2>{{ poolMode ? '我的选品库' : 'AI 选品机会' }}</h2>
      <p class="muted">{{ session.status === 'checking' ? '正在确认账号…' : '登录后可读取自己的仓库成交记录、上传市场观测，并保存感兴趣的商品。' }}</p></div>
    <AccountDrawerTrigger v-if="session.status !== 'checking'" class="action-button action-button--primary">登录账号</AccountDrawerTrigger>
  </section>
  <section v-else class="selection-workspace">
    <p v-if="error" class="selection-error" role="alert">{{ error }}</p>
    <p v-if="notice" class="muted" role="status">{{ notice }}</p>
    <template v-if="!poolMode">
      <form class="selection-panel" @submit.prevent="loadOpportunities">
        <header class="selection-head">
          <div><h2>AI 选品机会</h2><p class="muted">使用当前账号的市场观测与仓库成交样本。评分覆盖不足的商品仍可查看来源。</p></div>
          <div class="actions">
            <button class="action-button" type="submit" :disabled="busy"><AppIcon name="search" /> {{ busy ? '正在查询…' : '查询机会' }}</button>
            <button class="action-button action-button--primary" type="button" :disabled="researchBusy" @click="research?.start()"><AppIcon name="insight" />{{ researchBusy ? '联网调研中…' : '联网分析' }}</button>
          </div>
        </header>
        <div class="scope-fields">
          <label>目标市场 <input v-model.trim="filters.market" class="field-control" list="selection-markets" maxlength="80" required /></label>
          <label>销售平台 <input v-model.trim="filters.platform" class="field-control" list="selection-platforms" maxlength="80" required /></label>
          <label>商品类目 <input v-model.trim="filters.category" class="field-control" list="selection-categories" maxlength="80" placeholder="全部类目" /></label>
          <label>商品关键词 <input v-model.trim="filters.query" class="field-control" maxlength="120" placeholder="例如 保温杯" /></label>
          <div><span>观测范围</span><FieldSelect v-model="filters.days" label="观测范围" :options="durationOptions" /></div>
        </div>
        <datalist id="selection-markets"><option v-for="market in markets" :key="market" :value="market" /></datalist>
        <datalist id="selection-platforms"><option v-for="platform in platforms" :key="platform" :value="platform" /></datalist>
        <datalist id="selection-categories"><option v-for="category in catalog.categories" :key="category" :value="category" /></datalist>
        <details class="weights">
          <summary>评分依据与权重 · {{ weightTotal }}%</summary>
          <div class="weight-fields">
            <label v-for="(label, key) in metricLabels" :key="key">{{ label }}（%）
              <input v-model.number="filters.weights[key]" class="field-control" type="number" min="0" max="100" step="1" required />
            </label>
          </div>
          <p class="muted">需求取市场观测指数均值；竞争分随同口径下的竞品数量增加而下降；利润取输入的单件毛利率；趋势比较序列前后半段。缺项标为待补充，至少两项有数据且权重覆盖达到 50% 才产生综合分。</p>
          <button class="action-button" type="button" @click="filters.weights = { ...defaultWeights }">恢复默认权重</button>
        </details>
      </form>
      <MarketResearchWorkspace ref="research" :criteria="filters" @busy="researchBusy = $event" />
      <SelectionDataImport :market="filters.market" :platform="filters.platform" :datasets="datasets" @change="refreshData" />

      <section class="selection-panel" aria-labelledby="selection-ranking-title">
        <header class="selection-head">
          <div><h2 id="selection-ranking-title">选品机会排行榜</h2>
            <p v-if="result" class="muted">{{ result.market }} / {{ result.platform }} · {{ result.from }} 至 {{ result.to }} · {{ result.items.length }} 件候选</p>
            <p v-else class="muted">选择市场和渠道后查询。新增的市场观测数据将参与相应范围内的分析。</p></div>
        </header>
        <template v-if="result?.items.length">
          <div class="rank-filters">
            <label>排序 <select v-model="sort" class="field-control"><option value="score">机会评分</option><option value="trend">趋势变化</option></select></label>
            <label>机会类型 <select v-model="opportunityType" class="field-control">
              <option value="">全部</option><option value="growth">趋势上升</option><option value="competition">低竞争</option><option value="profit">有正毛利</option>
            </select></label>
            <label>竞争程度 <select v-model="competition" class="field-control">
              <option value="">全部</option><option v-for="(label, key) in competitionLabels" :key="key" :value="key">{{ label }}</option>
            </select></label>
            <label>报价币种 <select v-model="currency" class="field-control">
              <option value="">全部币种</option><option v-for="code in currencies" :key="code">{{ code }}</option>
            </select></label>
            <label>最低价 <input v-model="minPrice" class="field-control" type="number" min="0" :disabled="!currency" /></label>
            <label>最高价 <input v-model="maxPrice" class="field-control" type="number" min="0" :disabled="!currency" /></label>
          </div>
          <div class="selection-table" tabindex="0" aria-label="滚动查看选品排行">
            <table>
              <thead><tr><th scope="col">排名</th><th scope="col">商品方向</th><th scope="col">市场需求</th><th scope="col">需求趋势</th><th scope="col">竞争程度</th><th scope="col">价格区间</th><th scope="col">利润空间</th><th scope="col">机会评分</th><th scope="col">数据覆盖</th><th scope="col">操作</th></tr></thead>
              <tbody>
                <tr v-for="item in visible" :key="item.id">
                  <td>{{ item.rank ?? '—' }}</td>
                  <th scope="row"><RouterLink :to="selectionDetail(item, resultQuery!)">{{ item.product }}</RouterLink>
                    <small>{{ item.category || '未分类' }} · {{ seriesLabels[item.series[0].kind] }}</small></th>
                  <td>{{ item.demand ?? '待补充' }}</td><td>{{ trendLabels[item.trend] }}</td><td>{{ competitionLabels[item.competition] }}</td>
                  <td>{{ priceLabel(item.price) }}</td><td>{{ item.margin == null ? '待补充' : item.margin + '%' }}</td>
                  <td><strong>{{ item.score ?? '待补充' }}</strong></td><td>{{ item.coverage }}%</td>
                  <td><button class="action-button" type="button" :disabled="pendingId === item.id || isSaved(item.id)" @click="favorite(item)">{{ isSaved(item.id) ? '已收藏' : '收藏' }}</button></td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-if="!visible.length" class="muted">没有符合筛选的商品。</p>
          <p class="muted">趋势类型见商品来源。「自有成交」行只代表当前账号的 SKU，不作为市场需求指标。</p>
        </template>
        <p v-else-if="!busy" class="muted">{{ result ? '此范围暂无可用观测或成交记录。可以导入对应市场和渠道的资料。' : '暂无查询结果。' }}</p>
      </section>
      <section v-if="result?.items.length" class="selection-panel" aria-labelledby="selection-distribution-title">
        <h2 id="selection-distribution-title">类目机会分布</h2>
        <ul class="distribution">
          <li v-for="[name, count] in distribution" :key="name">
            <span>{{ name }}</span><meter min="0" :max="result.items.length" :value="count">{{ count }}</meter><span>{{ count }} 件</span>
          </li>
        </ul>
      </section>
      <section v-if="keywordRankings.length" class="selection-panel" aria-labelledby="selection-keywords">
        <h2 id="selection-keywords">关键词搜索热度</h2>
        <p class="muted">按同一来源、方法及观测日期分组排名。数值为相对热度。</p>
        <details v-for="group in keywordRankings" :key="group.id" class="weights" open>
          <summary>{{ group.source }} · {{ group.day }}</summary>
          <ul class="distribution">
            <li v-for="entry in group.entries" :key="entry.label"><span>{{ entry.label }}</span>
              <meter min="0" max="100" :value="entry.value">{{ entry.value }}</meter><strong>{{ entry.value }}</strong></li>
          </ul>
        </details>
      </section>
    </template>
    <section v-else class="selection-panel" aria-labelledby="selection-pool-title">
      <header class="selection-head">
        <div><h2 id="selection-pool-title">我的选品库</h2><p class="muted">打开选品库时检查更新的观测，保留原收藏时的分析快照。</p></div>
        <div class="actions">
          <button class="action-button" type="button" :disabled="!pool.length || monitoring" @click="refreshMonitor">{{ monitoring ? '正在检查…' : '检查观测更新' }}</button>
          <button class="action-button" type="button" :disabled="!filteredPool.length" @click="exportPool">导出选品清单</button>
          <button class="action-button action-button--primary" type="button" :disabled="!checked.length" @click="comparePool">带入竞品分析（{{ checked.length }}）</button>
        </div>
      </header>
      <div class="pool-filters">
        <input v-model.trim="poolSearch" class="field-control" type="search" aria-label="搜索收藏" placeholder="搜索商品、市场、平台或备注" />
        <select v-model="poolFolder" class="field-control" aria-label="筛选分类"><option value="">全部分类</option><option v-for="folder in folders" :key="folder">{{ folder }}</option></select>
      </div>
      <p v-if="!filteredPool.length" class="muted">{{ pool.length ? '没有符合筛选的收藏。' : '暂无收藏，可以从选品机会榜加入商品。' }}</p>
      <ul v-else class="pool-list">
        <li v-for="entry in filteredPool" :key="entry.id">
          <input v-model="checked" type="checkbox" :value="entry.id" :aria-label="'选中 ' + entry.opportunity.product"
            :disabled="checked.length >= 5 && !checked.includes(entry.id)" />
          <div class="pool-item">
            <RouterLink :to="selectionDetail(entry.opportunity, entry.query, true)">{{ entry.opportunity.product }}</RouterLink>
            <small>{{ entry.opportunity.market }} / {{ entry.opportunity.platform }} · {{ entry.opportunity.category || '未分类' }} · {{ entry.saved_at.slice(0, 10) }}</small>
            <p>{{ priceLabel(entry.opportunity.price) }} · {{ trendLabels[entry.opportunity.trend] }} · 竞争 {{ competitionLabels[entry.opportunity.competition] }} · {{ entry.opportunity.score ?? '待补充' }} 分</p>
            <small v-if="monitored[entry.id]">{{ statusLabel(monitored[entry.id]) }}</small>
            <small v-if="entry.folder || entry.notes">{{ [entry.folder, entry.notes].filter(Boolean).join(' · ') }}</small>
            <div v-if="editing === entry.id" class="pool-edit">
              <input v-model.trim="editFolder" class="field-control" aria-label="分类" maxlength="60" placeholder="分类" />
              <input v-model.trim="editNotes" class="field-control" aria-label="备注" maxlength="500" placeholder="备注" />
              <button class="action-button" type="button" :disabled="pendingId === entry.id" @click="updateEntry(entry)">保存</button>
            </div>
          </div>
          <div class="actions pool-actions">
            <RouterLink class="action-button" :to="selectionProfit(entry.opportunity)">利润测算</RouterLink>
            <button class="action-button" type="button" @click="startEdit(entry)">{{ editing === entry.id ? '收起' : '编辑' }}</button>
            <button class="action-button" type="button" :disabled="pendingId === entry.id" @click="discard(entry)">
              {{ removing === entry.id ? '确认删除' : '删除' }}
            </button>
          </div>
        </li>
      </ul>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import {
  checkSelectionPool, editSelection, getDatasets, getSelectionPool, queryOpportunities, removeSelection, saveSelection,
  type DatasetInfo, type Opportunity, type OpportunityList, type PoolEntry, type PoolMonitor, type SelectionQuery,
} from '@/api/endpoints/selection'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import AccountDrawerTrigger from '@/components/layout/AccountDrawerTrigger.vue'
import SelectionDataImport from './SelectionDataImport.vue'
import MarketResearchWorkspace from './MarketResearchWorkspace.vue'
import { competitionLabels, defaultWeights, durationOptions, metricLabels, priceLabel, researchProduct, selectionDetail, selectionProfit, seriesLabels, trendLabels } from '@/data/productSelection'
import { useCatalogStore } from '@/stores/catalog'
import { usePrefillStore } from '@/stores/prefill'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ poolMode: boolean; market: string; platform: string; category: string; keyword: string }>()
const session = useSessionStore()
const catalog = useCatalogStore()
const prefill = usePrefillStore()
const router = useRouter()
const filters = reactive<SelectionQuery>({ market: props.market, platform: props.platform, category: props.category,
  query: props.keyword, days: 30, weights: { ...defaultWeights } })
const markets = computed(() => [...new Set(catalog.markets.flatMap(({ items }) => items))])
const platforms = computed(() => [...new Set([...catalog.platforms.flatMap(({ items }) => items), 'Shopify', 'Etsy'])])
const weightTotal = computed(() => Object.values(filters.weights).reduce((sum, value) => sum + Number(value), 0))
const result = shallowRef<OpportunityList>()
const resultQuery = shallowRef<SelectionQuery>()
const pool = ref<PoolEntry[]>([])
const datasets = shallowRef<DatasetInfo[]>([])
const busy = ref(false)
const researchBusy = ref(false)
const research = ref<InstanceType<typeof MarketResearchWorkspace>>()
const error = ref('')
const notice = ref('')
const pendingId = ref('')
const removing = ref('')
const checked = ref<string[]>([])
const sort = ref<'score' | 'trend'>('score')
const competition = ref('')
const opportunityType = ref('')
const currency = ref('')
const minPrice = ref('')
const maxPrice = ref('')
const poolSearch = ref('')
const poolFolder = ref('')
const editing = ref('')
const editNotes = ref('')
const editFolder = ref('')
let queryRequest: AbortController | undefined
let readRequest: AbortController | undefined
let monitorRequest: AbortController | undefined
const monitoring = ref(false)
const monitored = shallowRef<Record<string, PoolMonitor>>({})

const currencies = computed(() => [...new Set(result.value?.items.flatMap((item) => item.price ? [item.price.currency] : []) ?? [])])
const distribution = computed(() => {
  const groups = new Map<string, number>()
  for (const item of result.value?.items ?? []) {
    const category = item.category || '未分类'
    groups.set(category, (groups.get(category) ?? 0) + 1)
  }
  return [...groups].sort((a, b) => b[1] - a[1])
})
const keywordRankings = computed(() => {
  const groups = new Map<string, { source: string; day: string; entries: Map<string, Set<number>> }>()
  for (const item of result.value?.items ?? []) {
    if (!item.keyword) continue
    for (const series of item.series) {
      const point = series.points[series.points.length - 1]
      if (series.kind !== 'search_interest' || !point) continue
      const key = JSON.stringify([series.source, series.source_url, series.method, point.day])
      const group = groups.get(key) ?? { source: series.source, day: point.day, entries: new Map<string, Set<number>>() }
      const values = group.entries.get(item.keyword) ?? new Set<number>()
      values.add(point.value)
      group.entries.set(item.keyword, values)
      groups.set(key, group)
    }
  }
  return [...groups].map(([id, group]) => ({ id, source: group.source, day: group.day,
    entries: [...group.entries].flatMap(([label, values]) => values.size === 1 ? [{ label, value: [...values][0] }] : [])
      .sort((a, b) => b.value - a.value).slice(0, 10),
  })).filter((group) => group.entries.length)
})
const visible = computed(() => {
  const entries = (result.value?.items ?? []).filter((item) => {
    if (competition.value && item.competition !== competition.value) return false
    if (opportunityType.value === 'growth' && item.trend !== 'up') return false
    if (opportunityType.value === 'competition' && item.competition !== 'low') return false
    if (opportunityType.value === 'profit' && !(item.margin != null && item.margin > 0)) return false
    if (!currency.value) return true
    return item.price?.currency === currency.value
      && (!minPrice.value || Number(item.price.high) >= Number(minPrice.value))
      && (!maxPrice.value || Number(item.price.low) <= Number(maxPrice.value))
  })
  return sort.value === 'trend' ? entries.sort((a, b) => (b.trend_change ?? -Infinity) - (a.trend_change ?? -Infinity)) : entries
})
const folders = computed(() => [...new Set(pool.value.map(({ folder }) => folder).filter(Boolean))])
const filteredPool = computed(() => pool.value.filter((entry) => (!poolFolder.value || entry.folder === poolFolder.value)
  && [entry.opportunity.product, entry.opportunity.market, entry.opportunity.platform, entry.folder, entry.notes].join(' ').toLowerCase().includes(poolSearch.value.toLowerCase())))

function fail(cause: unknown, fallback: string) { error.value = cause instanceof Error ? cause.message : fallback }

async function refreshLists() {
  readRequest?.abort()
  if (!session.user) { pool.value = []; datasets.value = []; return }
  const request = new AbortController()
  readRequest = request
  try {
    const [saved, batches] = await Promise.all([getSelectionPool(request.signal), getDatasets(request.signal)])
    if (request.signal.aborted) return
    pool.value = saved
    datasets.value = batches
  } catch (cause) {
    if (!request.signal.aborted) fail(cause, '暂时无法读取选品资料。')
  }
}

watch(() => session.user?.id, () => {
  queryRequest?.abort()
  monitorRequest?.abort()
  result.value = undefined
  resultQuery.value = undefined
  pool.value = []
  datasets.value = []
  monitored.value = {}
  checked.value = []
  editing.value = ''
  error.value = ''
  notice.value = ''
  void refreshLists()
  if (props.poolMode && session.user) void refreshMonitor()
}, { immediate: true })
watch(() => props.poolMode, (active) => { if (active && session.user) void refreshMonitor() })
onBeforeUnmount(() => { queryRequest?.abort(); readRequest?.abort(); monitorRequest?.abort() })

async function refreshMonitor() {
  monitorRequest?.abort()
  const request = new AbortController()
  monitorRequest = request
  monitoring.value = true
  try {
    const rows = await checkSelectionPool(request.signal)
    if (!request.signal.aborted) monitored.value = Object.fromEntries(rows.map((row) => [row.id, row]))
  } catch (cause) {
    if (!request.signal.aborted) fail(cause, '暂时无法检查观测更新。')
  } finally { if (monitorRequest === request) monitoring.value = false }
}

function statusLabel(entry: PoolMonitor) {
  if (entry.status === 'no_current_data') return '当前时间窗暂无该商品的观测。'
  if (entry.status === 'same_date') return `该商品暂无新日期的观测 · ${entry.observed_at}`
  const delta = entry.score_change === null ? '' : ` · 评分变化 ${entry.score_change > 0 ? '+' : ''}${entry.score_change} 分`
  return `新观测 ${entry.observed_at}${delta}`
}

async function loadOpportunities() {
  if (busy.value) return
  error.value = ''
  notice.value = ''
  if (!filters.market || !filters.platform) return
  if (weightTotal.value !== 100 || Object.values(filters.weights).some((number) => !Number.isInteger(number) || number < 0 || number > 100)) {
    error.value = '评分权重必须为 0–100 的整数，合计 100。'
    return
  }
  const snapshot = { ...filters, weights: { ...filters.weights } }
  const request = new AbortController()
  queryRequest = request
  busy.value = true
  try {
    const data = await queryOpportunities(snapshot, request.signal)
    if (request.signal.aborted) return
    result.value = data
    resultQuery.value = snapshot
    currency.value = ''
  } catch (cause) {
    if (!request.signal.aborted) fail(cause, '机会查询失败。')
  } finally {
    busy.value = false
  }
}

function refreshData() {
  void refreshLists()
  void loadOpportunities()
}

function isSaved(id: string) { return pool.value.some((entry) => entry.id === id) }

async function favorite(item: Opportunity) {
  if (!resultQuery.value || pendingId.value) return
  pendingId.value = item.id
  error.value = ''
  try {
    const entry = await saveSelection({ ...resultQuery.value, id: item.id })
    pool.value = [entry, ...pool.value.filter(({ id }) => id !== entry.id)]
    notice.value = '已加入我的选品库。'
  } catch (cause) { fail(cause, '收藏失败。') }
  finally { pendingId.value = '' }
}

function startEdit(entry: PoolEntry) {
  editing.value = editing.value === entry.id ? '' : entry.id
  editFolder.value = entry.folder
  editNotes.value = entry.notes
}

async function updateEntry(entry: PoolEntry) {
  if (pendingId.value) return
  pendingId.value = entry.id
  try {
    const updated = await editSelection(entry.id, { folder: editFolder.value, notes: editNotes.value })
    pool.value = pool.value.map((item) => item.id === entry.id ? updated : item)
    editing.value = ''
  } catch (cause) { fail(cause, '保存失败。') }
  finally { pendingId.value = '' }
}

async function discard(entry: PoolEntry) {
  if (removing.value !== entry.id) { removing.value = entry.id; return }
  if (pendingId.value) return
  pendingId.value = entry.id
  try {
    await removeSelection(entry.id)
    pool.value = pool.value.filter(({ id }) => id !== entry.id)
    checked.value = checked.value.filter((id) => id !== entry.id)
    notice.value = '已移除收藏。'
  } catch (cause) { fail(cause, '移除失败。') }
  finally { pendingId.value = ''; removing.value = '' }
}

function comparePool() {
  const products = checked.value.flatMap((id) => {
    const entry = pool.value.find((item) => item.id === id)
    return entry ? [researchProduct(entry.opportunity)] : []
  })
  if (!products.length) return
  prefill.comparisonDraft = products[0]
  prefill.comparisonCandidates = products.slice(1)
  void router.push({ name: 'CompetitorCompare', query: { draft: '1' } })
}

function exportPool() {
  const columns = ['商品', '目标市场', '平台', '类目', '报价', '机会评分', '趋势', '竞争', '收藏日期', '分类', '备注']
  const csvField = (text: string) => '"' + (/^\s*[-+=@]/.test(text) ? "'" : '') + text.replace(/"/g, '""') + '"'
  const rows = filteredPool.value.map(({ opportunity: item, saved_at, folder, notes }) => [
    item.product, item.market, item.platform, item.category, priceLabel(item.price), String(item.score ?? ''),
    trendLabels[item.trend], competitionLabels[item.competition], saved_at, folder, notes,
  ])
  const url = URL.createObjectURL(new Blob(['\ufeff', [columns, ...rows].map((row) => row.map(csvField).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'SailCompass-选品清单.csv'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
</script>

<style src="./selection.css" scoped></style>
