import { get, post } from '@/api/client'

export type ProviderKey = 'text' | 'vision' | 'image'

/** 服务端 provider 概览：只暴露主机名，不返回密钥。 */
export interface ProviderInfo {
  base_url_host: string
  model: string
  configured: boolean
}

export interface SettingsResponse {
  managed: boolean
  providers: Record<ProviderKey, ProviderInfo>
}

export interface TestSettingsResult {
  ok: boolean
  latency_ms?: number
  error?: string
}

/** GET /api/v1/settings → 服务端模型配置概览；managed=true 时前端只读。 */
export function getSettings(): Promise<SettingsResponse> {
  return get<SettingsResponse>('/api/v1/settings')
}

/** POST /api/v1/settings/test → 用表单值测连通，失败原因明文返回（HTTP 200）。 */
export function testSettings(
  baseUrl: string,
  apiKey: string,
  model: string,
): Promise<TestSettingsResult> {
  return post<TestSettingsResult>('/api/v1/settings/test', {
    base_url: baseUrl,
    api_key: apiKey,
    model,
  })
}