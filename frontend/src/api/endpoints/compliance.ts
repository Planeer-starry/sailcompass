import { patch, post } from '@/api/client'
import type { ComplianceRow } from '@/api/endpoints/tasks'

/** 合规处理状态（与后端 ALLOWED_COMPLIANCE_STATUS 一致）。 */
export type ComplianceStatus = '待处理' | '已整改' | '不适用' | '已确认'

export interface ComplianceUpdateResult {
  row: ComplianceRow
  pending_count: number
}

export interface ComplianceRecheckResult {
  rows: ComplianceRow[]
  /** 命中旧 row_key 而被保留处理状态的项。 */
  preserved: string[]
}

/** PATCH /api/v1/tasks/{id}/compliance/{rowKey} → 落库更新行并回填红黄待处理数。 */
export function updateComplianceStatus(
  id: string,
  rowKey: string,
  status: ComplianceStatus,
): Promise<ComplianceUpdateResult> {
  return patch<ComplianceUpdateResult>(
    `/api/v1/tasks/${encodeURIComponent(id)}/compliance/${encodeURIComponent(rowKey)}`,
    { status },
  )
}

/** POST /api/v1/tasks/{id}/compliance/recheck → 重跑合规体检，按 row_key 保留旧处理状态。 */
export function recheckCompliance(id: string): Promise<ComplianceRecheckResult> {
  return post<ComplianceRecheckResult>(
    `/api/v1/tasks/${encodeURIComponent(id)}/compliance/recheck`,
    {},
  )
}