import { defineStore } from 'pinia'
import {
  getSettings as getSettingsApi,
  testSettings as testSettingsApi,
  type ProviderInfo,
  type ProviderKey,
  type SettingsResponse,
  type TestSettingsResult,
} from '@/api/endpoints/settings'

/** 演示模式强制走示例数据；正常模式使用设置里的真实模型。 */
export type SettingsMode = 'demo' | 'normal'

const MODE_STORAGE_KEY = 'sailcompass_settings_mode'
const KEYS_STORAGE_KEY = 'sailcompass_provider_api_keys'

function emptyProvider(): ProviderInfo {
  return { base_url_host: '', model: '', configured: false }
}

function emptyProviders(): Record<ProviderKey, ProviderInfo> {
  return { text: emptyProvider(), vision: emptyProvider(), image: emptyProvider() }
}

function emptyKeys(): Record<ProviderKey, string> {
  return { text: '', vision: '', image: '' }
}

function readMode(): SettingsMode {
  try {
    return sessionStorage.getItem(MODE_STORAGE_KEY) === 'normal' ? 'normal' : 'demo'
  } catch {
    return 'demo'
  }
}

function readKeys(): Record<ProviderKey, string> {
  try {
    const raw = sessionStorage.getItem(KEYS_STORAGE_KEY)
    if (!raw) return emptyKeys()
    const parsed = JSON.parse(raw) as Partial<Record<ProviderKey, string>>
    const keys = emptyKeys()
    for (const key of ['text', 'vision', 'image'] as ProviderKey[]) {
      if (typeof parsed[key] === 'string') keys[key] = parsed[key]
    }
    return keys
  } catch {
    return emptyKeys()
  }
}

function writeStorage(key: string, value: string): void {
  try {
    sessionStorage.setItem(key, value)
    // 仅本地保存：浏览器不可用时静默降级为内存态。
  } catch {
    // 忽略存储异常，配置仍在当前会话的 store 中可用。
  }
}

interface SettingsState {
  managed: boolean
  providers: Record<ProviderKey, ProviderInfo>
  mode: SettingsMode
  apiKeys: Record<ProviderKey, string>
  loaded: boolean
  loading: boolean
  error: string | null
}

/**
 * 服务端模型配置 store：managed=true 时整页只读；
 * providers 由 GET /api/v1/settings 填充，密钥只存浏览器 sessionStorage。
 */
export const useSettingsStore = defineStore('settings', {
  state: (): SettingsState => ({
    managed: false,
    providers: emptyProviders(),
    mode: readMode(),
    apiKeys: readKeys(),
    loaded: false,
    loading: false,
    error: null,
  }),
  getters: {
    isReadOnly: (state): boolean => state.managed,
    isDemoMode: (state): boolean => state.mode === 'demo',
  },
  actions: {
    /** 读取服务端配置；已加载且非 force 时返回缓存。 */
    async load(force = false): Promise<SettingsResponse | null> {
      if (this.loaded && !force) return { managed: this.managed, providers: this.providers }
      this.loading = true
      this.error = null
      try {
        const data = await getSettingsApi()
        this.managed = data.managed
        this.providers = {
          text: { ...emptyProvider(), ...data.providers?.text },
          vision: { ...emptyProvider(), ...data.providers?.vision },
          image: { ...emptyProvider(), ...data.providers?.image },
        }
        this.loaded = true
        return data
      } catch (err) {
        this.error = err instanceof Error ? err.message : String(err)
        return null
      } finally {
        this.loading = false
      }
    },
    /** 用表单值测连通；网络/HTTP 异常也归一为 ok=false，供失败态直接展示。 */
    async test(baseUrl: string, apiKey: string, model: string): Promise<TestSettingsResult> {
      try {
        return await testSettingsApi(baseUrl, apiKey, model)
      } catch (err) {
        return { ok: false, error: err instanceof Error ? err.message : String(err) }
      }
    },
    /** 切换演示/正常模式；刷新页面后由 /api/v1/health 生效。 */
    setMode(mode: SettingsMode): void {
      this.mode = mode
      writeStorage(MODE_STORAGE_KEY, mode)
    },
    setApiKey(provider: ProviderKey, key: string): void {
      this.apiKeys[provider] = key
      writeStorage(KEYS_STORAGE_KEY, JSON.stringify(this.apiKeys))
    },
  },
})