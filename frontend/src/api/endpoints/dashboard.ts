import { get, patch, post } from '@/api/client'

export type TrendDays = 7 | 30 | 90
export type MetricKey = 'products' | 'opportunities' | 'risks' | 'rating'
export interface DashboardOverview {
  demo: boolean
  metrics: Record<MetricKey, { value: number | null; change: number | null }>
  trend: { label: string; unit: string; points: { date: string; value: number | null }[] }
}

export interface SearchMatch {
  kind: 'product' | 'category'
  title: string
  subtitle?: string
  task_id?: string
  category?: string
}

export interface Activity {
  id: string
  title: string
  created_at: string
  status: 'done' | 'running' | 'failed' | 'info'
  task_id?: string
}

export interface Notification {
  id: string
  title: string
  message: string
  created_at: string
  read: boolean
  task_id?: string
}

export interface Strategy {
  id: string
  title: string
  summary: string
  steps: string[]
}
export interface Plan {
  id: string
  name: string
  description: string
  price_label: string | null
  features: string[]
  can_request: boolean
  request_status?: 'pending' | 'approved' | null
}

export const getOverview = (days: TrendDays, signal: AbortSignal) =>
  get<DashboardOverview>(`/api/v1/dashboard/overview?days=${days}`, { signal })
export const searchWorkspace = (query: string, signal: AbortSignal) =>
  get<{ results: SearchMatch[] }>(`/api/v1/search?q=${encodeURIComponent(query)}&limit=8`, { signal })
export const getActivity = (limit: number, cursor: string | null, signal: AbortSignal) =>
  get<{ items: Activity[]; next_cursor: string | null }>(
    `/api/v1/dashboard/activity?limit=${limit}${cursor ? '&cursor=' + encodeURIComponent(cursor) : ''}`, { signal },
  )
export const getNotifications = (signal: AbortSignal, limit = 8) =>
  get<{ items: Notification[]; unread_count: number }>(`/api/v1/notifications?limit=${limit}`, { signal })
export const readNotification = (id: string, signal: AbortSignal) =>
  patch<{ unread_count: number }>(`/api/v1/notifications/${encodeURIComponent(id)}/read`, { read: true }, { signal })
export const getStrategies = (signal: AbortSignal) =>
  get<{ items: Strategy[]; demo: boolean }>('/api/v1/dashboard/strategies', { signal })
export const getPlans = (signal: AbortSignal) =>
  get<{ current_plan_id: string | null; plans: Plan[]; quota?: import('@/data/planQuota').PlanQuota | null }>(
    '/api/v1/plans', { signal })
export const requestUpgrade = (plan_id: string, signal: AbortSignal) =>
  post<{ request_id: string; status: 'pending' | 'approved' }>('/api/v1/plans/upgrade-requests', { plan_id }, { signal })
