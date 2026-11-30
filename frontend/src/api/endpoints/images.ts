import { request } from '@/api/client'

/** 识图结果：uncertain 为模型不确定字段，demo 标记示例数据。 */
export interface AnalyzeResult {
  product: string
  category: string
  selling_points: string[]
  params: Record<string, string>
  uncertain: string[]
  demo: boolean
}

/** POST /api/v1/images/analyze（multipart file）→ 从产品图识别资料。 */
export function analyzeImage(file: File, signal?: AbortSignal): Promise<AnalyzeResult> {
  const form = new FormData()
  form.append('file', file)
  return request<AnalyzeResult>('/api/v1/images/analyze', {
    method: 'POST',
    body: form,
    signal,
  })
}