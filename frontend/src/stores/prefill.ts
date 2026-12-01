import { defineStore } from 'pinia'
import type { TaskInfo } from '@/api/endpoints/tasks'

interface PrefillState {
  info: TaskInfo | null
  comparisonDraft: TaskInfo | null
}

/**
 * Ask → Workbench 的一次性预填载体（用 store 而非 sessionStorage）：
 * Ask 解析出 generate 意图后 set，Workbench 消费后 clear。
 */
export const usePrefillStore = defineStore('prefill', {
  state: (): PrefillState => ({ info: null, comparisonDraft: null }),
  getters: {
    active: (state): boolean => state.info !== null,
  },
  actions: {
    set(info: TaskInfo): void {
      this.info = { ...info }
    },
    get(): TaskInfo | null {
      return this.info
    },
    clear(): void {
      this.info = null
    },
  },
})
