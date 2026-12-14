import type { ForecastRequest, ForecastResponse } from '@/api/endpoints/forecast'

export const forecastExampleInput: ForecastRequest = {
  market: '美国', platform: 'Amazon', horizon_days: 30, query: '家居收纳',
}

export const forecastExample: ForecastResponse = {
  demo: true,
  generated_at: '',
  scope: { market: forecastExampleInput.market, platform: forecastExampleInput.platform },
  window: { from: '', to: '' },
  summary: '下面的虚构样例展示如何从候选商品中选出值得小批测试的一款。',
  limitations: ['此示例用于展示选品分析结构。'],
  sources: [],
  candidates: [
    {
      id: 'drawer-example',
      product: '可伸缩抽屉分隔板',
      category: '家居收纳',
      decision: 'test',
      reason: '可拆装设计适合多尺寸抽屉，有清晰的使用场景可做商品素材。',
      risk: '尺寸公差和防滑稳定性会影响退货。',
      next_step: '先验证三种常见抽屉尺寸，核算包装和退货成本。',
      source_ids: [],
      estimate: null,
    },
    {
      id: 'bottle-example',
      product: '可堆叠水瓶收纳架',
      category: '家居收纳',
      decision: 'watch',
      reason: '可围绕大直径水瓶和窄柜空间寻找差异。',
      risk: '包装体积可能抬高履约成本。',
      next_step: '补同站点成交样本，再评估是否试卖。',
      source_ids: [],
      estimate: null,
    },
  ],
}

export interface MarketForecast {
  input: ForecastRequest
  data: ForecastResponse
}

export interface ForecastIssue {
  query: string
  message: string
}

export interface ForecastRun {
  id: string
  date: number
  input: ForecastRequest
  label: string
  reports: MarketForecast[]
  issues: ForecastIssue[]
  status: 'complete' | 'partial' | 'failed' | 'cancelled'
}

export function forecastHistoryKey(scope: string): string {
  return 'sailcompass:market-forecast:v1:' + scope
}
