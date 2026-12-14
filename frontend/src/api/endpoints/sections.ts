import { get, patch, post, request } from '@/api/client'
import type { TaskSection } from '@/api/endpoints/tasks'

/** 可整段改写的三段（合规为结构化结果，不支持整段改写）。 */
export type RevisionSection = 'product' | 'insight' | 'listing' | 'quality'

/** 历史版本条目（后端 history 升序）。 */
export interface RevisionItem {
  version: number
  content: string
  instruction: string
  time: number
}

export interface SectionPatchBody {
  instruction?: string
  content?: string
  /** 直接编辑打开时的原稿，供服务端在写锁下拒绝过期保存。 */
  original?: string
}

export interface SectionFeedback {
  submission_id: string
  rating: 'helpful' | 'needs_improvement'
  comment: string
}

export function submitSectionFeedback(id: string, section: TaskSection, body: SectionFeedback, signal: AbortSignal) {
  return post<{ id: string }>(
    `/api/v1/tasks/${encodeURIComponent(id)}/sections/${encodeURIComponent(section)}/feedback`,
    body,
    { signal },
  )
}

export interface SectionPatchResult {
  section: RevisionSection
  content: string
  quality?: string
  /** 改写后的新版本号（后端 409 REVISION_LIMIT 时不会返回）。 */
  revision?: number
  /** 改写前的版本号。 */
  previous?: number
  demo?: boolean
}

export interface RevisionsResult {
  current: string
  current_time: number
  current_version: number
  history: RevisionItem[]
  limit: number
}

export interface RestoreResult {
  section: string
  content: string
}

export interface DeleteRevisionsResult {
  removed: number
  history: RevisionItem[]
}

export interface QualityRecheckResult {
  quality: string
  revision?: number
  demo?: boolean
  history_full?: boolean
}

/** PATCH /api/v1/tasks/{id}/sections/{section} → 整段改写；版本达上限抛 ApiError code=REVISION_LIMIT。 */
export function patchSection(
  id: string,
  section: RevisionSection,
  body: SectionPatchBody,
): Promise<SectionPatchResult> {
  return patch<SectionPatchResult>(
    `/api/v1/tasks/${encodeURIComponent(id)}/sections/${encodeURIComponent(section)}`,
    body,
  )
}

/** GET /api/v1/tasks/{id}/sections/{section}/revisions → 当前内容 + 历史版本（升序）。 */
export function getRevisions(id: string, section: RevisionSection): Promise<RevisionsResult> {
  return get<RevisionsResult>(
    `/api/v1/tasks/${encodeURIComponent(id)}/sections/${encodeURIComponent(section)}/revisions`,
  )
}

/** POST .../revisions/{version}/restore → 回退到指定历史版本。 */
export function restoreVersion(
  id: string,
  section: RevisionSection,
  version: number,
): Promise<RestoreResult> {
  return post<RestoreResult>(
    `/api/v1/tasks/${encodeURIComponent(id)}/sections/${encodeURIComponent(section)}/revisions/${encodeURIComponent(String(version))}/restore`,
    {},
  )
}

/** DELETE .../revisions → 批量删除历史版本（请求体携带 versions）。 */
export function deleteRevisions(
  id: string,
  section: RevisionSection,
  versions: number[],
): Promise<DeleteRevisionsResult> {
  return request<DeleteRevisionsResult>(
    `/api/v1/tasks/${encodeURIComponent(id)}/sections/${encodeURIComponent(section)}/revisions`,
    { method: 'DELETE', body: { versions } },
  )
}

/** POST /api/v1/tasks/{id}/quality/recheck → 只重算第 4 段质检并清除待复核标记。 */
export function qualityRecheck(id: string): Promise<QualityRecheckResult> {
  return post<QualityRecheckResult>(`/api/v1/tasks/${encodeURIComponent(id)}/quality/recheck`, {})
}

