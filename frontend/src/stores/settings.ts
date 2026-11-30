import { defineStore } from 'pinia'

export interface ProviderConfig {
  baseUrl: string
  apiKey: string
  textModel: string
  visionModel: string
  imageModel: string
}

interface SettingsState {
  managed: boolean
  providers: Record<string, ProviderConfig>
}

/**
 * provider 配置 store。M2 仅托管只读骨架，数据留空；
 * 托管（managed=true）时写入方法拒绝修改，M5 接 /api/v1/settings。
 */
export const useSettingsStore = defineStore('settings', {
  state: (): SettingsState => ({
    managed: false,
    providers: {},
  }),
  getters: {
    isReadOnly: (state): boolean => state.managed,
  },
  actions: {
    setManaged(value: boolean) {
      this.managed = value
    },
    /** 写入单个 provider 配置；托管模式下拒绝并提示。 */
    setProvider(name: string, config: ProviderConfig) {
      if (this.managed) {
        throw new Error('托管模式下配置为只读，无法修改')
      }
      this.providers[name] = config
    },
    /** 整体替换 providers；托管模式下忽略写入。 */
    setProviders(providers: Record<string, ProviderConfig>) {
      if (this.managed) return
      this.providers = { ...providers }
    },
  },
})