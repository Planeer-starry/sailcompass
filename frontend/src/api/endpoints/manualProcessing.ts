import { get, request } from '@/api/client'

export type ProcessingStatus = '待处理' | '处理中' | '已处理' | '需进一步复核'
export interface ProcessingVersion {
  revision: number; handler_id: string | null; handler_name: string; status: ProcessingStatus;
  previous_status: ProcessingStatus; processing_time: string; submitted_at: string;
  operator_id: string; operator_name: string; conclusion: string; notes: string; change_reason: string;
}
export interface ProcessingRecord {
  current: ProcessingVersion | null; server_time: string; can_edit: boolean; can_assign: boolean; can_backdate: boolean;
}
export interface ProcessingInput {
  expected_revision: number; operation_id: string; handler_id: string | null; handler_name: string;
  processing_time: string | null; status: ProcessingStatus; conclusion: string; notes: string; change_reason: string;
}
const path = (task: string, row: string) => `/api/v1/tasks/${encodeURIComponent(task)}/compliance/${encodeURIComponent(row)}/manual-processing`
export const getProcessing = (task: string, row: string, signal: AbortSignal) => get<ProcessingRecord>(path(task, row), { signal })
export const putProcessing = (task: string, row: string, body: ProcessingInput, signal: AbortSignal) =>
  request<ProcessingRecord>(path(task, row), { method: 'PUT', body, signal })
export const processingHistory = (task: string, row: string, before: number | null, signal: AbortSignal) =>
  get<{ versions: ProcessingVersion[]; next_before: number | null }>(path(task, row) + '/history' + (before ? '?before=' + before : ''), { signal })

const adminPath = '/api/v1/admin/manual-processing/reports'
export const recentProcessingReports = (signal: AbortSignal) => get<{ id: string; product: string }[]>(adminPath, { signal })
export const processingReport = (task: string, signal: AbortSignal) => get<{ product: string; rows: {
  row_key: string; item: string; status?: ProcessingStatus; archived: boolean;
}[] }>(adminPath + '/' + encodeURIComponent(task), { signal })
