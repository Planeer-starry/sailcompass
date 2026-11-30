import { get, post } from '@/api/client'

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

export type TaskSection = 'insight' | 'listing' | 'compliance' | 'quality'

/** 四段报告文本。 */
export interface TaskSections {
  insight: string
  listing: string
  compliance: string
  quality: string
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
export function createTask(body: TaskCreateBody): Promise<{ task: Task }> {
  return post<{ task: Task }>('/api/v1/tasks', body)
}

/** GET /api/v1/tasks/{id} → 任务详情超集。 */
export function getTask(id: string, signal?: AbortSignal): Promise<{ task: Task }> {
  return get<{ task: Task }>(`/api/v1/tasks/${encodeURIComponent(id)}`, { signal })
}

/** GET /api/v1/tasks?limit= → 按创建时间倒序的任务列表。 */
export function listTasks(limit = 10): Promise<{ tasks: TaskLite[] }> {
  return get<{ tasks: TaskLite[] }>(`/api/v1/tasks?limit=${encodeURIComponent(String(limit))}`)
}

/** POST /api/v1/tasks/{id}/retry → 沿用原资料重跑并返回任务快照。 */
export function retryTask(id: string, fromStage?: string): Promise<{ task: Task }> {
  return post<{ task: Task }>(
    `/api/v1/tasks/${encodeURIComponent(id)}/retry`,
    fromStage ? { from_stage: fromStage } : {},
  )
}