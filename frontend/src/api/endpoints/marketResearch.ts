import { get, post, requestBlob } from '@/api/client'
import type { Metric, SelectionQuery, Weights } from './selection'

export interface ResearchProduct {
  product_name: string; brand: string | null; platform: string | null; market: string | null;
  category: string | null; price: string | null; currency: string | null; product_url: string;
  rating: string | null; review_count: number | null; product_features: string[];
  source_name: string; source_url: string; collected_at: string;
}
export interface ResearchCandidate {
  id: string; product: ResearchProduct; score: number | null; scores: Record<Metric, number | null>;
  trend_direction: 'up' | 'down' | 'stable' | 'unknown';
  coverage: number; sample_competitors: number | null; price_basis: { median: string; sample_size: number } | null;
  demand_evidence: { source: string; source_url: string | null; method: string; from: string; to: string } | null;
}
export interface ResearchSource { id: string; name: string; status: string; message: string; count: number }
export interface ResearchLink { title: string; url: string; source_name: string; collected_at: string }
export interface ResearchAdvice { kind: 'hypothesis' | 'action'; text: string; evidence: string[] }
export interface ResearchSeries {
  kind: 'market_signal' | 'search_interest'; product: string; source: string; method: string; source_url: string | null;
  from: string; to: string; points: { observation_period: string; trend_value: number }[];
}
export interface ResearchReport {
  market: string; platform: string; keyword: string; category: string; window_from: string; window_to: string;
  collected_at: string; weights: Weights; sources: ResearchSource[]; links: ResearchLink[]; series: ResearchSeries[];
  prices: { source_name: string; platform: string | null; market: string | null; currency: string; sample_size: number;
    low: string; median: string; high: string }[];
  ranking: ResearchCandidate[]; limitations: string[]; ai_status: string; advice: ResearchAdvice[];
}
export interface ResearchJob {
  id: string; created_at: string; updated_at: string; query: SelectionQuery; status: 'queued' | 'running' | 'completed' | 'partial' | 'failed' | 'cancelled';
  steps: { stage: string; at: string }[]; sources: ResearchSource[]; report?: ResearchReport | null; error: string | null;
}
const jobs = '/api/v1/selection/research/jobs'
const jobPath = (id: string) => jobs + '/' + encodeURIComponent(id)
export const researchHistory = (signal: AbortSignal) => get<ResearchJob[]>(jobs, { signal })
export const startResearch = (query: SelectionQuery, signal: AbortSignal) => post<ResearchJob>(jobs, query, { signal })
export const readResearch = (id: string, signal?: AbortSignal) => get<ResearchJob>(jobPath(id), { signal })
export const researchEvents = (id: string, signal: AbortSignal) =>
  get<ReadableStream<Uint8Array>>(jobPath(id) + '/events', { headers: { Accept: 'text/event-stream' }, signal })
export const cancelResearch = (id: string) => post<ResearchJob>(jobPath(id) + '/cancel')
export const retryResearch = (id: string, signal: AbortSignal) => post<ResearchJob>(jobPath(id) + '/retry', undefined, { signal })
export const exportResearch = (id: string, type: 'pdf' | 'docx') => requestBlob(jobPath(id) + '/export/' + type)
export const readResearchProduct = (id: string, product: string, signal: AbortSignal) =>
  get<ResearchCandidate & { weights: Weights; advice: ResearchAdvice[] }>(jobPath(id) + '/products/' + encodeURIComponent(product), { signal })
