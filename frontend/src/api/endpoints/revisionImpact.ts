import { post } from '@/api/client'
import type { ReviewSource, TaskSection } from './tasks'

export interface RevisionImpact {
  section: ReviewSource
  current_version: number
  kind: 'unchanged' | 'formatting' | 'facts_changed' | 'uncertain'
  changes: {
    field: string
    label: string
    before: string
    after: string
    submitted: string
    conflict: boolean
  }[]
  reused: ReviewSource[]
  needs_review: TaskSection[]
  requires_recheck: boolean
  reason: string
  next_step: string
}

export function previewRevisionImpact(
  taskId: string, section: ReviewSource, original: string, content: string, signal: AbortSignal,
) {
  return post<RevisionImpact>(
    '/api/v1/tasks/' + encodeURIComponent(taskId) + '/sections/' + section + '/impact',
    { original, content },
    { signal },
  )
}
