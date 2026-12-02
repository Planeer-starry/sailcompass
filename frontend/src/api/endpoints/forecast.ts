import { post } from '@/api/client'

export type ForecastDays = 30 | 60 | 90
export type SalesBasis = 'sales_history' | 'calibrated_comparables'
export type Decision = 'test' | 'watch' | 'hold'

export interface ForecastRequest {
  market: string
  platform: string
  horizon_days: ForecastDays
  query: string
}

export interface ForecastSource {
  id: string
  title: string
  kind: 'observed_sales' | 'search_interest' | 'market_signal'
  url: string | null
  through: string
}

export interface ForecastCandidate {
  id: string
  product: string
  category: string
  decision: Decision
  reason: string
  risk: string
  next_step: string
  source_ids: string[]
  estimate: {
    low: number
    high: number
    basis: SalesBasis
    confidence: 'low' | 'medium' | 'high'
    assumptions: string
  } | null
}

export interface ForecastResponse {
  demo: boolean
  generated_at: string
  scope: { market: string; platform: string }
  window: { from: string; to: string }
  summary: string
  limitations: string[]
  candidates: ForecastCandidate[]
  sources: ForecastSource[]
}

export function runSalesForecast(input: ForecastRequest, signal: AbortSignal): Promise<ForecastResponse> {
  return post('/api/v1/sales-forecasts/analyze', input, { signal })
}
