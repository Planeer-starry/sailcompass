<template>
  <section class="warehouse-page">
    <header class="workspace-header">
      <WorkspaceHeading feature="warehouse" title="仓库风险">
        <p>导入或录入 SKU 库存、销量和税费台账，查看可售天数、补货建议与积压风险。</p>
      </WorkspaceHeading>
      <div class="actions">
        <RouterLink v-if="demoMode" class="action-button" :to="{ name: 'WarehouseRisk' }">返回仓库工作台</RouterLink>
        <RouterLink v-else class="action-button action-button--primary" :to="{ name: 'WarehouseRisk', query: { demo: '1' } }">
          <AppIcon name="spark" /> 打开答辩演示
        </RouterLink>
        <RouterLink class="action-button" to="/sales-forecast"><AppIcon :name="workspaceIcons.forecast" /> 销量预测与选品</RouterLink>
      </div>
    </header>

    <WarehouseDemo v-if="demoMode" />
    <section v-else-if="!session.user" class="bento-card panel">
      <p v-if="session.status === 'checking' || session.status === 'idle'" role="status">正在读取账号状态…</p>
      <template v-else>
        <h2>登录后管理仓库</h2>
        <p class="muted">库存、成交记录和税费台账仅在当前账号下显示。</p>
        <AccountDrawerTrigger class="action-button action-button--primary">登录账号</AccountDrawerTrigger>
      </template>
    </section>

    <template v-else>
      <section class="bento-card panel" aria-label="导入仓库表格">
        <FileImportAssistant profile="warehouse" :scope="JSON.stringify([session.user?.id, selected])"
          :disabled="!!pending" :apply="applyImport">
          <template #apply-options>
            <label class="import-overwrite"><input v-model="overwriteImport" type="checkbox" :disabled="!!pending" /> 覆盖已有字段和销量草稿</label>
          </template>
        </FileImportAssistant>
      </section>
      <section class="bento-card panel picker" aria-label="仓库商品">
        <FieldSelect v-model="selection" label="选择仓库商品" :options="itemOptions" :disabled="!!pending" />
        <button type="button" class="action-button" :disabled="!!pending" @click="selectDraft('')">
          <AppIcon name="box" /> 新建 SKU
        </button>
        <button type="button" class="action-button" :disabled="!!pending" @click="refresh">重新载入</button>
      </section>
      <template v-if="pending === 'load' && !records.length">
        <div class="inventory-skeleton" role="status" aria-label="正在载入仓库数据">
          <Skeleton :count="4" width="100%" height="58px" rounded="11px" />
        </div>
      </template>
      <ErrorBanner v-if="error" :message="error" :retry="refresh" />


      <details v-if="records.length" class="bento-card inventory-overview">
        <summary>
          <strong>仓库库存概览</strong>
          <span>{{ warehouseCount }} 个仓库 · {{ records.length }} 条 SKU 记录 · {{ flaggedCount }} 条需关注</span>
        </summary>
        <div class="inventory-list">
          <button v-for="row in rankedRecords" :key="row.id" type="button" class="inventory-row"
            :disabled="!!pending" :aria-pressed="selected === row.id" @click="selectDraft(row.id)">
            <span><strong>{{ row.stock.product }}</strong><small>{{ row.stock.warehouse }} · {{ row.stock.sku }}</small></span>
            <span><strong>{{ number(row.overview.available) }} 件可售</strong><small>盘点 {{ row.stock.stock_as_of }}</small></span>
            <span><span class="severity" :data-tone="row.overview.level">{{ severityLabels[row.overview.level] }}</span>
              <small v-if="row.overview.first_finding">{{ row.overview.first_finding }}</small></span>
          </button>
        </div>
      </details>

      <div class="workspace-grid">
        <form class="bento-card panel" @submit.prevent="persist">
          <h2>库存与税费台账</h2>
          <fieldset :disabled="!!pending">
            <div class="fields">
              <label>仓库 <input v-model.trim="draft.warehouse" class="field-control" maxlength="80" required placeholder="例如 洛杉矶仓" /></label>
              <label>SKU <input v-model.trim="draft.sku" class="field-control" maxlength="80" required /></label>
              <label class="wide">商品名称 <input v-model.trim="draft.product" class="field-control" maxlength="120" required /></label>
              <label>目标市场 <input v-model.trim="draft.market" class="field-control" maxlength="80" required placeholder="例如 美国" /></label>
              <label>销售渠道 <input v-model.trim="draft.platform" class="field-control" maxlength="80" required placeholder="例如 Amazon" /></label>
              <div class="field wide">盘点日期 <FieldDate v-model="draft.stock_as_of" label="盘点日期" /></div>
              <label>账面库存（件） <input v-model.number="draft.on_hand" class="field-control" type="number" min="0" max="10000000" required /></label>
              <label>已预留（件） <input v-model.number="draft.reserved" class="field-control" type="number" min="0" :max="draft.on_hand" required /></label>
              <label>补货到仓周期（天） <input v-model.number="draft.lead_days" class="field-control" type="number" min="1" max="365" required /></label>
              <label>安全库存（件） <input v-model.number="draft.safety_stock" class="field-control" type="number" min="0" max="10000000" required /></label>
            </div>
          </fieldset>
          <fieldset :disabled="!!pending" class="tax-fields">
            <div class="fields">
              <div class="field">税费状态 <FieldSelect v-model="draft.tax.status" label="税费状态" :options="taxOptions" :disabled="!!pending" /></div>
              <div class="field">台账截止日 <FieldDate v-model="taxDate" label="台账截止日" /></div>
              <label>税费金额 <input v-model.trim="draft.tax.amount" class="field-control" inputmode="decimal" maxlength="17" placeholder="可选" /></label>
              <label>币种 <input v-model.trim="draft.tax.currency" class="field-control" maxlength="3" placeholder="例如 USD" /></label>
              <label class="wide">凭证编号或财务依据 <input v-model.trim="draft.tax.reference" class="field-control" maxlength="300" placeholder="可选" /></label>
            </div>
          </fieldset>
          <div class="actions">
            <button class="action-button action-button--primary" type="submit" :disabled="!!pending">
              {{ pending === 'save' ? '正在保存…' : '保存库存与税费' }}
            </button>
            <span v-if="current && dirty" class="muted">有未保存的修改</span>
          </div>
        </form>

        <div class="stack">
          <form class="bento-card panel" @submit.prevent="generate">
            <h2>销量预测报告</h2>
            <p class="muted">粘贴最近 14 至 90 天的连续日销量，零销量日填 0。每行一条，格式为“日期,销量”。</p>
            <label class="sales-label">日销量记录
              <textarea v-model="salesText" class="field-control" rows="4" maxlength="3000"
                placeholder="YYYY-MM-DD,数量" required :disabled="(!current && !importedSales) || !!pending"></textarea>
            </label>
            <div class="field">预测周期 <FieldSelect v-model="horizon" label="预测周期" :options="horizonOptions" :disabled="(!current && !importedSales) || !!pending" /></div>
            <button class="action-button" type="submit" :disabled="!current || dirty || !!pending">
              <AppIcon :name="workspaceIcons.forecast" /> {{ pending === 'forecast' ? '正在生成…' : '生成并保存预测' }}
            </button>
            <div v-if="importedSales" class="actions">
              <p class="muted">保存新的销量预测后，仓库风险分析会使用这份数据。</p>
              <button class="action-button" type="button" :disabled="!!pending" @click="resetSales">撤销销量导入</button>
            </div>
            <div v-if="current?.forecast" class="forecast-result">
              <div class="muted">未来 {{ current.forecast.horizon_days }} 天 · 历史成交推算</div>
              <strong>{{ number(current.forecast.units_low) }}–{{ number(current.forecast.units_high) }} 件</strong>
              <div class="muted">样本 {{ current.forecast.observed_from }} 至 {{ current.forecast.observed_to }}</div>
              <small>以历史 7 日均量的上下界推算，促销和季节变化需另行考虑。</small>
            </div>
          </form>

          <section class="bento-card panel" aria-labelledby="warehouse-agent">
            <h2 id="warehouse-agent"><AppIcon name="spark" /> 仓库风险 Agent</h2>
            <label class="model-option"><input v-model="useAi" type="checkbox" :disabled="!!pending" /> 用已配置的 AI 整理行动优先级</label>
            <button class="action-button action-button--primary" type="button" :disabled="!current || dirty || importedSales || !!pending" @click="analyze">
              {{ pending === 'assess' ? '正在分析…' : '分析库存与税费风险' }}
            </button>
            <p v-if="!current" class="muted">先保存仓库商品，再开始分析。</p>
            <template v-if="assessment">
              <div class="assessment-header">
                <span class="severity" :data-tone="assessment.level">{{ severityLabels[assessment.level] }}</span>
                <small class="muted">{{ assessment.assessed_on }} · 记录版本 {{ assessment.revision }}</small>
              </div>
              <dl class="risk-metrics">
                <div><dt>可售库存</dt><dd>{{ number(assessment.available) }} 件</dd></div>
                <div><dt>覆盖天数</dt><dd>{{ assessment.coverage_days === null ? '待估算' : number(assessment.coverage_days) + ' 天' }}</dd></div>
                <div><dt>补货参考</dt><dd>{{ assessment.suggested_replenishment === null ? '待估算' : number(assessment.suggested_replenishment) + ' 件' }}</dd></div>
              </dl>
              <ul v-if="assessment.findings.length" class="findings">
                <li v-for="finding in assessment.findings" :key="finding.code">
                  <span class="severity" :data-tone="finding.severity">{{ severityLabels[finding.severity] }}</span>
                  <strong>{{ finding.title }}</strong>
                  <p class="muted">{{ finding.evidence }}</p>
                  <p>{{ finding.action }}</p>
                </li>
              </ul>
              <p v-else class="muted">按当前快照与预测，未触发风险规则。</p>
              <div v-if="assessment.ai_summary" class="forecast-result">
                <strong>AI 行动摘要</strong>
                <p class="ai-summary">{{ assessment.ai_summary }}</p>
              </div>
              <p v-else-if="assessment.ai_status === 'unconfigured'" class="muted">可在账号设置中配置文本模型，当前已给出规则分析。</p>
              <p v-else-if="assessment.ai_status === 'unavailable'" class="muted">模型摘要暂不可用，已保留规则分析和建议。</p>
            </template>
          </section>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

