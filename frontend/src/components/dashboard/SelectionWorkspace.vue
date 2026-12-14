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
    <div v-if="poolError" class="selection-warning" role="alert">
      <span><strong>选品库读取失败</strong> · {{ poolError }}<template v-if="!poolMode"> 仍可查询选品机会。</template></span>
      <button type="button" class="action-button" @click="loadPool">重试读取选品库</button>
    </div>
    <template v-if="!poolMode">
      <form class="selection-panel scope-panel" @submit.prevent="loadOpportunities">
        <header class="selection-head">
          <div><h2>AI 选品机会</h2><p class="muted">查询机会使用已导入的市场观测和自有成交。联网分析另查外部来源，需填写类目或关键词。</p></div>
          <div class="actions">
            <button class="action-button" type="submit" :disabled="busy"><AppIcon name="search" /> {{ busy ? '正在查询…' : '查询机会' }}</button>
            <button class="action-button action-button--primary" type="button" :disabled="researchBusy" @click="research?.start()"><AppIcon name="insight" />{{ researchBusy ? '联网调研中…' : '联网分析' }}</button>
          </div>
        </header>
        <div class="scope-fields">
          <label>目标市场 <input v-model.trim="filters.market" class="field-control" list="selection-markets" maxlength="80" placeholder="例如 美国" required /></label>
          <label>销售平台 <input v-model.trim="filters.platform" class="field-control" list="selection-platforms" maxlength="80" placeholder="例如 Amazon" required /></label>
          <label>商品类目 <input v-model.trim="filters.category" class="field-control" list="selection-categories" maxlength="80" placeholder="全部类目" /></label>
          <label>商品关键词 <input v-model.trim="filters.query" class="field-control" maxlength="120" placeholder="例如 保温杯" /></label>
          <div><span>观测范围</span><FieldSelect v-model="filters.days" label="观测范围" :options="durationOptions" /></div>
        </div>
        <datalist id="selection-markets"><option v-for="market in markets" :key="market" :value="market" /></datalist>
        <datalist id="selection-platforms"><option v-for="platform in platforms" :key="platform" :value="platform" /></datalist>
        <datalist id="selection-categories"><option v-for="category in catalog.categories" :key="category" :value="category" /></datalist>
        <details class="weights">
          <summary>评分依据与权重 · {{ weightTotal }}%<span v-if="weightTotal !== 100" class="selection-error">（合计需为 100%）</span></summary>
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
      <div v-if="datasetError" class="selection-warning" role="alert">
        <span><strong>导入记录读取失败</strong> · {{ datasetError }}</span>
        <button class="action-button" type="button" @click="loadDatasets">重试读取导入记录</button>
      </div>
      <SelectionDataImport :key="session.user.id" :market="filters.market" :platform="filters.platform" :datasets="datasets"
        :loading="datasetsLoading" :stale="!!datasetError" @change="refreshData" />

      <section ref="ranking" class="selection-panel rank-panel" aria-labelledby="selection-ranking-title" :aria-busy="busy">
        <header class="selection-head">
          <div><h2 id="selection-ranking-title">选品机会排行榜</h2>
            <p v-if="result" class="muted">{{ result.market }} / {{ result.platform }} · {{ result.from }} 至 {{ result.to }}</p></div>
          <span v-if="result?.items.length" class="selection-stat" role="status">{{ visible.length }} / {{ result.items.length }} 个候选方向</span>
        </header>
        <p v-if="busy" class="selection-state" role="status">正在读取市场观测和自有成交记录…</p>
        <div v-else-if="queryError" class="selection-warning" role="alert">
          <span><strong>查询未完成</strong> · {{ queryError }}</span>
          <button type="button" class="action-button" @click="loadOpportunities">重试查询</button>
        </div>
        <template v-else-if="result?.items.length">
          <div class="rank-filters" :class="{ expanded: expandedFilters }">
            <label>排序 <select v-model="sort" class="field-control"><option value="score">机会评分</option><option value="trend">趋势变化</option></select></label>
            <button class="mobile-filters action-button" type="button" :aria-expanded="expandedFilters" @click="expandedFilters = !expandedFilters">
              {{ expandedFilters ? '收起筛选' : '更多筛选' }}<span v-if="activeFilters"> · {{ activeFilters }}</span>
            </button>
            <label>机会类型 <select v-model="opportunityType" class="field-control">
              <option value="">全部</option><option value="growth">趋势上升</option><option value="competition">低竞争</option><option value="profit">有正毛利</option>
            </select></label>
            <label>竞争程度 <select v-model="competition" class="field-control">
              <option value="">全部</option><option v-for="(label, key) in competitionLabels" :key="key" :value="key">{{ label }}</option>
            </select></label>
            <label>报价币种 <select v-model="currency" class="field-control">
              <option value="">全部币种</option><option v-for="code in currencies" :key="code">{{ code }}</option>
            </select></label>
            <label>最低价 <input v-model="minPrice" class="field-control" type="number" min="0" :placeholder="currency || '先选币种'" :disabled="!currency" /></label>
            <label>最高价 <input v-model="maxPrice" class="field-control" type="number" min="0" :placeholder="currency || '先选币种'" :disabled="!currency" /></label>
          </div>
          <div v-if="visible.length" class="selection-table" tabindex="0" aria-label="选品排行">
            <table>
              <thead><tr><th scope="col">评分排名</th><th scope="col">商品方向</th><th scope="col">需求指数</th><th scope="col">来源趋势</th><th scope="col">竞争程度</th><th scope="col">价格区间</th><th scope="col">毛利率</th><th scope="col">机会评分</th><th scope="col">数据覆盖</th><th scope="col">操作</th></tr></thead>
              <tbody>
                <tr v-for="item in visible" :key="item.id">
                  <td class="rank-position">{{ item.rank ?? '—' }}</td>
                  <th scope="row" class="rank-name"><RouterLink :to="selectionDetail(item, resultQuery!)">{{ item.product }}</RouterLink>
                    <small>{{ item.category || '未分类' }} · {{ seriesLabels[item.series[0].kind] }}</small></th>
                  <td class="rank-demand" data-label="需求指数">{{ item.demand ?? '待补充' }}</td>
                  <td class="rank-trend" data-label="来源趋势">{{ trendLabels[item.trend] }}<small v-if="item.trend_change != null">{{ item.trend_change > 0 ? '+' : '' }}{{ item.trend_change }}%</small></td>
                  <td class="rank-competition" data-label="竞争程度">{{ competitionLabels[item.competition] }}</td>
                  <td class="rank-price" data-label="价格区间">{{ priceLabel(item.price) }}</td>
                  <td class="rank-margin" data-label="毛利率">{{ item.margin == null ? '待补充' : item.margin + '%' }}</td>
                  <td class="rank-score" data-label="机会评分"><strong>{{ item.score ?? '待补充' }}</strong></td>
                  <td class="rank-coverage" data-label="数据覆盖">{{ item.coverage }}%</td>
                  <td class="rank-action"><button class="action-button" type="button" :disabled="!!pendingId || poolLoading || !!poolError || isSaved(item.id)" @click="favorite(item)">{{ isSaved(item.id) ? '已收藏' : '收藏' }}</button></td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-else class="selection-state">
            <span role="status">没有符合筛选的商品。</span>
            <button class="action-button" type="button" @click="resetRankingFilters">清除筛选</button>
          </div>
          <p class="muted">需求指数按 0–100 分计，搜索热度不等于销量。自有成交只代表当前账号的 SKU。评分用于初筛，不是销量预测。</p>
        </template>
        <p v-else-if="result" role="status" class="selection-state">查询完成，此范围没有可用观测或成交记录。可调整观测范围或导入对应市场的数据。</p>
        <p v-else class="selection-state"><AppIcon name="search" />选择市场和平台，点击「查询机会」查看本账号的数据。</p>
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
      <p v-if="monitorError" role="alert" class="selection-error">{{ monitorError }}</p>
      <p v-if="poolLoading" role="status" class="selection-state">正在读取选品库…</p>
      <p v-else-if="!filteredPool.length && !poolError" class="muted">{{ pool.length ? '没有符合筛选的收藏。' : '暂无收藏，可以从选品机会榜加入商品。' }}</p>
      <ul v-else-if="filteredPool.length" class="pool-list">
        <li v-for="entry in filteredPool" :key="entry.id">
          <input v-model="checked" type="checkbox" :value="entry.id" :aria-label="'选中 ' + entry.opportunity.product"
            :disabled="checked.length >= 5 && !checked.includes(entry.id)" />
          <div class="pool-item">
            <RouterLink :to="selectionDetail(entry.opportunity, entry.query, true)">{{ entry.opportunity.product }}</RouterLink>
            <small>{{ entry.opportunity.market }} / {{ entry.opportunity.platform }} · {{ entry.opportunity.category || '未分类' }} · {{ entry.saved_at.slice(0, 10) }}</small>
            <p>{{ priceLabel(entry.opportunity.price) }} · {{ trendLabels[entry.opportunity.trend] }} · 竞争 {{ competitionLabels[entry.opportunity.competition] }} · {{ entry.opportunity.score == null ? '评分待补充' : entry.opportunity.score + ' 分' }}</p>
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
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import {
  checkSelectionPool, editSelection, getDatasets, getSelectionPool, queryOpportunities, removeSelection, saveSelection,
  type Opportunity, type OpportunityList, type PoolEntry, type PoolMonitor, type SelectionQuery,
} from '@/api/endpoints/selection'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import AccountDrawerTrigger from '@/components/layout/AccountDrawerTrigger.vue'
import SelectionDataImport from './SelectionDataImport.vue'
import { selectionMessage, useSelectionList } from './selectionFeedback'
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
const ranking = ref<HTMLElement>()
const result = shallowRef<OpportunityList>()
const resultQuery = shallowRef<SelectionQuery>()
const { rows: pool, loading: poolLoading, error: poolError, refresh: loadPool, reset: resetPool } =
  useSelectionList(getSelectionPool, '暂时无法读取收藏。')
