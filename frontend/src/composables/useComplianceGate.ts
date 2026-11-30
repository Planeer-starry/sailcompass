import { computed, type ComputedRef } from 'vue'

/** 门槛所需的最小数据源：Pinia store 的 pendingCount getter 即满足。 */
export interface PendingSource {
  pendingCount: number
}

export interface ComplianceGate {
  pending: ComputedRef<number>
  canExport: ComputedRef<boolean>
  reason: ComputedRef<string>
}

/** 红黄风险未归零时禁止导出，并提供与按钮同屏显示的原因文案。 */
export function useComplianceGate(source: PendingSource): ComplianceGate {
  const pending = computed(() => source.pendingCount)
  const canExport = computed(() => pending.value === 0)
  const reason = computed(() => (pending.value > 0 ? `还有 ${pending.value} 项红黄风险待处理` : ''))
  return { pending, canExport, reason }
}