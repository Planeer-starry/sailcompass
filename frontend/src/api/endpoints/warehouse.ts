import { get, patch, post } from '@/api/client'
import type { ForecastDays } from './forecast'

export interface WarehouseStock {
  warehouse: string
  sku: string
  product: string
  market: string
  platform: string
  stock_as_of: string
  on_hand: number
  reserved: number
  lead_days: number
  safety_stock: number
  tax: {
    status: 'unknown' | 'pending' | 'paid' | 'not_applicable'
    due_on: string | null
    amount: string | null
    currency: string | null
    reference: string
  }
}

export interface DailySale { day: string; units: number }

type Severity = 'high' | 'warning' | 'unknown'

export interface WarehouseRecord {
  id: string
  revision: number
  stock: WarehouseStock
  overview: { level: Severity | 'clear'; available: number; first_finding: string | null }
  forecast: {
    basis: 'sales_history'
    observed_from: string
    observed_to: string
    generated_on: string
    horizon_days: ForecastDays
    units_low: number
    units_high: number
    daily_high: string
    sales: DailySale[]
  } | null
}

export interface WarehouseAssessment {
  revision: number
  assessed_on: string
  level: Severity | 'clear'
  available: number
  coverage_days: number | null
  suggested_replenishment: number | null
  findings: Array<{ code: string; severity: Severity; title: string; evidence: string; action: string }>
  ai_status: 'not_requested' | 'unconfigured' | 'available' | 'unavailable'
  ai_summary: string | null
}

const path = '/api/v1/warehouse/items'

export const listWarehouse = (signal: AbortSignal) => get<WarehouseRecord[]>(path, { signal })
export const createWarehouse = (stock: WarehouseStock, signal: AbortSignal) =>
  post<WarehouseRecord>(path, stock, { signal })
export const saveWarehouse = (item: WarehouseRecord, stock: WarehouseStock, signal: AbortSignal) =>
  patch<WarehouseRecord>(path + '/' + encodeURIComponent(item.id), { ...stock, revision: item.revision }, { signal })
export const forecastWarehouse = (item: WarehouseRecord, horizon_days: ForecastDays, sales: DailySale[], signal: AbortSignal) =>
  post<WarehouseRecord>('/api/v1/sales-forecasts/warehouse/' + encodeURIComponent(item.id), {
    revision: item.revision, horizon_days, sales,
  }, { signal })
export const assessWarehouse = (item: WarehouseRecord, use_ai: boolean, signal: AbortSignal) =>
  post<WarehouseAssessment>('/api/v1/agents/warehouse-risk/' + encodeURIComponent(item.id) + '/analyze', {
    revision: item.revision, use_ai,
  }, { signal })

export interface WarehouseDemoRecord extends WarehouseRecord { scenario: string }

export const listWarehouseDemo = (signal: AbortSignal) =>
  get<{ demo: true; items: WarehouseDemoRecord[] }>('/api/v1/warehouse/demo', { signal })

export const assessWarehouseDemo = (id: string, signal: AbortSignal) =>
  get<WarehouseAssessment & { demo: true }>('/api/v1/warehouse/demo/' + encodeURIComponent(id) + '/analyze', { signal })

export const previewWarehouseDemo = (stock: WarehouseStock, sales: DailySale[], signal: AbortSignal) =>
  post<WarehouseAssessment & { demo: true }>('/api/v1/warehouse/demo/preview', { stock, sales }, { signal })

export const previewHistoryForecast = (sales: DailySale[], horizon_days: ForecastDays, signal: AbortSignal) =>
  post<NonNullable<WarehouseRecord['forecast']>>('/api/v1/sales-forecasts/history-preview', { sales, horizon_days }, { signal })
