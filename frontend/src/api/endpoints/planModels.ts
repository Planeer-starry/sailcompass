import { get, patch } from '@/api/client'
import type { AICapability } from '@/api/endpoints/account'

export interface PlanModel {
  id: string
  label: string
  provider_label?: string
}

export type PlanModelSelections = Record<AICapability, string | null>

export interface PlanModelCatalog {
  can_select: boolean
  options: Record<AICapability, PlanModel[]>
  selections: PlanModelSelections
}

const path = '/api/v1/plans/ai-models'

export function getPlanModels(signal: AbortSignal) {
  return get<PlanModelCatalog>(path, { signal })
}

export function savePlanModels(selections: PlanModelSelections, signal: AbortSignal) {
  return patch<{ selections: PlanModelSelections }>(path, { selections }, { signal })
}