import type { ForecastDays } from '@/api/endpoints/forecast'
import type { ImportPreview, ImportRecord } from '@/api/endpoints/fileIntake'
import {
  assessWarehouse, createWarehouse, forecastWarehouse, listWarehouse, saveWarehouse,
  type DailySale, type WarehouseAssessment, type WarehouseRecord, type WarehouseStock,
} from '@/api/endpoints/warehouse'
import AppIcon from '@/components/common/AppIcon.vue'
import ErrorBanner from '@/components/common/ErrorBanner.vue'
import FieldDate from '@/components/common/FieldDate.vue'
import FileImportAssistant from '@/components/common/FileImportAssistant.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import AccountDrawerTrigger from '@/components/layout/AccountDrawerTrigger.vue'
import WarehouseDemo from '@/components/warehouse/WarehouseDemo.vue'
import { messageFor } from '@/data/errorMessages'
import { importValues } from '@/data/fileImportFields'
import { importedSalesText, warehouseRows } from '@/data/warehouseFile'
import { workspaceIcons } from '@/data/workspaceIcons'
import { useSessionStore } from '@/stores/session'
import { useToast } from '@/composables/useToast'

const session = useSessionStore()
const route = useRoute()
const demoMode = computed(() => route.query.demo === '1')
const records = ref<WarehouseRecord[]>([])
const selected = ref('')
const current = computed(() => records.value.find((row) => row.id === selected.value))
const draft = ref(emptyStock())
const taxDate = computed({ get: () => draft.value.tax.due_on ?? '', set: (value) => { draft.value.tax.due_on = value || null } })
const assessment = ref<WarehouseAssessment>()
const salesText = ref('')
const horizon = ref<ForecastDays>(30)
const useAi = ref(false)
const pending = ref('')
const error = ref('')
const toast = useToast()
const overwriteImport = ref(false)
const importedSales = ref(false)
const editedStockFields = new Set<string>()
let assigningDraft = false
let request: AbortController | undefined

