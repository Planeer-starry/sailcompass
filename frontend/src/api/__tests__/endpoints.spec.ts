import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { createTask, getTask, listTasks, retryTask } from '@/api/endpoints/tasks'
import { updateComplianceStatus, recheckCompliance } from '@/api/endpoints/compliance'
import {
  deleteRevisions,
  getRevisions,
  patchSection,
  qualityRecheck,
  restoreVersion,
} from '@/api/endpoints/sections'
import { chat } from '@/api/endpoints/chat'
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

  it('patchSection 以 PATCH 提交 instruction 到 sections/{section}', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ section: 'insight', content: '新版内容', quality: '质检', revision: 3 }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const res = await patchSection('t8', 'insight', { instruction: '更专业一些' })

    expect(res.content).toBe('新版内容')
    expect(res.quality).toBe('质检')
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks/t8/sections/insight')
    expect(init.method).toBe('PATCH')
    expect(init.body).toBe(JSON.stringify({ instruction: '更专业一些' }))
  })

  it('patchSection 仅传 content 时直接替换段内容', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ section: 'listing', content: 'x' }))
    vi.stubGlobal('fetch', fetchMock)

    await patchSection('t8', 'listing', { content: 'x' })

    expect(callOf(fetchMock).init.body).toBe(JSON.stringify({ content: 'x' }))
  })

  it('patchSection 遇 409 归一为 REVISION_LIMIT ApiError', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(
        { error: { code: 'REVISION_LIMIT', message: '这一段已达到 20 个版本，请先删除历史存档再改写' } },
        409,
      ),
    )
    vi.stubGlobal('fetch', fetchMock)

    const error = (await patchSection('t9', 'quality', { instruction: '再改' }).catch(
      (e) => e,
    )) as ApiError

    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe('REVISION_LIMIT')
    expect(error.status).toBe(409)
  })

  it('getRevisions 以 GET 请求某段版本列表', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ current: 'a', current_time: 1, current_version: 2, history: [], limit: 20 }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const res = await getRevisions('t10', 'insight')

    expect(res.limit).toBe(20)
    expect(res.current_version).toBe(2)
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks/t10/sections/insight/revisions')
    expect(init.method).toBe('GET')
  })

  it('restoreVersion 以 POST 回退到指定版本', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(jsonResponse({ section: 'insight', content: '旧版' }))
    vi.stubGlobal('fetch', fetchMock)

    const res = await restoreVersion('t11', 'insight', 2)

    expect(res.content).toBe('旧版')
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks/t11/sections/insight/revisions/2/restore')
    expect(init.method).toBe('POST')
  })

  it('deleteRevisions 以 DELETE 携带 versions 请求体', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ removed: 2, history: [] }))
    vi.stubGlobal('fetch', fetchMock)

    const res = await deleteRevisions('t12', 'listing', [1, 2])

    expect(res.removed).toBe(2)
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks/t12/sections/listing/revisions')
    expect(init.method).toBe('DELETE')
    expect(init.body).toBe(JSON.stringify({ versions: [1, 2] }))
  })

  it('qualityRecheck 以 POST 重算第 4 段质检', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ quality: '新质检', revision: 4 }))
    vi.stubGlobal('fetch', fetchMock)

    const res = await qualityRecheck('t13')

    expect(res.quality).toBe('新质检')
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks/t13/quality/recheck')
    expect(init.method).toBe('POST')
  })

  it('chat 以 POST 携带 section 与 question', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ answer: '因为……', demo: true }))
    vi.stubGlobal('fetch', fetchMock)

    const res = await chat('t14', 'listing', '为什么这么写标题？')

    expect(res.answer).toBe('因为……')
    expect(res.demo).toBe(true)
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks/t14/chat')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify({ section: 'listing', question: '为什么这么写标题？' }))
  })

  it('chat 遇 400 透出 VALIDATION_ERROR', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ error: { code: 'VALIDATION_ERROR', message: '问题不能为空' } }, 400),
    )
    vi.stubGlobal('fetch', fetchMock)

    const error = (await chat('t15', 'insight', '').catch((e) => e)) as ApiError

    expect(error.code).toBe('VALIDATION_ERROR')
    expect(error.status).toBe(400)
  })

  it('recheckCompliance 以 POST 重跑合规体检', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ rows: [{ row_key: 'a' }], preserved: ['a'] }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const res = await recheckCompliance('t16')

    expect(res.rows).toHaveLength(1)
    expect(res.preserved).toEqual(['a'])
    const { url, init } = callOf(fetchMock)
    expect(url).toBe('/api/v1/tasks/t16/compliance/recheck')
    expect(init.method).toBe('POST')
  })
})