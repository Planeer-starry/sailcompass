import { get, post } from '@/api/client'

type ClaimKind = 'capacity' | 'steel' | 'weight' | 'thermal_hot' | 'thermal_cold'
export interface ListingClaim {
  kind: ClaimKind
  label: string
  value: string
  quote: string
  line_no: number
  status: 'self_reported' | 'missing' | 'ambiguous' | 'conflict'
  sources: { field: 'params' | 'product' | 'selling_points'; quote: string; value: string }[]
  gap: string
}
interface Snapshot {
  task_id: string
  listing_version: number
  content_sha256: string
  truncated: boolean
}
export interface ListingClaims extends Snapshot { claims: ListingClaim[] }
export interface FileCandidates extends Snapshot {
  matches: { kind: ClaimKind; value: string; location: string; quote: string }[]
}

function path(taskId: string) {
  return '/api/v1/tasks/' + encodeURIComponent(taskId) + '/listing-claims'
}

export function loadListingClaims(taskId: string, signal: AbortSignal) {
  return get<ListingClaims>(path(taskId), { signal })
}

export function locateListingClaims(snapshot: ListingClaims, file: File, format: string, signal: AbortSignal) {
  const query = new URLSearchParams({ format, listing_version: String(snapshot.listing_version) })
  return post<FileCandidates>(path(snapshot.task_id) + '/locate?' + query, file, {
    signal, headers: { 'Content-Type': 'application/octet-stream', 'If-Match': '"' + snapshot.content_sha256 + '"' },
  })
}
