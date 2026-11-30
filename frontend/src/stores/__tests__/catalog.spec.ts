import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useCatalogStore } from '@/stores/catalog'
import { getCatalog, type CatalogResponse } from '@/api/endpoints/catalog'

vi.mock('@/api/endpoints/catalog', () => ({
  getCatalog: vi.fn(),
}))

const getCatalogMock = vi.mocked(getCatalog)

const sampleCatalog: CatalogResponse = {
  version: '0.1.0',
  categories: ['家居', '户外'],
  platforms: [{ group: '电商', items: ['Amazon', 'eBay'] }],
  markets: [{ group: '北美', items: ['US', 'CA'] }],
  languages: [{ value: 'English', zh: '英语' }],
  defaults: { US: 'English' },
}

describe('catalog store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    getCatalogMock.mockReset()
  })

  it('load 调用 getCatalog 并填充 getters', async () => {
    getCatalogMock.mockResolvedValue(sampleCatalog)
    const store = useCatalogStore()

    expect(store.data).toBeNull()

    const result = await store.load()

    expect(getCatalogMock).toHaveBeenCalledTimes(1)
    expect(result).toEqual(sampleCatalog)
    expect(store.categories).toEqual(['家居', '户外'])
    expect(store.platforms).toEqual([{ group: '电商', items: ['Amazon', 'eBay'] }])
    expect(store.markets).toEqual([{ group: '北美', items: ['US', 'CA'] }])
    expect(store.languages).toEqual([{ value: 'English', zh: '英语' }])
    expect(store.defaults).toEqual({ US: 'English' })
    expect(store.loading).toBe(false)
    expect(store.error).toBeNull()
  })

  it('已缓存时二次 load 不再请求', async () => {
    getCatalogMock.mockResolvedValue(sampleCatalog)
    const store = useCatalogStore()

    await store.load()
    await store.load()

    expect(getCatalogMock).toHaveBeenCalledTimes(1)
  })

  it('force 可强制刷新并重新请求', async () => {
    getCatalogMock.mockResolvedValue(sampleCatalog)
    const store = useCatalogStore()

    await store.load()
    await store.load(true)

    expect(getCatalogMock).toHaveBeenCalledTimes(2)
  })

  it('请求失败时记录 error 并返回 null', async () => {
    getCatalogMock.mockRejectedValue(new Error('网络错误'))
    const store = useCatalogStore()

    const result = await store.load()

    expect(result).toBeNull()
    expect(store.error).toBe('网络错误')
    expect(store.data).toBeNull()
    expect(store.loading).toBe(false)
  })
})