const taxOptions = [
  { value: 'unknown', label: '待确认' }, { value: 'pending', label: '待处理' },
  { value: 'paid', label: '已缴纳' }, { value: 'not_applicable', label: '财务确认不适用' },
] as const
const horizonOptions = ([30, 60, 90] as const).map((value) => ({ value, label: '未来 ' + value + ' 天' }))
const severityLabels = { clear: '未发现规则风险', unknown: '资料待补', warning: '需要关注', high: '高风险' }
const priority = { high: 0, warning: 1, unknown: 2, clear: 3 }
const rankedRecords = computed(() => [...records.value].sort((a, b) => priority[a.overview.level] - priority[b.overview.level]))
const warehouseCount = computed(() => new Set(records.value.map(({ stock }) => stock.warehouse.toLowerCase())).size)
const flaggedCount = computed(() => records.value.filter(({ overview }) => overview.level !== 'clear').length)
const itemOptions = computed(() => [{ value: '', label: '新建仓库商品' }, ...records.value.map(({ id, stock }) => ({
  value: id, label: [stock.warehouse, stock.sku, stock.platform, stock.market].join(' · '),
}))])
const selection = computed({ get: () => selected.value, set: selectDraft })
const dirty = computed(() => !!current.value && JSON.stringify(payload()) !== JSON.stringify(current.value.stock))
const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 1 }).format

