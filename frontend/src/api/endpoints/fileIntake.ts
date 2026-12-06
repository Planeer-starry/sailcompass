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
