import { patch } from '@/api/client'
import type { ComplianceRow } from '@/api/endpoints/tasks'

/** 合规处理状态（与后端 ALLOWED_COMPLIANCE_STATUS 一致）。 */
export type ComplianceStatus = '待处理' | '已整改' | '不适用' | '已确认'

export interface ComplianceUpdateResult {
  row: ComplianceRow
  pending_count: number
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