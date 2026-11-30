import { defineStore } from 'pinia'
import { getCatalog, type CatalogResponse } from '@/api/endpoints/catalog'

interface CatalogState {
  data: CatalogResponse | null
  loading: boolean
  error: string | null
}

export const useCatalogStore = defineStore('catalog', {
  state: (): CatalogState => ({
    data: null,
    loading: false,
    error: null,
  }),
  getters: {
    categories: (state): string[] => state.data?.categories ?? [],
    platforms: (state) => state.data?.platforms ?? [],
    markets: (state) => state.data?.markets ?? [],
    languages: (state) => state.data?.languages ?? [],
    defaults: (state): Record<string, string> => state.data?.defaults ?? {},
  },
  actions: {
    /** 加载 catalog 并缓存；已加载时直接返回缓存，force 可强制刷新。 */
    async load(force = false): Promise<CatalogResponse | null> {
      if (this.data && !force) return this.data
      this.loading = true
      this.error = null
      try {
        this.data = await getCatalog()
        return this.data
      } catch (err) {
        this.error = err instanceof Error ? err.message : String(err)
        return null
      } finally {
        this.loading = false
      }
    },
  },
})