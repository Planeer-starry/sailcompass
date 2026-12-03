import { get, post, patch } from '@/api/client'
import type { UsageTotals } from './taskUsage'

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

const root = '/api/v1/admin'
export const getAdminOverview = (signal: AbortSignal) => get<AdminOverview>(root + '/overview', { signal })
export const getAdminUsage = (days: AdminUsageDays, signal: AbortSignal) => get<AdminUsage>(root + '/usage?days=' + days, { signal })

export function listAdmin<K extends AdminList>(kind: K, query: string, cursor: string | null, signal: AbortSignal): Promise<Page<Rows[K]>> {
  const params = new URLSearchParams({ limit: '20' })
  if (query) params.set('q', query)
  if (cursor) params.set('cursor', cursor)
  return get<Page<Rows[K]>>(root + '/' + kind + '?' + params, { signal })
}

export const setAdminUserStatus = (id: string, body: { status: AdminUser['status']; reason: string; expected_version: number }, signal: AbortSignal) =>
  patch<{ user: AdminUser }>(root + '/users/' + encodeURIComponent(id), body, { signal })

export type MembershipAction = 'grant' | 'extend' | 'revoke'
export const changeAdminMembership = (id: string, body: { action: MembershipAction; duration_days?: number; reason: string; expected_version: number }, signal: AbortSignal) =>
  post<{ membership: AdminMembership }>(root + '/memberships/' + encodeURIComponent(id) + '/actions', body, { signal })
