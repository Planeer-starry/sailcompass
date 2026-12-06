import { ApiError, post } from '@/api/client'
import { readSse } from '@/api/sse'

export interface AskMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface AskResult {
  answer: string
  demo?: boolean
}

interface AskOptions {
  signal: AbortSignal
  onPreview?: (preview: { text: string; demo: boolean }) => void
}

/** POST /api/v1/ask → 首页自由问答。 */
export async function ask(question: string, history: AskMessage[] = [], attachment?: string, options?: AskOptions): Promise<AskResult> {
  const response = await post<AskResult | ReadableStream<Uint8Array>>('/api/v1/ask', {
    question, history, ...(attachment ? { attachment_text: attachment } : {}),
  }, options && {
    signal: options.signal,
    headers: options.onPreview ? { Accept: 'text/event-stream, application/json' } : undefined,
  })
  if (!response || !('getReader' in response)) return response

  let result: AskResult | undefined
  let text = ''
  await readSse(response, (event, data) => {
    if (options?.signal.aborted) return false
    if (!data || typeof data !== 'object') return
    if (event === 'answer_delta' && 'text' in data && typeof data.text === 'string') {
      text += data.text
      options?.onPreview?.({ text, demo: 'demo' in data && data.demo === true })
    }
    if (event === 'done' && 'answer' in data && typeof data.answer === 'string') {
      result = { answer: data.answer, demo: 'demo' in data && data.demo === true }
      return false
    }
    if (event === 'error') {
      const error = (data as { error?: { code?: string; message?: string } }).error
      throw new ApiError(error?.code || 'LLM_UNAVAILABLE', error?.message || '小罗盘回复中断，请重试。', undefined, 0)
    }
  })
  if (!result) throw new Error('Incomplete answer')
  return result
}