const { rows: datasets, loading: datasetsLoading, error: datasetError, refresh: loadDatasets, reset: resetDatasets } =
  useSelectionList(getDatasets, '暂时无法读取市场观测列表。')
const queryError = ref('')
const monitorError = ref('')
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
const expandedFilters = ref(false)
const activeFilters = computed(() => [opportunityType.value, competition.value, currency.value,
  currency.value && minPrice.value, currency.value && maxPrice.value].filter(value => value !== '').length)
const poolSearch = ref('')
const poolFolder = ref('')
const editing = ref('')
const editNotes = ref('')
const editFolder = ref('')
let queryRequest: AbortController | undefined
let accountRevision = 0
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

function fail(cause: unknown, fallback: string) { error.value = selectionMessage(cause, fallback) }

function clearQuery() {
  queryRequest?.abort()
  queryRequest = undefined
  busy.value = false
  queryError.value = ''
  result.value = undefined
  resultQuery.value = undefined
  expandedFilters.value = false
  resetRankingFilters()
}

function resetRankingFilters() {
  currency.value = ''
  minPrice.value = ''
  maxPrice.value = ''
  competition.value = ''
  opportunityType.value = ''
}

watch(filters, clearQuery, { deep: true })
watch(() => session.user?.id, () => {
  accountRevision++
  clearQuery()
  monitorRequest?.abort()
  resetPool()
  resetDatasets()
  monitored.value = {}
  checked.value = []
  editing.value = ''
  pendingId.value = ''
  removing.value = ''
  editNotes.value = ''
  editFolder.value = ''
  poolSearch.value = ''
  poolFolder.value = ''
  error.value = ''
  notice.value = ''
  monitorError.value = ''
  if (session.user) {
    void loadPool()
    void loadDatasets()
  }
}, { immediate: true })
watch([() => props.poolMode, () => pool.value.length > 0], ([active, available]) => {
  if (active && available && session.user) void refreshMonitor()
  else {
    monitorRequest?.abort()
    monitoring.value = false
    monitorError.value = ''
  }
})
onBeforeUnmount(() => { accountRevision++; queryRequest?.abort(); monitorRequest?.abort() })

