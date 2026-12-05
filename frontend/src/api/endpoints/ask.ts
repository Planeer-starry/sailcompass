import { post } from '@/api/client'

export interface AskMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface AskResult {
  answer: string
  demo?: boolean
}

/** POST /api/v1/ask → 首页自由问答。 */
export function ask(question: string, history: AskMessage[] = [], attachment?: string): Promise<AskResult> {
  return post<AskResult>('/api/v1/ask', { question, history, ...(attachment ? { attachment_text: attachment } : {}) })
}
