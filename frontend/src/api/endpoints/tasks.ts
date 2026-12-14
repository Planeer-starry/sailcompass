import { del, get, post } from '@/api/client'

/** 任务资料 7 字段（产品名/卖点/参数/类目/平台/市场/语言）。 */
export interface TaskInfo {
  product: string
  selling_points: string
  params: string
  category: string
  platform: string
  market: string
  languages: string[]
}

/** 合规行：六列对外键 + 稳定 row_key（由后端按 item|basis 计算）。 */
export interface ComplianceRow {
  item: string
  risk_level: string
  basis: string
  action: string
  need_verify: string
  action_status: string
  row_key: string
}

export type ReviewSource = 'product' | 'insight' | 'listing'
export type TaskSection = ReviewSource | 'compliance' | 'quality'

/** 新版任务有 product，旧版任务保留 quality。 */
export interface TaskSections {
  product?: string
  insight: string
  listing: string
  compliance: string
  quality?: string
}

export interface ComplianceCheck {
  status: 'pass' | 'risk' | 'manual_review'
  summary: string
  version: number
}

export interface ComplianceReview {
  state: 'pending' | 'current' | 'stale'
  checks: Partial<Record<ReviewSource, ComplianceCheck>>
}

/** 任务详情超集（GET /api/v1/tasks/{id}）。 */
export interface Task {
  id: string
  status: string
  stage: string
  progress: number
  error: string
  created: number
  info: TaskInfo
  opportunity_score?: number | null
  workflow_version?: number
  compliance_review?: ComplianceReview
  sections: TaskSections
  compliance_rows: ComplianceRow[]
  demo: boolean
  demo_notice: string
}

/** 任务列表轻量视图（GET /api/v1/tasks）。 */
export interface TaskLite {
  id: string
  status: string
  stage: string
  progress: number
  error: string
  created: number
  info: TaskInfo
  demo: boolean
}

/** 创建任务请求体（product 必填，其余可选）。 */
export interface TaskCreateBody {
  product: string
  selling_points?: string
  params?: string
  category?: string
  platform?: string
  market?: string
  languages?: string[]
}

/** POST /api/v1/tasks → 立即返回任务快照，生成在后台执行。 */
export function createTask(body: TaskCreateBody, submissionId?: string): Promise<{ task: Task }> {
  return post<{ task: Task }>('/api/v1/tasks', body, submissionId
    ? { headers: { 'Idempotency-Key': submissionId } } : undefined)
}

/** GET /api/v1/tasks/{id} → 任务详情超集。 */
export function getTask(id: string, signal?: AbortSignal): Promise<{ task: Task }> {
  return get<{ task: Task }>(`/api/v1/tasks/${encodeURIComponent(id)}`, { signal })
}

/** DELETE /api/v1/tasks/{id} → 删除已结束的报告，成功后返回 204。 */
export function deleteTask(id: string, signal?: AbortSignal): Promise<void> {
  return del<void>(`/api/v1/tasks/${encodeURIComponent(id)}`, { signal })
}

/** GET /api/v1/tasks?limit= → 按创建时间倒序的任务列表。 */
export function listTasks(limit = 10, signal?: AbortSignal): Promise<{ tasks: TaskLite[] }> {
  const path = `/api/v1/tasks?limit=${encodeURIComponent(String(limit))}`
  return signal ? get<{ tasks: TaskLite[] }>(path, { signal }) : get<{ tasks: TaskLite[] }>(path)
}

/** POST /api/v1/tasks/{id}/retry → 沿用原资料重跑并返回任务快照。 */
export function retryTask(id: string, fromStage?: string): Promise<{ task: Task }> {
  return post<{ task: Task }>(
    `/api/v1/tasks/${encodeURIComponent(id)}/retry`,
    fromStage ? { from_stage: fromStage } : {},
  )
}
