import { get } from '@/api/client'

export interface ModelStatus {
  configured: boolean
  model: string
  provider: string
}

export interface HealthMode {
  demo: boolean
  source: string
}

export interface HealthResponse {
  ok: boolean
  version: string
  build: string
  git_sha: string
  mode: HealthMode
  models: {
    text: ModelStatus
    vision: ModelStatus
    image: ModelStatus
  }
}

/** GET /api/v1/health → 存活、版本、模式与模型配置状态。 */
export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return get<HealthResponse>('/api/v1/health', { signal })
}