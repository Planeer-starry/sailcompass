import type { ComplianceRow } from '@/api/endpoints/tasks'

export function isPendingComplianceRisk(row: ComplianceRow): boolean {
  return (row.risk_level === '红' || row.risk_level === '黄') && row.action_status === '待处理'
}
