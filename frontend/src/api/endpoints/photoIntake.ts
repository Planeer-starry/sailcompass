import { post } from '@/api/client'
import type { TaskInfo } from './tasks'

export const MAX_TRANSLATION_SOURCE = 12000

export interface DocumentTextResult {
  text: string
  warnings: string[]
  demo: boolean
}

export interface ProductTableRow {
  label: string
  fields: Partial<TaskInfo>
  uncertain: (keyof TaskInfo)[]
  evidence: Partial<Record<keyof TaskInfo, string>>
}

export interface ProductTableResult {
  products: ProductTableRow[]
  warnings: string[]
  demo: boolean
}

function photoBody(file: File): FormData {
  const body = new FormData()
  body.append('file', file)
  return body
}

export function recognizeDocument(file: File, signal: AbortSignal): Promise<DocumentTextResult> {
  return post('/api/v1/translate/ocr', photoBody(file), { signal })
}

export function recognizeProductTable(file: File, signal: AbortSignal): Promise<ProductTableResult> {
  return post('/api/v1/images/analyze-table', photoBody(file), { signal })
}
