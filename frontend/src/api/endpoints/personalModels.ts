import { del, get, post, request } from '@/api/client'
import type { AccountAI, AICapability } from './account'

export interface PersonalModel {
  base_url: string
  model: string
  configured: boolean
}

export interface PersonalModelsResponse {
  providers: Record<AICapability, PersonalModel>
  ai: AccountAI
  effective_ai?: AccountAI
}

export interface PersonalModelInput {
  base_url: string
  model: string
  api_key?: string
}

const path = '/api/v1/account/models'

export function getPersonalModels(signal: AbortSignal): Promise<PersonalModelsResponse> {
  return get(path, { signal })
}

export function savePersonalModel(kind: AICapability, body: PersonalModelInput, signal: AbortSignal): Promise<PersonalModelsResponse> {
  return request(`${path}/${kind}`, { method: 'PUT', body, signal })
}

export function deletePersonalModel(kind: AICapability, signal: AbortSignal): Promise<PersonalModelsResponse> {
  return del(`${path}/${kind}`, { signal })
}

export function testPersonalModel(kind: AICapability, signal: AbortSignal): Promise<{ ok: boolean; latency_ms?: number }> {
  return post(`${path}/${kind}/test`, undefined, { signal })
}
