import type { TaskInfo } from '@/api/endpoints/tasks'

export interface DraftContent {
  info: TaskInfo
  aiFields: (keyof TaskInfo)[]
}

export interface ReportDraft extends DraftContent {
  id: string
  revision: string
  updatedAt: number
}

const fields = ['product', 'selling_points', 'params', 'category', 'platform', 'market'] as const
const dataFields = new Set<string>([...fields, 'languages'])

export function emptyReportInfo(): TaskInfo {
  return { product: '', selling_points: '', params: '', category: '', platform: '', market: '', languages: [] }
}

export function hasDraftContent(info: TaskInfo): boolean {
  return fields.some((field) => info[field].trim()) || info.languages.length > 0
}

export function draftPrefix(scope: string): string {
  return `sailcompass:report-drafts:v1:${scope}:`
}

function randomId(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join('')
}

export function readReportDraft(scope: string, id: string): ReportDraft | null {
  if (!/^[a-f0-9]{32}$/.test(id)) return null
  const raw = localStorage.getItem(draftPrefix(scope) + id)
  if (!raw) return null
  try {
    const draft = JSON.parse(raw) as ReportDraft
    if (draft?.id !== id || typeof draft.revision !== 'string' || typeof draft.updatedAt !== 'number'
      || !Number.isFinite(new Date(draft.updatedAt).getTime()) || !draft.info
      || fields.some((field) => typeof draft.info[field] !== 'string')
      || !Array.isArray(draft.info.languages) || draft.info.languages.some((language) => typeof language !== 'string')
      || !Array.isArray(draft.aiFields) || draft.aiFields.some((field) => !dataFields.has(field))) return null
    return draft
  } catch {
    return null
  }
}

export function listReportDrafts(scope: string): ReportDraft[] {
  const prefix = draftPrefix(scope)
  return Object.keys(localStorage).flatMap((key) => {
    const draft = key.startsWith(prefix) ? readReportDraft(scope, key.slice(prefix.length)) : null
    return draft ? [draft] : []
  }).sort((left, right) => right.updatedAt - left.updatedAt)
}

export function writeReportDraft(scope: string, content: DraftContent, previous: ReportDraft | null): ReportDraft {
  const canUpdate = previous && readReportDraft(scope, previous.id)?.revision === previous.revision
  const draft = { ...content, id: canUpdate ? previous.id : randomId(), revision: randomId(), updatedAt: Date.now() }
  localStorage.setItem(draftPrefix(scope) + draft.id, JSON.stringify(draft))
  return draft
}

export function removeReportDraft(scope: string, draft: ReportDraft): boolean {
  if (readReportDraft(scope, draft.id)?.revision !== draft.revision) return false
  localStorage.removeItem(draftPrefix(scope) + draft.id)
  return true
}
