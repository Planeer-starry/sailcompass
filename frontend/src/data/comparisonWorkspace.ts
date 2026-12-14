import { COMPETITOR_CURRENCIES, type AnalysisResponse } from '@/api/endpoints/competitors'
import { priceInMinorUnits, sourceUrl, type ImportPatch, type ProductDraft } from './competitorProducts'

export const MAX_COMPETITORS = 4

export interface ImportedProduct {
  source: string
  fields: ImportPatch & Partial<Pick<CompareProduct, 'brand' | 'notes' | 'source'>>
  demo?: boolean
}

export interface CompareProduct extends ProductDraft {
  brand: string
  notes: string
  image: string
  imported?: ImportedProduct
  containsDemoImport?: boolean
}

export interface ComparisonHistory {
  date: number
  products: CompareProduct[]
  response: AnalysisResponse
  hasDemoSource?: boolean
}

interface SavedWorkspace {
  draft?: CompareProduct[]
  history: ComparisonHistory[]
}

const currencyLabels = {
  USD: '$ USD · 美元', EUR: '€ EUR · 欧元', GBP: '£ GBP · 英镑', JPY: '¥ JPY · 日元',
  CAD: 'C$ CAD · 加元', AUD: 'A$ AUD · 澳元', CNY: '¥ CNY · 人民币', HKD: 'HK$ HKD · 港币',
}
export const currencyOptions = COMPETITOR_CURRENCIES.map((value) => ({ value, label: currencyLabels[value] }))

export type ProductErrors = Partial<Record<'name' | 'price' | 'source', string>>

export function validateProduct(product: CompareProduct): ProductErrors {
  const errors: ProductErrors = {}
  if (!product.name.trim()) errors.name = '请输入商品名称。'
  if (product.price.trim() && priceInMinorUnits(product.price, product.currency) === null) {
    errors.price = product.currency === 'JPY' ? '日元报价请输入非负整数。' : '请输入非负金额，最多保留两位小数。'
  }
  const url = sourceUrl(product.source)
  if (product.source.trim() && (!url || url.length > 2048)) errors.source = '请输入 2048 字符以内的有效 HTTP 或 HTTPS 链接。'
  return errors
}

export function hasProductDetails(product: CompareProduct): boolean {
  return [product.name, product.price, product.source, product.brand, product.specs, product.sellingPoints,
    product.image, product.notes].some((value) => value.trim())
}

export function completeness(product: CompareProduct): number {
  const filled = [product.name.trim(), product.brand.trim(), sourceUrl(product.source),
    priceInMinorUnits(product.price, product.currency) !== null, product.specs.trim(),
    product.sellingPoints.trim(), product.image]
  return Math.round(filled.filter(Boolean).length / filled.length * 100)
}

function storageKey(scope: string): string { return `sailcompass:comparison:v1:${scope}` }

export function readComparisonWorkspace(scope: string): SavedWorkspace {
  const saved = JSON.parse(localStorage.getItem(storageKey(scope)) ?? '{}') as Partial<SavedWorkspace>
  return { draft: saved?.draft, history: saved?.history ?? [] }
}

export function writeComparisonWorkspace(scope: string, workspace: SavedWorkspace): void {
  localStorage.setItem(storageKey(scope), JSON.stringify(workspace))
}
