// 统一 API 客户端：错误归一（ApiError）、请求中断（AbortController）、
// X-Request-ID 追踪头、可选 X-App-Key（读取 sessionStorage）。

export const APP_KEY_STORAGE_KEY = 'sailcompass_app_key'
export const SESSION_EXPIRED_EVENT = 'sailcompass:session-expired'

/** 归一化后的 API 错误，供上层按 code/status 分支处理。 */
export class ApiError extends Error {
  code: string
  details?: unknown
  status: number

  constructor(code: string, message: string, details: unknown, status: number) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.details = details
    this.status = status
  }
}

export interface RequestOptions {
  method?: string
  body?: unknown
  signal?: AbortSignal
  headers?: Record<string, string>
}

export function newRequestId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  // 回退：非安全上下文中 randomUUID 不可用时生成 v4 形态的随机 id。
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (ch) => {
    const r = (Math.random() * 16) | 0
    const v = ch === 'x' ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

function readAppKey(): string | null {
  try {
    return sessionStorage.getItem(APP_KEY_STORAGE_KEY)
  } catch {
    return null
  }
}

function buildBody(body: unknown, headers: Record<string, string>): BodyInit | undefined {
  if (body === undefined || body === null) return undefined
  if (
    typeof body === 'string' ||
    body instanceof FormData ||
    body instanceof Blob ||
    body instanceof URLSearchParams
  ) {
    return body
  }
  if (!headers['Content-Type']) headers['Content-Type'] = 'application/json'
  return JSON.stringify(body)
}

async function parseError(response: Response): Promise<ApiError> {
  const status = response.status
  const fallback = `请求失败（HTTP ${status}）`
  try {
    const text = await response.text()
    if (text) {
      const data = JSON.parse(text) as { error?: { code?: unknown; message?: unknown; details?: unknown } }
      const err = data?.error
      if (err && typeof err === 'object' && typeof err.code === 'string') {
        const message = typeof err.message === 'string' && err.message ? err.message : fallback
        if (status === 401 && err.code === 'SESSION_EXPIRED' && typeof window !== 'undefined') {
          window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
        }
        return new ApiError(err.code, message, err.details, status)
      }
    }
  } catch {
    // 响应体不是可解析的 JSON 错误结构，走兜底分支。
  }
  return new ApiError(`HTTP_${status}`, response.statusText || fallback, undefined, status)
}

/** 通用请求方法。非 2xx 一律抛 ApiError；SSE 响应直接返回可读流。 */
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, signal, headers = {} } = options

  const finalHeaders: Record<string, string> = {
    Accept: 'application/json',
    'X-Request-ID': newRequestId(),
    ...headers,
  }
  const appKey = readAppKey()
  if (appKey) finalHeaders['X-App-Key'] = appKey

  const payload = buildBody(body, finalHeaders)

  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers: finalHeaders,
      body: payload,
      signal,
    })
  } catch (err) {
    if ((err as { name?: string })?.name === 'AbortError') throw err
    const message = err instanceof Error ? err.message : '网络请求失败'
    throw new ApiError('NETWORK_ERROR', message, undefined, 0)
  }

  if (!response.ok) {
    throw await parseError(response)
  }

  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('text/event-stream')) {
    return response.body as unknown as T
  }

  const text = await response.text()
  if (!text) return undefined as T
  return JSON.parse(text) as T
}

export function get<T>(path: string, options: Omit<RequestOptions, 'method' | 'body'> = {}): Promise<T> {
  return request<T>(path, { ...options, method: 'GET' })
}

export function post<T>(path: string, body?: unknown, options: Omit<RequestOptions, 'method' | 'body'> = {}): Promise<T> {
  return request<T>(path, { ...options, method: 'POST', body })
}

export function patch<T>(path: string, body?: unknown, options: Omit<RequestOptions, 'method' | 'body'> = {}): Promise<T> {
  return request<T>(path, { ...options, method: 'PATCH', body })
}

export function del<T>(path: string, options: Omit<RequestOptions, 'method' | 'body'> = {}): Promise<T> {
  return request<T>(path, { ...options, method: 'DELETE' })
}

/** 创建 AbortController，供调用方在组件卸载/切换时取消请求。 */
export function newAbort(): AbortController {
  return new AbortController()
}
export interface BlobResult {
  blob: Blob
  filename: string
}

const DEFAULT_DOWNLOAD_FILENAME = '出海罗盘报告'

/** 从 Content-Disposition 解析文件名（优先 RFC5987 `filename*=UTF-8''...`，兼容普通 filename）。 */
function parseDownloadFilename(header: string | null): string {
  if (!header) return DEFAULT_DOWNLOAD_FILENAME
  const encoded = header.match(/filename\*=UTF-8''([^;]+)/i)
  if (encoded) {
    const value = encoded[1].trim()
    try {
      return decodeURIComponent(value)
    } catch {
      return value
    }
  }
  const plain = header.match(/filename="?([^";]+)"?/i)
  if (plain) return plain[1].trim()
  return DEFAULT_DOWNLOAD_FILENAME
}

/** 二进制下载：返回文件 Blob 与解析出的文件名；非 2xx 仍按 `{error:{code,message}}` 归一为 ApiError。 */
export async function requestBlob(path: string, options: RequestOptions = {}): Promise<BlobResult> {
  const { method = 'GET', body, signal, headers = {} } = options

  const finalHeaders: Record<string, string> = {
    'X-Request-ID': newRequestId(),
    ...headers,
  }
  const appKey = readAppKey()
  if (appKey) finalHeaders['X-App-Key'] = appKey

  const payload = buildBody(body, finalHeaders)

  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers: finalHeaders,
      body: payload,
      signal,
    })
  } catch (err) {
    if ((err as { name?: string })?.name === 'AbortError') throw err
    const message = err instanceof Error ? err.message : '网络请求失败'
    throw new ApiError('NETWORK_ERROR', message, undefined, 0)
  }

  if (!response.ok) {
    throw await parseError(response)
  }

  const blob = await response.blob()
  return { blob, filename: parseDownloadFilename(response.headers.get('content-disposition')) }
}