function today() {
  return new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
}

function emptyStock(): WarehouseStock {
  return {
    warehouse: '', sku: '', product: '', market: '', platform: '', stock_as_of: today(),
    on_hand: 0, reserved: 0, lead_days: 7, safety_stock: 0,
    tax: { status: 'unknown', due_on: null, amount: null, currency: null, reference: '' },
  }
}

function payload(): WarehouseStock {
  const stock = draft.value
  return {
    ...stock,
    tax: { ...stock.tax, due_on: stock.tax.due_on || null, amount: stock.tax.amount || null,
      currency: stock.tax.currency?.toUpperCase() || null },
  }
}

function selectDraft(id: string) {
  selected.value = id
  overwriteImport.value = false
  const row = current.value
  assigningDraft = true
  draft.value = row ? { ...row.stock, tax: { ...row.stock.tax } } : emptyStock()
  assigningDraft = false
  editedStockFields.clear()
  resetSales()
  assessment.value = undefined
  error.value = ''

}

function resetSales() {
  const forecast = current.value?.forecast
  salesText.value = forecast?.sales.map(({ day, units }) => `${day},${units}`).join('\n') ?? ''
  importedSales.value = false
  horizon.value = forecast?.horizon_days ?? 30
}

function sameStock(left: WarehouseStock, right: WarehouseStock): boolean {
  const fields = ['warehouse', 'sku', 'market', 'platform'] as const
  return fields.every((key) => left[key].trim().toLowerCase() === right[key].trim().toLowerCase())
}

function fillMissing<T extends object>(base: T, patch: Partial<T>, protect: (key: keyof T) => boolean): T {
  const result = { ...base }
  for (const key of Object.keys(patch) as (keyof T)[]) {
    const value = patch[key]
    if (value !== undefined && !protect(key)) result[key] = value
  }
  return result
}

