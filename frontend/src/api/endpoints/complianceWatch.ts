import { get, post } from '@/api/client'

export interface ComplianceChange {
  id: string
  kind: 'certification' | 'requirement'
  title: string
  summary: string
  market: string
  effective_date: string | null
  sources: { title: string; url: string }[]
}

export interface SkillUpdateCandidate {
  skill_id: string
  name: string
  revision: number
  summary: string
  change_ids: string[]
  status: 'ready' | 'review_required' | 'applied' | 'stale'
}

export interface ComplianceScan {
  id: string
  status: 'queued' | 'running' | 'succeeded' | 'failed'
  checked_at: string | null
  warnings: string[]
  changes: ComplianceChange[]
  skills: SkillUpdateCandidate[]
}

interface ComplianceWatchState {
  can_scan: boolean
  can_apply: boolean
  latest: ComplianceScan | null
}

const path = '/api/v1/compliance/watch'

export function getComplianceWatch(signal: AbortSignal): Promise<ComplianceWatchState> {
  return get(path, { signal })
}

export function startComplianceScan(signal: AbortSignal): Promise<{ scan: ComplianceScan }> {
  return post(path + '/scans', {}, { signal })
}

export function getComplianceScan(id: string, signal: AbortSignal): Promise<{ scan: ComplianceScan }> {
  return get(path + '/scans/' + encodeURIComponent(id), { signal })
}

export function applyComplianceUpdates(
  id: string,
  updates: { skill_id: string; expected_revision: number }[],
  signal: AbortSignal,
): Promise<{ scan: ComplianceScan }> {
  return post(path + '/scans/' + encodeURIComponent(id) + '/apply', { updates }, { signal })
}
