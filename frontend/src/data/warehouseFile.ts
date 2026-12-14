import type { ExtractedFile } from '@/api/endpoints/fileIntake'
import type { WarehouseStock } from '@/api/endpoints/warehouse'
import { fileRows, productFileFields } from './fileFields'

const stockFields = {
  warehouse: ['仓库', '仓库名称', '仓位'],
  sku: ['商品编码', '货号', '库存编码'],
  product: productFileFields.product,
  market: productFileFields.market,
  platform: productFileFields.platform,
  stock_as_of: ['盘点日期', '库存日期', '盘点日', '盘点时间', '日期', 'date', 'as of'],
  on_hand: ['账面库存', '当前库存', '现有库存', '库存', 'on hand', 'stock'],
  reserved: ['已预留', '预留量', '预留库存', '锁定库存'],
  lead_days: ['补货到仓周期', '补货周期', '到仓天数', '交货周期', 'lead time'],
  safety_stock: ['安全库存', '最低库存'],
  status: ['税费状态', '缴纳状态', 'tax status'],
  due_on: ['台账截止日', '税费截止日', '到期日', '税费到期日', 'tax due'],
  amount: ['税费金额', '应缴税费', '税额', 'tax amount'],
  currency: ['币种', '货币'],
  reference: ['凭证编号', '凭证编号或财务依据', '财务依据', '税费凭证'],
} as const

const saleFields = {
  sku: stockFields.sku, warehouse: stockFields.warehouse,
  day: ['日期', '销售日期', '成交日期', '统计日期', 'date'],
  units: ['销量', '日销量', '成交量', '销售数量', '成交件数', 'quantity'],
} as const

const taxStatuses: Record<string, WarehouseStock['tax']['status']> = {
  unknown: 'unknown', pending: 'pending', paid: 'paid', not_applicable: 'not_applicable',
  待确认: 'unknown', 待处理: 'pending', 未缴纳: 'pending', 待缴纳: 'pending',
  已缴纳: 'paid', 已缴: 'paid', 不适用: 'not_applicable', 财务确认不适用: 'not_applicable',
}

type StockPatch = Partial<Omit<WarehouseStock, 'tax'>> & { tax: Partial<WarehouseStock['tax']> }

function normalizedDate(value: string): string | undefined {
  const parts = /^(\d{4})(?:[-/.]|年)(\d{1,2})(?:[-/.]|月)(\d{1,2})日?$/.exec(value)
  if (!parts) return
  const result = [parts[1], parts[2].padStart(2, '0'), parts[3].padStart(2, '0')].join('-')
  const time = Date.parse(result)
  if (Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === result) return result
}

function integer(value: string, maximum: number, minimum = 0): number | undefined {
  const normalized = numberText(value)
  if (!normalized || !/^\d+$/.test(normalized)) return
  const parsed = Number(normalized)
  if (parsed >= minimum && parsed <= maximum) return parsed
}

function numberText(value: string): string | undefined {
  if (!/^(?:\d+|\d{1,3}(?:[,，]\d{3})+)(?:\.\d+)?$/.test(value)) return
  return value.replace(/[,，]/g, '')
}
export function warehouseFile(source: ExtractedFile) {
  return warehouseRows(
    fileRows(source, stockFields, (keys) => keys.some((key) => !['sku', 'warehouse', 'stock_as_of'].includes(key))),
    fileRows(source, saleFields, (keys) => keys.includes('day') && keys.includes('units')),
  )
}

export function warehouseRows(rows: Record<string, string | undefined>[], salesRows: Record<string, string | undefined>[]) {
  let skipped = false
  const stocks = rows.map((row): StockPatch => {
    const stock: StockPatch = { tax: {} }
    for (const [key, length] of [['warehouse', 80], ['sku', 80], ['product', 120], ['market', 80], ['platform', 80]] as const) {
      const value = row[key]
      if (value) stock[key] = value.slice(0, length)
    }
    for (const key of ['on_hand', 'reserved', 'lead_days', 'safety_stock'] as const) {
      const value = row[key]
      if (!value) continue
      const parsed = key === 'lead_days' ? integer(value, 365, 1) : integer(value, 10_000_000)
      if (parsed === undefined) skipped = true
      else stock[key] = parsed
    }
    if (row.stock_as_of) {
      const date = normalizedDate(row.stock_as_of)
      if (date) stock.stock_as_of = date
      else skipped = true
    }
    if (row.due_on) {
      const date = normalizedDate(row.due_on)
      if (date) stock.tax.due_on = date
      else skipped = true
    }
    if (row.status) {
      const key = row.status.toLowerCase()
      if (Object.prototype.hasOwnProperty.call(taxStatuses, key)) stock.tax.status = taxStatuses[key]
      else skipped = true
    }
    if (row.reference) stock.tax.reference = row.reference.slice(0, 300)
    if (row.amount || row.currency) {
      const amount = numberText(row.amount ?? '') ?? ''
      const currency = row.currency?.toUpperCase() ?? ''
      if (/^\d{1,12}(?:\.\d{1,4})?$/.test(amount) && /^[A-Z]{3}$/.test(currency)) {
        stock.tax.amount = amount
        stock.tax.currency = currency
      } else skipped = true
    }
    return stock
  }).filter((row) => Object.keys(row).length > 1 || Object.keys(row.tax).length > 0)
  const sales = salesRows
    .flatMap((row) => {
      const day = normalizedDate(row.day ?? '')
      const units = integer(row.units ?? '', 10_000_000)
      if (!day || units === undefined) {
        skipped = true
        return []
      }
      return [{ day, units, sku: row.sku, warehouse: row.warehouse, market: row.market, platform: row.platform }]
    })
  if (!stocks.length && !sales.length) throw new Error('未找到仓库字段或日销量。库存表可用「仓库、SKU、商品名称、账面库存」等列，销量表用「日期、销量」。')
  return { stocks, sales, skipped }
}

export function importedSalesText(data: ReturnType<typeof warehouseFile>, stock: WarehouseStock): string {
  const same = (left: string, right: string) => left.trim().toLowerCase() === right.trim().toLowerCase()
  const uniqueSku = data.stocks.filter((row) => same(row.sku ?? '', stock.sku)).length <= 1
  // A sale without a SKU can only be assigned when there is one unambiguous inventory row.
  const sales = data.sales.filter((row) =>
    (row.sku ? same(row.sku, stock.sku) : data.stocks.length <= 1)
    && (row.warehouse ? same(row.warehouse, stock.warehouse) : data.stocks.length <= 1 || !!row.sku && uniqueSku)
    && (!row.market || same(row.market, stock.market))
    && (!row.platform || same(row.platform, stock.platform)),
  ).sort((a, b) => a.day.localeCompare(b.day))
  if (sales.length > 90) throw new Error('销量表超过 90 天，请保留最近 14 至 90 天后再导入。')
  if (new Set(sales.map((row) => row.day)).size !== sales.length) throw new Error('同一仓库和 SKU 有重复的销量日期，请核对后重新导入。')
  return sales.map(({ day, units }) => `${day},${units}`).join('\n')
}