function applyImport(preview: ImportPreview, record?: ImportRecord): string {
  const stocks = preview.sections.filter(section => section.kind === 'stock').flatMap(section => section.records)
  const salesRows = preview.sections.filter(section => section.kind === 'sales').flatMap(section => section.records)
  const parsed = warehouseRows(stocks.map(importValues), salesRows.map(importValues))
  const patch = record ? warehouseRows([importValues(record)], []).stocks[0] : undefined
  const currentDraft = draft.value
  const merged = { ...currentDraft, ...patch, tax: { ...currentDraft.tax, ...patch?.tax } }
  const scopeChanged = !!patch && (['warehouse', 'sku', 'market', 'platform'] as const).some(key =>
    currentDraft[key] && patch[key] && currentDraft[key].trim().toLowerCase() !== patch[key]?.trim().toLowerCase())
  if (scopeChanged && (dirty.value || !current.value)) {
    throw new Error('导入资料与当前仓库或 SKU 不一致，请先保存现有草稿，再选择对应商品或新建 SKU。')
  }
  const canKeepDraft = !scopeChanged
  if (scopeChanged && (!patch?.sku || !patch.warehouse)) throw new Error('请先在导入预览补齐仓库与 SKU，再切换目标。')
  const matched = records.value.find((row) => sameStock(row.stock, merged))
  const base = canKeepDraft ? currentDraft : matched?.stock ?? emptyStock()
  const prior = canKeepDraft ? current.value : matched
  const overwrite = overwriteImport.value
  const protectedValue = (path: string, value: unknown) => !overwrite && (
    (canKeepDraft && editedStockFields.has(path) && value !== null && value !== '')
    || !!prior && value !== null && value !== '' && value !== 'unknown'
  )
  const { tax, ...attributes } = patch ?? {}
  const stock = fillMissing(base, attributes, key => protectedValue(key, base[key]))
  stock.tax = fillMissing(base.tax, tax ?? {}, key => protectedValue('tax.' + key, base.tax[key]))
  if (stock.reserved > stock.on_hand) throw new Error('预留库存不能大于账面库存，请核对表格后重试。')
  const hasSalesDraft = canKeepDraft ? salesText.value.trim() : prior?.forecast?.sales.length
  const sales = !hasSalesDraft || overwrite ? importedSalesText(parsed, stock) : ''
  if (!patch && !sales) throw new Error(hasSalesDraft && !overwrite
    ? '当前已有销量草稿。勾选覆盖已有字段和销量草稿后可重新填入。' : '未找到当前仓库 SKU 的销量，请先选定对应商品。')
  if (!scopeChanged && !sales && JSON.stringify(stock) === JSON.stringify(base)) {
    throw new Error('没有可更新的字段。可调整映射，或确认后勾选覆盖已有字段。')
  }
  if (!canKeepDraft) selectDraft(matched?.id ?? '')
  if (patch) draft.value = stock
  if (sales) {
    salesText.value = sales
    importedSales.value = true
  }
  assessment.value = undefined
  const status = patch
    ? `已填入库存与税费表单${sales ? '，并带入日销量' : ''}。核对后保存，再运行分析。`
    : '已填入日销量。核对日期后可生成预测。'
  overwriteImport.value = false
  return status + (parsed.skipped ? '部分格式无效的值未带入，请核对。' : '')
}

watch(() => ({ ...draft.value, tax: { ...draft.value.tax } }), (next, prior) => {
  if (assigningDraft) return
  for (const key of Object.keys(next) as (keyof WarehouseStock)[]) {
    if (key !== 'tax' && next[key] !== prior[key]) editedStockFields.add(key)
  }
  for (const key of Object.keys(next.tax) as (keyof WarehouseStock['tax'])[]) {
    if (next.tax[key] !== prior.tax[key]) editedStockFields.add('tax.' + key)
  }
}, { flush: 'sync' })

