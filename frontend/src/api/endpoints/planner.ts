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
  results: { tool: string; text: string }[]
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
