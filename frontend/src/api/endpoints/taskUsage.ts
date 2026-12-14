import { get } from '@/api/client'
import type { TaskSection } from './tasks'

export interface CostAmount {
  currency: string
  amount_micros: number
}

export interface UsageTotals {
  calls: number
  input_tokens: number | null
  output_tokens: number | null
  unpriced_calls: number
  costs: CostAmount[]
}

export interface TaskUsage {
  demo: boolean
  totals: UsageTotals
  breakdown: (UsageTotals & { section: TaskSection | 'opportunity_score' | null })[]
}

export function getTaskUsage(id: string, signal: AbortSignal): Promise<TaskUsage> {
  return get(`/api/v1/tasks/${encodeURIComponent(id)}/usage`, { signal })
}