async function refreshMonitor() {
  monitorRequest?.abort()
  const request = new AbortController()
  monitorRequest = request
  monitoring.value = true
  monitorError.value = ''
  try {
    const rows = await checkSelectionPool(request.signal)
    if (!request.signal.aborted) monitored.value = Object.fromEntries(rows.map((row) => [row.id, row]))
  } catch (cause) {
    if (!request.signal.aborted) monitorError.value = selectionMessage(cause, '暂时无法检查观测更新。')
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
  clearQuery()
  if (!filters.market || !filters.platform) {
    queryError.value = '请先填写目标市场和销售平台。'
    return
  }
  if (weightTotal.value !== 100 || Object.values(filters.weights).some((number) => !Number.isInteger(number) || number < 0 || number > 100)) {
    queryError.value = '评分权重必须为 0–100 的整数，合计 100。'
    return
  }
  const startPosition = window.scrollY
  const snapshot = { ...filters, weights: { ...filters.weights } }
  const request = new AbortController()
  queryRequest = request
  busy.value = true
  try {
    const data = await queryOpportunities(snapshot, request.signal)
    if (request.signal.aborted) return
    result.value = data
    resultQuery.value = snapshot
  } catch (cause) {
    if (!request.signal.aborted) queryError.value = selectionMessage(cause, '暂时无法查询选品机会。')
  } finally {
    if (queryRequest === request) {
      busy.value = false
      await nextTick()
      const panel = ranking.value
      // 桌面与手机都可能在榜单上方展开调研报告。如果已滚动去查看其它内容，不抢回视口。
      if (queryRequest === request && panel && window.scrollY === startPosition
          && panel.getBoundingClientRect().top > window.innerHeight * .6) panel.scrollIntoView({ block: 'start' })
    }
  }
}

function refreshData() {
  void loadDatasets()
  clearQuery()
  if (filters.market && filters.platform) void loadOpportunities()
}

function isSaved(id: string) { return pool.value.some((entry) => entry.id === id) }

async function favorite(item: Opportunity) {
  if (!resultQuery.value || pendingId.value) return
  const revision = accountRevision
  pendingId.value = item.id
  error.value = ''
  try {
    const entry = await saveSelection({ ...resultQuery.value, id: item.id })
    if (accountRevision !== revision) return
    pool.value = [entry, ...pool.value.filter(({ id }) => id !== entry.id)]
    notice.value = '已加入我的选品库。'
  } catch (cause) { if (accountRevision === revision) fail(cause, '收藏失败。') }
  finally { if (accountRevision === revision) pendingId.value = '' }
}

function startEdit(entry: PoolEntry) {
  editing.value = editing.value === entry.id ? '' : entry.id
  editFolder.value = entry.folder
  editNotes.value = entry.notes
}

async function updateEntry(entry: PoolEntry) {
  if (pendingId.value) return
  const revision = accountRevision
  pendingId.value = entry.id
  try {
    const updated = await editSelection(entry.id, { folder: editFolder.value, notes: editNotes.value })
    if (accountRevision !== revision) return
    pool.value = pool.value.map((item) => item.id === entry.id ? updated : item)
    editing.value = ''
  } catch (cause) { if (accountRevision === revision) fail(cause, '保存失败。') }
  finally { if (accountRevision === revision) pendingId.value = '' }
}

async function discard(entry: PoolEntry) {
  if (removing.value !== entry.id) { removing.value = entry.id; return }
  if (pendingId.value) return
  const revision = accountRevision
  pendingId.value = entry.id
  try {
    await removeSelection(entry.id)
    if (accountRevision !== revision) return
    pool.value = pool.value.filter(({ id }) => id !== entry.id)
    checked.value = checked.value.filter((id) => id !== entry.id)
    notice.value = '已移除收藏。'
  } catch (cause) { if (accountRevision === revision) fail(cause, '移除失败。') }
  finally { if (accountRevision === revision) { pendingId.value = ''; removing.value = '' } }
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

<style scoped>
.rank-filters .mobile-filters { display: none; }
.rank-score strong { color: #135a7e; font-size: 17px; }
.rank-price { font-variant-numeric: tabular-nums; }
/* 同一份榜单，窄屏按商品展示，避免评分与收藏藏在横向滚动区域。 */
@media (max-width: 1023px) {
  .rank-panel .selection-table { border: none; overflow: visible; }
  .rank-panel .selection-table table { display: block; min-width: 0; }
  .rank-panel .selection-table thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .rank-panel .selection-table tbody { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .rank-panel .selection-table tbody tr {
    display: grid; align-content: start; min-width: 0; gap: 10px 6px; padding: 12px;
    border: 1px solid #cee2ee; border-radius: 14px; background: linear-gradient(170deg, #f1f9fe, white 42%);
    grid-template-columns: 25px minmax(0, 1fr) repeat(2, minmax(0, 1.45fr));
    grid-template-areas: "position title title score" "demand demand trend competition" "price price price margin" "coverage coverage action action";
  }
  .rank-panel .selection-table tbody :is(th, td) { min-width: 0; padding: 0; border: 0; font-size: 14px; overflow-wrap: anywhere; }
  .rank-panel .selection-table [data-label]::before { display: block; content: attr(data-label); font-size: 12px; color: #45647a; font-weight: 500; }
  .rank-panel .selection-table .rank-position { grid-area: position; align-self: start; text-align: center; font-weight: 750; border-radius: 7px; background: #dceefa; color: #145878; }
  .rank-name { grid-area: title; }
  .rank-name a { text-decoration-thickness: 1px; text-underline-offset: 3px; }
  .rank-name small { font-size: 12px; }
  .rank-panel .selection-table .rank-score { grid-area: score; text-align: end; }
  .rank-score strong { font-size: 19px; }
  .rank-demand { grid-area: demand; }
  .rank-trend { grid-area: trend; }
  .rank-competition { grid-area: competition; }
  .rank-price { grid-area: price; }
  .rank-margin { grid-area: margin; }
  .rank-panel .selection-table .rank-coverage { grid-area: coverage; align-self: center; }
  .rank-action { grid-area: action; justify-self: end; align-self: center; }
  .rank-panel .selection-table .rank-action button { min-height: 40px; min-width: 78px; }
}
@media (max-width: 679px) {
  .rank-panel .selection-table tbody { grid-template-columns: minmax(0, 1fr); }
  .rank-panel .rank-filters { grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: end; }
  .rank-filters .mobile-filters { display: flex; min-height: 44px; padding-inline: 5px; }
  .rank-filters:not(.expanded) > label:not(:first-child) { display: none; }
}
</style>
