import { COMPETITOR_CURRENCIES, type CompetitorCurrency, type ProductQuote } from '@/api/endpoints/competitors'

export interface ProductDraft {
  id: number
  name: string
  price: string
  currency: CompetitorCurrency
  specs: string
  sellingPoints: string
  source: string
}

export type ImportPatch = Partial<Pick<ProductDraft, 'name' | 'price' | 'currency' | 'specs' | 'sellingPoints'>>

function currencyScale(currency: CompetitorCurrency): number {
  return currency === 'JPY' ? 1 : 100
}

export function priceInMinorUnits(raw: string, currency: CompetitorCurrency): number | null {
  const price = raw.trim()
  const pattern = currency === 'JPY' ? /^\d+$/ : /^(?:\d+(?:\.\d{0,2})?|\.\d{1,2})$/
  if (!pattern.test(price)) return null
  const [whole, fraction = ''] = price.split('.')
  const units = Number(whole) * currencyScale(currency) + Number(fraction.padEnd(2, '0'))
  return Number.isSafeInteger(units) ? units : null
}

export function formatPrice(units: number, currency: CompetitorCurrency): string {
  return new Intl.NumberFormat('zh-CN', { style: 'currency', currency, currencyDisplay: 'code' })
    .format(units / currencyScale(currency))
}

export function quoteToDraft(quote: ProductQuote | null | undefined): ImportPatch {
  if (!quote || !COMPETITOR_CURRENCIES.includes(quote.currency)
      || !Number.isSafeInteger(quote.amount_minor) || quote.amount_minor < 0) return {}
  const scale = currencyScale(quote.currency)
  const whole = Math.floor(quote.amount_minor / scale)
  const fraction = String(quote.amount_minor % scale).padStart(2, '0')
  const price = scale === 1 ? String(whole) : `${whole}.${fraction}`
  return price.length <= 14 ? { price, currency: quote.currency } : {}
}

export function sourceUrl(value: string): string {
  try {
    const parsed = new URL(value.trim())
    if (!['http:', 'https:'].includes(parsed.protocol) || parsed.username || parsed.password) return ''
    return parsed.href
  } catch {
    return ''
  }
}
