import { post } from '@/api/client'

export const tableFileTypes = '.xlsx,.csv,.tsv'
export const documentFileTypes = tableFileTypes + ',.docx,.pdf,.txt,.md'
export const imageFileTypes = '.jpg,.jpeg,.png'

export interface ExtractedFile {
  text: string
  tables: { name: string; rows: string[][] }[]
  truncated: boolean
}

export function extractFile(file: File, signal: AbortSignal): Promise<ExtractedFile> {
  const body = new FormData()
  body.append('file', file)
  return post<ExtractedFile>('/api/v1/files/extract', body, { signal })
}

export function isImageFile(file: File): boolean {
  return /\.(?:jpe?g|png)$/i.test(file.name)
}

export type ImportProfile = 'product' | 'warehouse'
export type ImportKind = 'product' | 'stock' | 'sales'
export type DetectedKind = ImportKind | 'unknown' | 'document' | 'competitor'
export interface ImportCell { value: string; line: number; column: number; evidence?: string }
export interface ImportRecord { line: number; fields: Record<string, ImportCell> }
export interface ImportSection {
  index: number
  name: string
  kind: DetectedKind
  header: number
  positions: number[]
  columns: { index: number; label: string; field: string | null; method: string; candidates: string[] }[]
  records: ImportRecord[]
  ocr: boolean
}
export interface ImportPreview {
  source: {
    tables: { name: string; rows: string[][]; positions: number[]; ocr: boolean }[]
    chunks: { label: string; text: string; ocr: boolean }[]
    truncated: boolean
  }
  kinds: DetectedKind[]
  sections: ImportSection[]
  highlights: { text: string; source: string }[]
  proposals: Record<string, ImportCell>
  issues: string[]
  ai_status: 'not_requested' | 'assisted' | 'unconfigured' | 'unavailable'
}
export interface ImportOverride {
  table: number
  kind?: ImportKind
  header?: number
  columns: { column: number; field: string | null }[]
}

export function previewFileImport(file: File, profile: ImportProfile, options: { allowOcr: boolean; useAi: boolean }, signal: AbortSignal) {
  const body = new FormData()
  body.append('file', file)
  body.append('profile', profile)
  body.append('allow_ocr', String(options.allowOcr))
  body.append('ai_assist', String(options.useAi))
  return post<ImportPreview>('/api/v1/files/import-preview', body, { signal })
}

export function resolveFileImport(profile: ImportProfile, source: ImportPreview['source'], overrides: ImportOverride[], signal: AbortSignal) {
  return post<ImportPreview>('/api/v1/files/import-resolve', { profile, source, overrides }, { signal })
}

export interface AnalysisAttachment {
  name: string
  text: string
}

export async function readAnalysisAttachment(file: File, signal: AbortSignal): Promise<AnalysisAttachment> {
  const source = await extractFile(file, signal)
  if (source.truncated || Array.from(source.text).length > 8_000) {
    throw new Error('附件正文超过 8,000 字，请拆分后再分析。')
  }
  return { name: file.name, text: source.text }
}
