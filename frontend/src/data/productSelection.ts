import type { Opportunity, SelectionDays, SelectionQuery, Weights } from '@/api/endpoints/selection'
import type { TaskInfo } from '@/api/endpoints/tasks'

export const metricLabels = { demand: '需求表现', competition: '竞争程度', profit: '利润空间', trend: '数据趋势', coverage: '数据覆盖' } as const
export const defaultWeights: Weights = { demand: 30, competition: 20, profit: 25, trend: 15, coverage: 10 }
export const seriesLabels = { search_interest: '搜索热度', market_signal: '市场需求指数', observed_sales: '自有成交' } as const
export const competitionLabels = { low: '低', medium: '中', high: '高', unknown: '待补充' } as const
export const trendLabels = { up: '上升', stable: '稳定', down: '下降', unknown: '待补充' } as const
export const durationOptions = [
  { value: 7, label: '最近 7 天' }, { value: 30, label: '最近 30 天' },
  { value: 90, label: '最近 90 天' }, { value: 365, label: '最近 12 个月' },
] as const

export function selectionDetail(item: Opportunity, query: SelectionQuery, saved = false) {
  return {
    name: 'SelectionOpportunity',
    params: { opportunityId: item.id },
    query: { market: item.market, platform: item.platform, days: String(query.days), weights: (Object.keys(defaultWeights) as (keyof Weights)[]).map((key) => query.weights[key]).join(','), saved: saved ? '1' : undefined },
  }
}

export function parseSelectionDays(value: unknown): SelectionDays {
  return durationOptions.find(({ value: days }) => String(days) === value)?.value ?? 30
}

export function selectionProfit(item: Opportunity) {
  return {
    name: 'SalesForecast', query: { view: 'profit', product: item.product,
      currency: item.economics?.currency, price: item.economics?.sale_price, cost: item.economics?.unit_cost,
      evidence: item.economics ? item.series[0].source : undefined, observed: item.observed_at },
  }
}

export function parseWeights(value: unknown): Weights {
  if (typeof value !== 'string' || !/^\d+(,\d+){4}$/.test(value)) return { ...defaultWeights }
  const [demand, competition, profit, trend, coverage] = value.split(',').map(Number)
  return { demand, competition, profit, trend, coverage }
}

export function researchProduct(item: Opportunity): TaskInfo {
  const facts = [
    item.price && `来源报价 ${item.price.currency} ${item.price.low}–${item.price.high}（${item.price.day}）`,
    item.competitors != null && `样本中可比商品 ${item.competitors} 件`,
    item.series[0] && `来源：${item.series[0].source}，截至 ${item.series[0].to}`,
  ].filter(Boolean).join('；')
  return { product: item.product, category: item.category, market: item.market, platform: item.platform,
    params: facts.slice(0, 240), selling_points: '', languages: [] }
}

export function priceLabel(price: Opportunity['price']): string {
  return price ? `${price.currency} ${price.low}–${price.high}` : '待补充'
}
