import { post } from '@/api/client'

export interface AskMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface AskResult {
  answer: string
  demo?: boolean
}

/**
 * POST /api/ask → 首页自由问答。
 * 走旧路径：后端未提供 /api/v1/ask 等价端点（M6 再 v1 化）。
 */
export function ask(question: string, history: AskMessage[] = []): Promise<AskResult> {
  return post<AskResult>('/api/ask', { question, history })
}