function setRecord(row: WarehouseRecord) {
  records.value = [...records.value.filter(({ id }) => id !== row.id), row].sort((a, b) =>
    a.stock.warehouse.localeCompare(b.stock.warehouse, 'zh-CN') || a.stock.sku.localeCompare(b.stock.sku))
  selectDraft(row.id)
}

async function run(name: string, action: (signal: AbortSignal) => Promise<() => void>) {
  if (pending.value || !session.user) return
  const active = new AbortController()
  request = active
  pending.value = name
  error.value = ''
  try {
    const apply = await action(active.signal)
    if (request === active) apply()
  } catch (cause) {
    if (request === active) {
      // 列表加载失败属于区域级错误（横条 + 重试）；其余操作失败走操作级 Toast。
      if (name === 'load') error.value = messageFor(cause, '操作失败，请重试。')
      else toast.error(messageFor(cause, '操作失败，请重试。'))
    }
  } finally {
    if (request === active) {
      request = undefined
      pending.value = ''
    }
  }
}

function refresh() {
  return run('load', async (signal) => {
    const rows = await listWarehouse(signal)
    return () => {
      const id = typeof route.query.item === 'string' ? route.query.item : selected.value
      records.value = rows
      selectDraft(rows.some((row) => row.id === id) ? id : rows[0]?.id ?? '')
    }
  })
}

watch(() => route.query.item, (id) => {
  if (typeof id === 'string' && !pending.value && records.value.some((row) => row.id === id)) selectDraft(id)
})

function persist() {
  const stock = payload()
  const row = current.value
  const stagedSales = importedSales.value ? salesText.value : ''
  const period = horizon.value
  return run('save', async (signal) => {
    if (!stock.stock_as_of || stock.stock_as_of > today()) throw new Error('请填写有效的盘点日期，日期不得晚于今天。')
    if (!!stock.tax.amount !== !!stock.tax.currency) throw new Error('税费金额和币种须同时填写。')
    const saved = await (row ? saveWarehouse(row, stock, signal) : createWarehouse(stock, signal))
    return () => {
      setRecord(saved)
      if (stagedSales) {
        salesText.value = stagedSales
        horizon.value = period
        importedSales.value = true
      }
      toast.success(row?.forecast && !saved.forecast && !stagedSales
        ? '已保存。商品范围已变化，请重新录入对应销量。' : '库存与税费已保存。')
    }
  })
}

function readSales(): DailySale[] {
  const lines = salesText.value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean)
  if (/^(日期|day|date)[,，\t]\s*(销量|units)$/i.test(lines[0] ?? '')) lines.shift()
  if (lines.length < 14 || lines.length > 90) throw new Error('请填写 14 至 90 天的连续日销量。')
  return lines.map((line, index) => {
    const match = /^(\d{4}-\d{2}-\d{2})\s*[,，\t]\s*(\d{1,8})$/.exec(line)
    if (!match || Number(match[2]) > 10_000_000) throw new Error('第 ' + (index + 1) + ' 行需要填写日期和有效的整数销量。')
    return { day: match[1], units: Number(match[2]) }
  })
}

function generate() {
  const row = current.value
  if (!row || dirty.value) return
  return run('forecast', async (signal) => {
    const saved = await forecastWarehouse(row, horizon.value, readSales(), signal)
    return () => { setRecord(saved); toast.success('已保存销量预测，仓库风险 Agent 可以读取。') }
  })
}

function analyze() {
  const row = current.value
  if (!row || dirty.value || importedSales.value) return
  return run('assess', async (signal) => {
    const result = await assessWarehouse(row, useAi.value, signal)
    return () => { assessment.value = result }
  })
}

watch(() => demoMode.value ? undefined : session.user?.id, (id) => {
  request?.abort()
  request = undefined
  pending.value = ''
  records.value = []
  overwriteImport.value = false
  useAi.value = false
  selectDraft('')
  if (id) void refresh()
}, { immediate: true })
onBeforeUnmount(() => { request?.abort(); request = undefined })
</script>

