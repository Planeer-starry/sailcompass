import { requestBlob, type BlobResult } from '@/api/client'

export type ExportFormat = 'docx' | 'pdf' | 'md'

export interface ExportOptions {
  format: ExportFormat
  sections?: string[]
  contents?: Record<string, string>
}

/** POST /api/v1/tasks/{id}/export → 二进制报告（非 2xx 抛 ApiError；422 表示红黄未归零）。 */
export function exportTask(
  id: string,
  options: ExportOptions,
  signal?: AbortSignal,
): Promise<BlobResult> {
  return requestBlob(`/api/v1/tasks/${encodeURIComponent(id)}/export`, {
    method: 'POST',
    body: {
      format: options.format,
      sections: options.sections ?? [],
      contents: options.contents ?? {},
    },
    signal,
  })
}