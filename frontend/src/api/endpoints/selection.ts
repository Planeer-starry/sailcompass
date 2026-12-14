import { del, get, patch, post, request, requestBlob } from '@/api/client'
import type { DailySale, WarehouseAssessment, WarehouseRecord } from '@/api/endpoints/warehouse'

export type Metric = 'demand' | 'competition' | 'profit' | 'trend' | 'coverage'
export type Weights = Record<Metric, number>
export type SeriesKind = 'search_interest' | 'market_signal' | 'observed_sales'
export type SelectionDays = 7 | 30 | 90 | 365
export interface SelectionQuery {
  id?: string
  market: string
  platform: string
  days: SelectionDays
  query?: string
  category?: string
  weights: Weights
}
export interface SelectionSeries {
  kind: SeriesKind
  source: string
  source_url: string | null
  method: string
  from: string
  to: string
  points: { day: string; value: number }[]
}
export interface Opportunity {
  id: string
  rank: number | null
  product: string
  category: string
  keyword: string
  market: string
  platform: string
  observed_at: string
  warehouse_id?: string
  score: number | null
  scores: Record<Metric, number | null>
  coverage: number
  demand: number | null
  trend: 'up' | 'stable' | 'down' | 'unknown'
  trend_change: number | null
  competition: 'low' | 'medium' | 'high' | 'unknown'
  competitors: number | null
  margin: number | null
  price: { low: string; high: string; currency: string; day: string } | null
  economics: { sale_price: string; unit_cost: string; currency: string } | null
  series: SelectionSeries[]
}
export interface OpportunityList {
  market: string
  platform: string
  from: string
  to: string
  items: Opportunity[]
}
export interface SelectionObservation {
  product: string
  category?: string
  keyword?: string
  day: string
  value?: string
  competitors?: string
  low?: string
  high?: string
  currency?: string
  sale_price?: string
  unit_cost?: string
}
export interface DatasetInput {
  market: string
  platform: string
  kind: 'search_interest' | 'market_signal'
  source: string
  source_url: string
  method: string
  rows: SelectionObservation[]
}
export type DatasetInfo = Omit<DatasetInput, 'rows'> & { id: string; count: number; from: string; to: string; imported_at: string }
export interface PoolEntry {
  id: string
  saved_at: string
  notes: string
  folder: string
  query: SelectionQuery
  opportunity: Opportunity
}

const path = '/api/v1/selection'
export const queryOpportunities = (query: SelectionQuery, signal?: AbortSignal) =>
  post<OpportunityList>(path + '/opportunities/query', query, { signal })
export const getDatasets = (signal?: AbortSignal) => get<DatasetInfo[]>(path + '/datasets', { signal })
export const saveDataset = (input: DatasetInput, signal?: AbortSignal) => post<DatasetInfo>(path + '/datasets', input, { signal })
export const removeDataset = (id: string) => del(path + '/datasets/' + encodeURIComponent(id))
export const getSelectionPool = (signal?: AbortSignal) => get<PoolEntry[]>(path + '/pool', { signal })
export interface PoolMonitor {
  id: string; status: 'updated' | 'same_date' | 'no_current_data'; score_change: number | null; observed_at: string | null;
}
export const checkSelectionPool = (signal?: AbortSignal) => get<PoolMonitor[]>(path + '/pool/monitor', { signal })
export const saveSelection = (query: SelectionQuery & { id: string }) =>
  request<PoolEntry>(path + '/pool', { method: 'PUT', body: query })
export const editSelection = (id: string, data: Pick<PoolEntry, 'notes' | 'folder'>) =>
  patch<PoolEntry>(path + '/pool/' + encodeURIComponent(id), data)
export const removeSelection = (id: string) => del(path + '/pool/' + encodeURIComponent(id))

export type SelectionExportFormat = 'pdf' | 'docx' | 'xlsx'
export interface SelectionAdvice { text: string; generated_at: string }
export const exportSelection = (query: SelectionQuery, format: SelectionExportFormat, saved: boolean) =>
  requestBlob(path + '/export/' + format + (saved ? '?saved=true' : ''), { method: 'POST', body: query })
export const getSelectionAdvice = (query: SelectionQuery, saved: boolean, signal: AbortSignal) =>
  post<SelectionAdvice>(path + '/advice' + (saved ? '?saved=true' : ''), query, { signal })

export type SkuForecast = Omit<NonNullable<WarehouseRecord['forecast']>, 'horizon_days'> & {
  horizon_days: 7 | 30 | 60 | 90;
  product: string; category: string; market: string; platform: string; source: string;
  units_estimate: number; mae_daily: number; backtest_days: number; observations: number;
  anomalies: DailySale[]; model: string; start_on: string; end_on: string;
  warehouse?: Pick<WarehouseAssessment, 'available' | 'coverage_days' | 'suggested_replenishment' | 'findings'> & {
    estimated_stockout_on: string | null; order_by: string | null;
  };
}
export const forecastSku = (body: Record<string, unknown>, signal?: AbortSignal) => post<SkuForecast>(path + '/forecast', body, { signal })
export interface ForecastAccuracy {
  id: string; start_on: string; end_on: string; horizon_days: number; units_estimate: number; covered_days: number;
  actual_units: number | null; absolute_error: number | null; within_range: boolean | null;
}
export const selectionForecastHistory = (id: string, signal: AbortSignal) =>
  get<ForecastAccuracy[]>(path + '/forecast/history?warehouse_id=' + encodeURIComponent(id), { signal })

export type ProfitScenario = 'conservative' | 'base' | 'optimistic'
export interface ProfitFigures {
  price: string; units: number; unit_cost: string; unit_margin: string; margin_rate: string;
  net_profit: string; breakeven_price: string | null; breakeven_units: number | null;
}
export interface ProfitEstimate {
  currency: string; cost_currency: string; fx: string; fee: string; tax: string; source: string; as_of: string;
  base: ProfitFigures; scenarios: (ProfitFigures & { name: ProfitScenario })[];
}
export const estimateProfit = (body: Record<string, unknown>, signal?: AbortSignal) => post<ProfitEstimate>(path + '/profit', body, { signal })