<style scoped>
.warehouse-page, .stack, .panel, .findings { display: grid; gap: var(--sp-3); min-width: 0; align-content: start; }
.warehouse-page { gap: var(--workspace-section-gap); }
.workspace-grid { display: grid; grid-template-columns: 1fr 1fr; gap: var(--workspace-section-gap); align-items: start; }
.stack { gap: var(--workspace-section-gap); }
.panel { padding: clamp(16px, 2.4vw, 24px); justify-items: start; }
.panel > :deep(.import-assistant) { width: 100%; }
.import-overwrite { display: flex; align-items: center; gap: 6px; font-size: .9rem; }
.picker { grid-template-columns: minmax(0, 1fr) auto auto; align-items: end; }
.picker > :first-child, fieldset, .field, .sales-label, .forecast-result, .risk-metrics, .findings { width: 100%; min-width: 0; }
h2, p, dl, dd, ul { margin: 0; overflow-wrap: anywhere; }
h2 { display: flex; align-items: center; gap: var(--sp-2); }
h2 { font-size: var(--fs-section); }
h2 .app-icon { color: var(--c-primary); }
fieldset { padding: 0; margin: 0; border: 0; }
.tax-fields { border-top: 1px solid var(--c-line); padding-top: var(--sp-3); }
.inventory-overview { padding: var(--sp-3); }
.inventory-overview summary { cursor: pointer; }
.inventory-overview summary span { color: var(--c-ink-2); margin-inline-start: var(--sp-2); }
.inventory-list { display: grid; gap: var(--sp-2); margin-top: var(--sp-3); }
.inventory-row { display: grid; grid-template-columns: 1.2fr .8fr 1fr; gap: var(--sp-2); text-align: start;
  padding: var(--sp-2) var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control);
  background: var(--c-card); color: inherit; font: inherit; cursor: pointer; }
.inventory-row[aria-pressed="true"], .inventory-row:hover { background: var(--c-selected); }
.inventory-row small { display: block; color: var(--c-ink-2); overflow-wrap: anywhere; }
.fields { display: grid; grid-template-columns: 1fr 1fr; gap: var(--sp-3); }
label, .field { display: grid; gap: var(--sp-1); min-width: 0; }
.wide { grid-column: 1 / -1; }
.actions, .assessment-header { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.model-option { display: flex; align-items: center; gap: var(--sp-2); }
.muted { color: var(--c-ink-2); }
.error { color: var(--c-red); }
.forecast-result, .risk-metrics, .findings li { border-radius: var(--r-control); background: var(--c-selected); padding: var(--sp-3); }
.forecast-result strong { display: block; color: var(--c-primary); font-size: 18px; }
.risk-metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--sp-2); }
.risk-metrics dt { color: var(--c-ink-2); }
.risk-metrics dd { font-weight: 700; font-variant-numeric: tabular-nums; }
.findings { padding: 0; list-style: none; }
.findings p { margin-top: var(--sp-1); }
.severity { display: inline-block; margin-inline-end: var(--sp-2); border-radius: 6px; padding: 2px var(--sp-2); font-weight: 650; background: var(--c-selected); color: var(--c-primary); }
.severity[data-tone="clear"] { background: var(--c-green-bg); color: var(--c-green); }
.severity[data-tone="warning"] { background: var(--c-yellow-bg); color: var(--c-yellow); }
.severity[data-tone="high"] { background: var(--c-red-bg); color: var(--c-red); }
.ai-summary { white-space: pre-wrap; }
@media (max-width: 1040px) { .workspace-grid { grid-template-columns: 1fr; } }
@media (max-width: 570px) {
  .picker, .inventory-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .picker > :first-child, .inventory-row > :last-child { grid-column: 1 / -1; }
}
</style>
