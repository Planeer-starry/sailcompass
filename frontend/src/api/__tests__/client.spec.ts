import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, del, get, newAbort, patch, post, request } from '@/api/client'

interface MockResponseOptions {
  status?: number
  statusText?: string
  body?: string
  contentType?: string
}

function mockResponse(options: MockResponseOptions = {}): Response {
  const status = options.status ?? 200
  const bodyText = options.body ?? ''
  const contentType = options.contentType ?? 'application/json'
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: options.statusText ?? '',
    headers: {
      get: (name: string) => (name.toLowerCase() === 'content-type' ? contentType : null),
    },
    text: async () => bodyText,
    body: null,
  } as unknown as Response
}

function headersOf(fetchMock: ReturnType<typeof vi.fn>): Record<string, string> {
  const init = fetchMock.mock.calls[0][1] as RequestInit
  return init.headers as Record<string, string>
}

describe('api client', () => {
  beforeEach(() => {
    sessionStorage.clear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('注入 X-Request-ID 并解析 JSON 响应', async () => {
    const fetchMock = vi.fn().mockResolvedValue(mockResponse({ body: JSON.stringify({ ok: true }) }))
    vi.stubGlobal('fetch', fetchMock)

    const data = await get<{ ok: boolean }>('/api/v1/health')

    expect(data).toEqual({ ok: true })
    const init = fetchMock.mock.calls[0][1] as RequestInit
    expect(init.method).toBe('GET')
    expect(headersOf(fetchMock)['X-Request-ID']).toBeTruthy()
  })

  it('sessionStorage 有 app key 时注入 X-App-Key', async () => {
    sessionStorage.setItem('sailcompass_app_key', 'secret-key')
    const fetchMock = vi.fn().mockResolvedValue(mockResponse({ body: '{}' }))
    vi.stubGlobal('fetch', fetchMock)

    await get('/api/v1/health')

    expect(headersOf(fetchMock)['X-App-Key']).toBe('secret-key')
  })

  it('无 app key 时不注入 X-App-Key', async () => {
    const fetchMock = vi.fn().mockResolvedValue(mockResponse({ body: '{}' }))
    vi.stubGlobal('fetch', fetchMock)

    await get('/api/v1/health')

    expect(headersOf(fetchMock)['X-App-Key']).toBeUndefined()
  })

  it('非 2xx 且带 error 结构时抛归一化 ApiError', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({
        status: 400,
        body: JSON.stringify({ error: { code: 'BAD_REQUEST', message: '参数错误', details: { field: 'x' } } }),
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await expect(get('/api/v1/health')).rejects.toMatchObject({
      name: 'ApiError',
      code: 'BAD_REQUEST',
      message: '参数错误',
      details: { field: 'x' },
      status: 400,
    })
  })

  it('非 2xx 且无法解析错误结构时回退 HTTP_<status>', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({ status: 502, statusText: 'Bad Gateway', body: 'boom', contentType: 'text/plain' }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const error = (await get('/api/v1/catalog').catch((e) => e)) as ApiError

    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe('HTTP_502')
    expect(error.status).toBe(502)
  })

  it('post 序列化 body 并设置 Content-Type', async () => {
    const fetchMock = vi.fn().mockResolvedValue(mockResponse({ body: '{}' }))
    vi.stubGlobal('fetch', fetchMock)

    await post('/api/v1/echo', { a: 1 })

    const init = fetchMock.mock.calls[0][1] as RequestInit
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify({ a: 1 }))
    expect(headersOf(fetchMock)['Content-Type']).toBe('application/json')
  })

  it('patch/del 使用对应 HTTP 方法', async () => {
    const fetchMock = vi.fn().mockResolvedValue(mockResponse({ body: '{}' }))
    vi.stubGlobal('fetch', fetchMock)

    await patch('/api/v1/x', { a: 2 })
    await del('/api/v1/x')

    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe('PATCH')
    expect((fetchMock.mock.calls[1][1] as RequestInit).method).toBe('DELETE')
  })

  it('newAbort 返回的 signal 被传递给 fetch，中断错误原样抛出', async () => {
    const abortError = Object.assign(new Error('aborted'), { name: 'AbortError' })
    const fetchMock = vi.fn().mockRejectedValue(abortError)
    vi.stubGlobal('fetch', fetchMock)

    const controller = newAbort()
    await expect(request('/api/v1/x', { signal: controller.signal })).rejects.toMatchObject({
      name: 'AbortError',
    })
    expect((fetchMock.mock.calls[0][1] as RequestInit).signal).toBe(controller.signal)
  })
})