import { ApiError, post, requestBlob } from '@/api/client'
import { readSse } from '@/api/sse'
import type { ExportFormat } from './export'

export const BRAND_PLAN_LIMIT = 16_000

export interface BrandBrief {
  product: string
  brand: string
  market: string
  channel: string
  goal: 'launch' | 'awareness' | 'conversion' | 'retention'
  days: 7 | 30 | 90
  notes: string
}

export interface BrandPlanRequest {
  brief: BrandBrief
  revision?: { instruction: string; previous_plan: string }
}

export interface BrandPlan {
  plan_markdown: string
  demo: boolean
}

export function exportBrandPlan(
  plan: BrandPlan,
  product: string,
  format: Exclude<ExportFormat, 'md'>,
  signal: AbortSignal,
) {
  return requestBlob('/api/v1/agents/brand-operations/export', {
    method: 'POST',
    body: { ...plan, format, product },
    signal,
  })
}

function readPlan(value: unknown): BrandPlan {
  const result = value as Partial<BrandPlan> | undefined
  if (typeof result?.plan_markdown !== 'string' || !result.plan_markdown.trim()
    || result.plan_markdown.length > BRAND_PLAN_LIMIT || typeof result.demo !== 'boolean') {
    throw new Error('Invalid brand plan')
  }
  return { plan_markdown: result.plan_markdown, demo: result.demo }
}

export async function generateBrandPlan(
  body: BrandPlanRequest, signal: AbortSignal, onPreview: (text: string) => void,
): Promise<BrandPlan> {
  const response = await post<BrandPlan | ReadableStream<Uint8Array>>('/api/v1/agents/brand-operations/plan', body, {
    signal, headers: { Accept: 'text/event-stream, application/json' },
  })
  if (!response || typeof response !== 'object' || !('getReader' in response)) return readPlan(response)
  let result: BrandPlan | undefined
  let text = ''
  await readSse(response, (event, data) => {
    if (signal.aborted) return false
    if (event === 'done') {
      result = readPlan(data)
      return false
    }
    if (event === 'error') {
      const error = (data as { error?: { code?: string; message?: string } } | null)?.error
      throw new ApiError(error?.code || 'BRAND_PLAN_FAILED', error?.message || '方案生成中断。', undefined, 0)
    }
    if (event === 'plan_delta' && data && typeof data === 'object' && 'text' in data && typeof data.text === 'string') {
      text += data.text
      if (text.length > BRAND_PLAN_LIMIT) throw new Error('Preview too long')
      onPreview(text)
    }
  })
  if (!result) throw new Error('Incomplete brand plan')
  return result
}
