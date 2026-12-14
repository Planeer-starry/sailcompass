import { get, post } from '@/api/client'

export type CertificateScheme = 'fcc' | 'ul' | 'ccc' | 'ce' | 'rohs' | 'management' | 'other'
export type RegistryMatch = 'matched' | 'not_found' | 'mismatch' | 'unverified'
export type CertificateValidity = 'active' | 'expired' | 'suspended' | 'revoked' | 'not_yet_valid' | 'unknown'

export interface CertificateFields {
  scheme: CertificateScheme
  number: string
  issuer: string
  holder: string
  model: string
  issued_on: string
  expires_on: string
}

export interface CertificateRecognition {
  fields: Partial<CertificateFields>
  uncertain: (keyof CertificateFields)[]
  warnings: string[]
  demo: boolean
}

export interface CertificateLookup {
  id: string | null
  match: RegistryMatch
  validity: CertificateValidity
  checked_at: string
  summary: string
  record: Partial<CertificateFields> | null
  sources: { title: string; url: string }[]
  demo: boolean
}

export interface CertificateReview {
  certificate: CertificateFields
  context?: { task_id: string }
  lookup_id?: string
  outcome: 'consistent' | 'inconsistent' | 'inconclusive'
  checked_fields: ('number' | 'holder' | 'model_scope' | 'validity')[]
  source_url: string
  note: string
}

export function recognizeCertificate(file: File, signal: AbortSignal): Promise<CertificateRecognition> {
  const body = new FormData()
  body.append('file', file)
  return post('/api/v1/certificates/recognize', body, { signal })
}

export function lookupCertificate(body: { certificate: CertificateFields; context?: { task_id: string } }, signal: AbortSignal): Promise<CertificateLookup> {
  return post('/api/v1/certificates/verify', body, { signal })
}

export function saveCertificateReview(body: CertificateReview, signal: AbortSignal): Promise<{ id: string; created_at: string }> {
  return post('/api/v1/certificates/reviews', body, { signal })
}

type HistoryEntry = { id: string; context_task_id: string; created_at: string }
export interface CertificateHistory {
  lookups: Array<HistoryEntry & CertificateLookup & { number: string; scheme: CertificateScheme }>
  reviews: Array<HistoryEntry & CertificateReview>
}

export function listCertificateHistory(taskId?: string, signal?: AbortSignal): Promise<CertificateHistory> {
  const query = taskId ? '?task_id=' + encodeURIComponent(taskId) : ''
  return get('/api/v1/certificates/history' + query, { signal })
}
