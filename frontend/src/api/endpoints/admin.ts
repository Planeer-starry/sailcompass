import { get, post, patch } from '@/api/client'
import type { UsageTotals } from './taskUsage'
import type { Plan } from './dashboard'

export interface AdminOverview {
  accounts: number
  active_pro: number
  tasks_24h: number
  failed_tasks_24h: number
  updated_at: string
}

export interface AdminUser {
  id: string
  username: string
  role: 'admin' | 'user'
  status: 'active' | 'disabled'
  created_at: string
  version: number
}

export interface AdminMembership {
  user_id: string
  username: string
  account_status: AdminUser['status']
  status: 'none' | 'active' | 'expired' | 'revoked'
  expires_at: string | null
  version: number
}

export interface AdminModel {
  id: string
  label: string
  provider_label: string
  capability: 'text' | 'vision' | 'image'
  status: 'available' | 'unavailable' | 'unknown'
}

export interface AdminAuditEvent {
  id: string
  occurred_at: string
  actor: string
  action: string
  target_id: string
  outcome: 'success' | 'rejected'
  request_id: string
}

interface Page<T> { items: T[]; next_cursor: string | null }
type AccountDirectoryRow = AdminUser & { plan: 'basic' | 'pro' | null }
interface Rows { users: AdminUser; memberships: AdminMembership; models: AdminModel; audit: AdminAuditEvent }
export type AdminList = keyof Rows

export type AdminUsageDays = 7 | 30 | 90
type UsageRow = Omit<UsageTotals, 'unpriced_calls'>
type UsageCapability = 'text' | 'vision' | 'image' | 'other'

export interface AdminUsage {
  demo: boolean
  range: { from: string; to: string; days: number }
  totals: UsageTotals
  by_day: (UsageRow & { date: string })[]
  by_user: (UsageRow & { user_id: string; username: string | null })[]
  by_capability: (Omit<UsageRow, 'costs'> & { capability: UsageCapability })[]
}
export type AdminCostRow = UsageRow & { key: string }
export interface AdminUsageBreakdown extends AdminUsage {
  by_model: AdminCostRow[]
  by_tool: AdminCostRow[]
}

const root = '/api/v1/admin'
export const getAdminOverview = (signal: AbortSignal) => get<AdminOverview>(root + '/overview', { signal })
export const getAdminTaskActivity = (days: AdminUsageDays, signal: AbortSignal) =>
  get<{ points: { date: string; count: number }[] }>(root + '/task-activity?days=' + days, { signal })
export const getAdminPlans = (signal: AbortSignal) =>
  get<{ plans: Pick<Plan, 'id' | 'name' | 'description' | 'price_label' | 'features'>[] }>(root + '/plans', { signal })
export function getAdminUsage(days: AdminUsageDays, signal: AbortSignal, range?: { from: string; to: string }): Promise<AdminUsage> {
  const params = new URLSearchParams({ days: String(days), ...range })
  return get<AdminUsage>(root + '/usage?' + params, { signal })
}
export function getAdminUsageBreakdown(days: AdminUsageDays, signal: AbortSignal,
  range?: { from: string; to: string }, model?: string, tool?: string): Promise<AdminUsageBreakdown> {
  const params = new URLSearchParams({ days: String(days), ...range })
  if (model !== undefined) params.set('model', model)
  if (tool !== undefined) params.set('tool', tool)
  return get(root + '/usage-breakdown?' + params, { signal })
}

export function listAdmin<K extends AdminList>(kind: K, query: string, cursor: string | null, signal: AbortSignal): Promise<Page<Rows[K]>> {
  const params = new URLSearchParams({ limit: '20' })
  if (query) params.set('q', query)
  if (cursor) params.set('cursor', cursor)
  return get<Page<Rows[K]>>(root + '/' + kind + '?' + params, { signal })
}
export function listAccountDirectory(query: string, cursor: string | null, signal: AbortSignal,
  status: string, plan: string): Promise<Page<AccountDirectoryRow>> {
  const params = new URLSearchParams({ limit: '20', q: query, status, plan })
  if (cursor) params.set('cursor', cursor)
  return get(root + '/account-directory?' + params, { signal })
}
export function listAuditRecords(query: string, cursor: string | null, signal: AbortSignal,
  filters: { actor: string; action: string; from: string; to: string }): Promise<Page<AdminAuditEvent>> {
  const params = new URLSearchParams({ limit: '20', q: query, ...filters })
  if (cursor) params.set('cursor', cursor)
  return get(root + '/audit-records?' + params, { signal })
}

export const setAdminUserStatus = (id: string, body: { status: AdminUser['status']; reason: string; expected_version: number }, signal: AbortSignal) =>
  patch<{ user: AdminUser }>(root + '/users/' + encodeURIComponent(id), body, { signal })

export type MembershipAction = 'grant' | 'extend' | 'revoke'
export const changeAdminMembership = (id: string, body: { action: MembershipAction; duration_days?: number; reason: string; expected_version: number }, signal: AbortSignal) =>
  post<{ membership: AdminMembership }>(root + '/memberships/' + encodeURIComponent(id) + '/actions', body, { signal })
