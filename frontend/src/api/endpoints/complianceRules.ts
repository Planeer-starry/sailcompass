import { get, patch, post } from '@/api/client'

export type RuleKind = 'banned_word' | 'risky_word' | 'certification' | 'category_risk'

export interface RuleFields {
  kind: RuleKind
  value: string
  platform: string | null
  market: string | null
  category: string | null
  enabled: boolean
}

export interface ComplianceRule extends RuleFields {
  id: string
  revision: number
}

export interface RuleLibrary {
  rules: ComplianceRule[]
  can_edit: boolean
}

const path = '/api/v1/compliance/rules'

export function getRules(signal: AbortSignal): Promise<RuleLibrary> {
  return get(path, { signal })
}

export function saveRule(fields: RuleFields, existing: ComplianceRule | null, signal: AbortSignal): Promise<{ rule: ComplianceRule }> {
  return existing
    ? patch(`${path}/${encodeURIComponent(existing.id)}`, { ...fields, expected_revision: existing.revision }, { signal })
    : post(path, fields, { signal })
}
