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
