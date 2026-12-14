import { defineStore } from 'pinia'
import type { TaskInfo } from '@/api/endpoints/tasks'

interface PrefillState {
  info: TaskInfo | null
  autoSubmit: boolean
  comparisonDraft: TaskInfo | null
  comparisonCandidates: TaskInfo[]
}

/**
 * 报告工作台的一次性预填。问答明确请求生成时自动提交，选品只带入供审阅。
 */
export const usePrefillStore = defineStore('prefill', {
  state: (): PrefillState => ({ info: null, autoSubmit: true, comparisonDraft: null, comparisonCandidates: [] }),
  getters: {
    active: (state): boolean => state.info !== null,
  },
  actions: {
    set(info: TaskInfo, autoSubmit = true): void {
      this.autoSubmit = autoSubmit
      this.info = { ...info }
    },
    get(): TaskInfo | null {
      return this.info
    },
    clear(): void {
      this.info = null
      this.autoSubmit = true
    },
  },
})
