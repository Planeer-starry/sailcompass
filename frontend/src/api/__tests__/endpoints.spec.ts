import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { createTask, getTask, listTasks, retryTask } from '@/api/endpoints/tasks'
import { updateComplianceStatus } from '@/api/endpoints/compliance'
import { exportTask } from '@/api/endpoints/export'
import { parseIntent } from '@/api/endpoints/intent'
import { analyzeImage } from '@/api/endpoints/images'

interface MockOptions {
  status?: number
  statusText?: string
  text?: string
  blob?: Blob
  headers?: Record<string, string>
}

function mockResponse(options: MockOptions = {}): Response {
  const status = options.status ?? 200
  const headers = options.headers ?? {}
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: options.statusText ?? '',
    headers: { get: (name: string) => headers[name.toLowerCase()] ?? null },
    text: async () => options.text ?? '',
    blob: async () => options.blob ?? new Blob([options.text ?? '']),
    body: null,
  } as unknown as Response
}

function jsonResponse(body: unknown, status = 200): Response {
  return mockResponse({
    status,
    text: JSON.stringify(body),
    headers: { 'content-type': 'application/json' },
  })
}

function callOf(fetchMock: ReturnType<typeof vi.fn>, index = 0): { url: string; init: RequestInit } {
  const [url, init] = fetchMock.mock.calls[index] as [string, RequestInit]
  return { url, init }
}

describe('api endpoints', () => {
  beforeEach(() => {
    sessionStorage.clear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('createTask 以 POST 提交资料到 /api/v1/tasks', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ task: { id: 't1' } }))
    vi.stubGlobal('fetch', fetchMock)

    const res = await createTask({ product: '保温杯' })

    expect(res.task.id).toBe('t1')
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify({ product: '保温杯' }))
  })

  it('getTask 以 GET 请求任务详情并透传 signal', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ task: { id: 't2' } }))
    vi.stubGlobal('fetch', fetchMock)
    const controller = new AbortController()

    await getTask('t2', controller.signal)

    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks/t2')
    expect(init.method).toBe('GET')
    expect(init.signal).toBe(controller.signal)
  })

  it('listTasks 带 limit 查询参数', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ tasks: [] }))
    vi.stubGlobal('fetch', fetchMock)

    await listTasks(5)

    expect(callOf(fetchMock).url).toBe('/api/v1/tasks?limit=5')
  })

  it('retryTask 以 POST 提交 from_stage（缺省空对象）', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ task: { id: 't3' } }))
    vi.stubGlobal('fetch', fetchMock)

    await retryTask('t3', 'listing')
    await retryTask('t3')

    const first = callOf(fetchMock, 0)
    const second = callOf(fetchMock, 1)
    expect(first.url).toBe('/api/v1/tasks/t3/retry')
    expect(first.init.method).toBe('POST')
    expect(first.init.body).toBe(JSON.stringify({ from_stage: 'listing' }))
    expect(second.init.body).toBe(JSON.stringify({}))
  })

  it('updateComplianceStatus 以 PATCH 编码 rowKey 并提交 status', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(jsonResponse({ row: { row_key: 'a/b' }, pending_count: 1 }))
    vi.stubGlobal('fetch', fetchMock)

    const res = await updateComplianceStatus('t4', 'a/b', '已整改')

    expect(res.pending_count).toBe(1)
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks/t4/compliance/a%2Fb')
    expect(init.method).toBe('PATCH')
    expect(init.body).toBe(JSON.stringify({ status: '已整改' }))
  })

  it('exportTask 返回 blob 并解析 RFC5987 文件名', async () => {
    const filename = '出海罗盘报告_保温杯_20260101.docx'
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({
        blob: new Blob(['report']),
        headers: {
          'content-disposition': "attachment; filename*=UTF-8''" + encodeURIComponent(filename),
        },
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const result = await exportTask('t5', { format: 'docx', sections: ['insight'] })

    expect(result.filename).toBe(filename)
    expect(result.blob).toBeInstanceOf(Blob)
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks/t5/export')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(
      JSON.stringify({ format: 'docx', sections: ['insight'], contents: {} }),
    )
  })

  it('exportTask 无 Content-Disposition 时回退默认文件名', async () => {
    const fetchMock = vi.fn().mockResolvedValue(mockResponse({ blob: new Blob(['x']) }))
    vi.stubGlobal('fetch', fetchMock)

    const result = await exportTask('t6', { format: 'md' })

    expect(result.filename).toBe('出海罗盘报告')
  })

  it('exportTask 兼容普通 filename 参数', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({
        blob: new Blob(['x']),
        headers: { 'content-disposition': 'attachment; filename="report.md"' },
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const result = await exportTask('t6', { format: 'md' })

    expect(result.filename).toBe('report.md')
  })

  it('exportTask 遇 422 解析 {error} 并抛出归一化 ApiError', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(
        { error: { code: 'COMPLIANCE_PENDING', message: '还有 2 项红黄风险待处理', details: { pending: 2 } } },
        422,
      ),
    )
    vi.stubGlobal('fetch', fetchMock)

    const error = (await exportTask('t7', { format: 'pdf' }).catch((e) => e)) as ApiError

    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe('COMPLIANCE_PENDING')
    expect(error.message).toBe('还有 2 项红黄风险待处理')
    expect(error.status).toBe(422)
  })

  it('parseIntent 以 POST 提交 text', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ intent: 'generate', product: '杯子' }))
    vi.stubGlobal('fetch', fetchMock)

    const res = await parseIntent('帮我生成一个杯子的文案')

    expect(res.intent).toBe('generate')
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/intent/parse')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify({ text: '帮我生成一个杯子的文案' }))
  })

  it('analyzeImage 以 multipart FormData 上传文件', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ product: '杯子', demo: true }))
    vi.stubGlobal('fetch', fetchMock)
    const file = new File(['data'], 'cup.png', { type: 'image/png' })

    const res = await analyzeImage(file)

    expect(res.product).toBe('杯子')
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/images/analyze')
    expect(init.method).toBe('POST')
    expect(init.body).toBeInstanceOf(FormData)
    expect((init.body as FormData).get('file')).toBe(file)
  })
})