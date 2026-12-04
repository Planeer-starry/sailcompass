import { ApiError, post } from '@/api/client'

export const COMPETITOR_CURRENCIES = ['USD', 'EUR', 'GBP', 'JPY', 'CAD', 'AUD', 'CNY', 'HKD'] as const
export type CompetitorCurrency = (typeof COMPETITOR_CURRENCIES)[number]

export interface ProductQuote {
  amount_minor: number
  currency: CompetitorCurrency
}

export interface ComparisonProduct {
  name: string
  quote: ProductQuote | null
  specs: string | null
  selling_points: string | null
  source_url: string | null
}

export interface ComparisonRequest {
  own_product: ComparisonProduct
  competitors: ComparisonProduct[]
  report_context?: { task_id: string }
}

export interface ImportedCompetitor {
  product: Partial<Omit<ComparisonProduct, 'name'>> & { name?: string | null }
  demo?: boolean
}

export interface AnalysisEvidence {
  product_index: number
  field: 'quote' | 'specs' | 'selling_points'
}

export interface AnalysisFinding {
  title: string
  detail: string
  evidence: AnalysisEvidence[]
}

export interface CompetitorAnalysis {
  summary: string
  strengths: AnalysisFinding[]
  opportunities: AnalysisFinding[]
  caveats: string[]
}

export interface AnalysisResponse {
  analysis: CompetitorAnalysis
  demo: boolean
}

export function importCompetitor(url: string, signal: AbortSignal): Promise<ImportedCompetitor> {
  return post('/api/v1/competitors/import', { url }, { signal })
}

export function requestCompetitorAnalysis(
  request: ComparisonRequest,
  signal: AbortSignal,
): Promise<AnalysisResponse | ReadableStream<Uint8Array>> {
  return post('/api/v1/competitors/compare', { ...request, analyze: true }, {
    signal, headers: { Accept: 'text/event-stream, application/json' },
  })
}

export function competitorRequestError(error: unknown, feature: string, fallback: string): string {
  if (error instanceof ApiError) {
    if (error.status === 501 || (error.status === 404 && ['HTTP_404', 'NOT_FOUND'].includes(error.code))) {
      return `当前服务尚未开通${feature}。${fallback}`
    }
    if (error.status === 429) return '请求过于频繁，请稍后重试。'
    if (!error.code.startsWith('HTTP_') && error.code !== 'NETWORK_ERROR') return error.message
  }
  return `${feature}暂时失败。${fallback}`
}
