import { get, post } from '@/api/client'

export interface ProjectPlan {
  plan_id: string
  project_id: string
  intent: string
  mode: 'inspect' | 'report'
  steps: { tool: string; label: string; dependencies: string[] }[]
  status: 'ready' | 'running' | 'done' | 'failed' | 'missing'
  missing: string[]
  approval_required: boolean
  estimated_cost: number | null
  confirmation: string
  task_id: string | null
  results: { tool: string; text: string; citations?: {
    name: string; chunk_id: string; excerpt: string; source_type: string; source_url: string | null
    version: string | number; recorded_at: number | null; market: string | null
  }[] }[]
  error?: string
  demo?: boolean
  progress?: number
}

const base = '/api/v1/planner'
const path = (id: string) => base + '/' + encodeURIComponent(id)

export function planTask(projectId: string, intent: string, signal: AbortSignal) {
  return post<ProjectPlan>(base, { project_id: projectId, intent }, { signal })
}

export function executePlan(plan: ProjectPlan, signal: AbortSignal) {
  return post<ProjectPlan>(path(plan.plan_id) + '/execute', { confirmation: plan.confirmation }, { signal })
}

export function refreshPlan(id: string, signal: AbortSignal) {
  return get<ProjectPlan>(path(id), { signal })
}

export interface PlanTimeline {
  plan_id: string
  task_id: string | null
  state: string
  steps: {
    step_id: string; label: string; tool_name: string; status: string
    error_code?: string; duration_ms?: number | null; result_reference?: string
    attempt: number; dependencies: string[]
  }[]
}
const controls = (id: string) => '/api/v1/agent/plans/' + encodeURIComponent(id)
export const planSteps = (id: string, signal: AbortSignal) =>
  get<PlanTimeline>(controls(id) + '/steps', { signal })
export const controlPlan = (id: string, action: 'cancel' | 'retry', signal: AbortSignal) =>
  post(controls(id) + '/' + action, {}, { signal })

export interface ToolResponse {
  mode: string
  project_id: string
  available: boolean
  final_text?: string | null
  tool_calls: {
    tool_name: string; tool_call_id: string; status: string; duration_ms: number | null
    arguments: Record<string, unknown>; error_code?: string
    result?: {
      product?: string; market?: string; platform?: string; coverage_days?: number | null
      audit_status?: string | null; review_state?: string; findings_count?: number
      result_reference?: string; citations?: ProjectPlan['results'][number]['citations']
    } | null
  }[]
}

// No planner credentials: this entry never authorizes writes or review actions.
export const askTools = (project_id: string, message: string, idempotency_key: string, signal: AbortSignal) =>
  post<ToolResponse>('/api/v1/agent/function-calling', { project_id, message, idempotency_key }, { signal })
