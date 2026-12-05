import { post } from '@/api/client'

/** 一句话解析结果：字段为空表示未识别，inferred 标记按语义推断的可选字段。 */
export interface IntentResult {
  intent: string
  product: string
  category: string
  platform: string
  market: string
  languages: string[]
  selling_points: string
  params: string
  note: string
  inferred: string[]
}

/** POST /api/v1/intent/parse → 从一句话需求解析产品资料。 */
export function parseIntent(text: string, signal?: AbortSignal): Promise<IntentResult> {
  return post<IntentResult>('/api/v1/intent/parse', { text }, { signal })
}
