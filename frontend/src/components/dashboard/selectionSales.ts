import type { ExtractedFile } from '@/api/endpoints/fileIntake'
import { fileRows, productFileFields } from '@/data/fileFields'
import { warehouseRows } from '@/data/warehouseFile'

// 两个销量入口都只接受单一口径。普通库存导入只按 SKU/仓库取销量列，
// 此处也读取市场、渠道和商品名，防止不同店铺或产品的记录被拼成一条时间线。
export function selectionSalesRows(source: ExtractedFile) {
  return fileRows(source, {
    day: ['日期', '销售日期', '成交日期', '统计日期', 'date'],
    units: ['销量', '日销量', '成交量', '销售数量', '成交件数', 'quantity'],
    sku: ['商品编码', '货号', '库存编码'], warehouse: ['仓库', '仓库名称', '仓位'],
    product: productFileFields.product, market: productFileFields.market, platform: productFileFields.platform,
  }, (keys) => keys.includes('day') && keys.includes('units'))
}

export function readSelectionSales(source: ExtractedFile, rows = selectionSalesRows(source)) {
  if (source.truncated) throw new Error('销售表格被截断，请拆分后重新导入。')
  if (new Set(rows.map(({ sku, product, market, platform, warehouse }) =>
    JSON.stringify([sku, product, market, platform, warehouse]))).size > 1) {
    throw new Error('每次仅支持同一市场、渠道和仓库的单个 SKU，请拆分表格后重新导入。')
  }
  if (rows.length < 14 || rows.length > 90) throw new Error('请填写 14 至 90 天的有效销售日期和整数销量。')
  const { sales, skipped } = warehouseRows([], rows)
  if (skipped) throw new Error('请填写有效销售日期和非负整数销量。')
  const ordered = sales.map(({ day, units }) => ({ day, units })).sort((a, b) => a.day.localeCompare(b.day))
  if (ordered.some(({ day }, index) => index > 0 && Date.parse(day) - Date.parse(ordered[index - 1].day) !== 86_400_000)) {
    throw new Error('销售日期必须连续且不能重复，零销量当天请填写 0。')
  }
  return ordered
}
