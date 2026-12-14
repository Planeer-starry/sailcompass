import type { ImportKind, DetectedKind, ImportRecord, ImportSection } from '@/api/endpoints/fileIntake'

export const importKindLabels: Record<DetectedKind, string> = {
  product: '商品资料', stock: '库存与税费', sales: '日销量', document: '文档', competitor: '竞品资料', unknown: '待识别',
}

const product = {
  product: '商品名称', selling_points: '核心卖点', params: '产品参数', category: '产品种类',
  market: '目标市场', platform: '销售渠道', languages: '目标语言',
}
const scope = { sku: 'SKU', warehouse: '仓库', market: product.market, platform: product.platform }
export const importFieldLabels: Record<ImportKind, Record<string, string>> = {
  product,
  stock: { ...scope, product: product.product, stock_as_of: '盘点日期', on_hand: '账面库存', reserved: '已预留',
    lead_days: '补货到仓周期', safety_stock: '安全库存', status: '税费状态', due_on: '税费到期日',
    amount: '税费金额', currency: '币种', reference: '凭证编号' },
  sales: { ...scope, day: '日期', units: '日销量' },
}

export function importValues(record: ImportRecord | undefined): Record<string, string> {
  return Object.fromEntries(Object.entries(record?.fields ?? {}).map(([key, cell]) => [key, cell.value]))
}

export function importCellSource(section: ImportSection, line: number, column: number): string {
  const suffix = section.ocr ? '（OCR）' : ''
  if (!line) return section.name + suffix
  let letters = ''
  for (let index = column; index > 0; index = Math.floor((index - 1) / 26)) {
    letters = String.fromCharCode(65 + (index - 1) % 26) + letters
  }
  return section.name + ' · ' + letters + line + suffix
}
