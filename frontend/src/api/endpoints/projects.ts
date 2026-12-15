import { get, post } from '@/api/client'
import type { BrandBrief, BrandPlan } from './brandOperations'
import type { ImageAsset } from './images'
import type { AnalysisResponse, ComparisonRequest } from './competitors'
import type { SkuForecast } from './selection'

export interface ProjectBrand { brief: BrandBrief; plan: BrandPlan; edited?: boolean }
export interface ProjectOperation { id: string; title: string; day: string; channel: string; status: 'pending' | 'done' }
export interface ProjectFiles {
  images: ImageAsset[]
  brand: ProjectBrand | null
  operations: ProjectOperation[]
  documents: { name: string; text: string; truncated: boolean; id: string }[]
  comparisons: { summary: string; names: string[]; sources: string[]; demo: boolean; created: number }[]
  forecasts: (Pick<SkuForecast, 'product' | 'source' | 'observations' | 'units_estimate' | 'start_on' | 'end_on' | 'model'> & {created: number})[]
  research: { id: string; keyword: string; collected_at: string; count: number; market: string }[]
  activity: { label: string; created: number }[]
  reports: { id: string; created: number; demo: boolean; status: string }[]
}

export interface ProjectOverview {
  archive?: { reports: number; images: number }
  projects: { id: string; pending: number; review: string; missing_market: boolean; cover: string; actions: number; completed: number; demo: boolean }[]
  membership: { expires_at: number | null; status: string }
}

const path = (id: string) => '/api/v1/projects/' + encodeURIComponent(id)
export const projectOverview = (signal?: AbortSignal) => get<ProjectOverview>('/api/v1/projects/overview', { signal })
export const getProjectFiles = (id: string, signal?: AbortSignal) => get<ProjectFiles>(path(id), { signal })
const save = (id: string, resource: string, body: unknown) => post<void>(path(id) + '/' + resource, body)
export const saveProjectImages = (id: string, ids: number[]) => save(id, 'images', { ids })
export const saveProjectBrand = (id: string, snapshot: ProjectBrand) => save(id, 'brand', snapshot)
export const saveProjectOperation = (id: string, operation: ProjectOperation) => save(id, 'operations', operation)
export const linkProjectResearch = (id: string, job: string) => save(id, 'research', { id: job })
export const linkProjectReport = (id: string, report: string) => save(id, 'reports', { id: report })
export const saveProjectComparison = (id: string, input: ComparisonRequest, output: AnalysisResponse) =>
  save(id, 'comparisons', { product: input.own_product.name, names: input.competitors.map(c => c.name),
    sources: input.competitors.map(c => c.source_url).filter(Boolean), summary: output.analysis.summary, demo: output.demo })
export const attachProjectFile = (id: string, file: File, signal: AbortSignal) => {
  const data = new FormData()
  data.append('file', file)
  return post<void>(path(id) + '/documents', data, { signal })
}
