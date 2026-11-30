import { get } from '@/api/client'

export interface CatalogGroup {
  group: string
  items: string[]
}

export interface CatalogLanguage {
  value: string
  zh: string
}

export interface CatalogResponse {
  version: string
  categories: string[]
  platforms: CatalogGroup[]
  markets: CatalogGroup[]
  languages: CatalogLanguage[]
  defaults: Record<string, string>
}

/** GET /api/v1/catalog → 品类/平台/市场/语言与市场默认语言。 */
export function getCatalog(signal?: AbortSignal): Promise<CatalogResponse> {
  return get<CatalogResponse>('/api/v1/catalog', { signal })
}