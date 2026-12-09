import { del, get, post, requestBlob, type BlobResult } from '@/api/client'

export const AI_CAPABILITIES = [
  { key: 'text', label: '文本 AI', description: '报告、问答与翻译' },
  { key: 'vision', label: '识图 AI', description: '照片、文档与商品表识别' },
  { key: 'image', label: '生图 AI', description: '商品主图、详情图与场景图' },
] as const

export type AICapability = (typeof AI_CAPABILITIES)[number]['key']
export type AccountAI = Record<AICapability, boolean>

export interface AccountUser {
  id: string
  username: string
  role: 'admin' | 'user'
}

export interface AccountSession {
  user: AccountUser | null
  ai: AccountAI
  registration_enabled?: boolean
}

const sessionPath = '/api/v1/auth/session'

export function getAccountSession(): Promise<AccountSession> {
  return get(sessionPath)
}

export function loginAccount(username: string, password: string): Promise<AccountSession> {
  return post(sessionPath, { username, password })
}

export function registerAccount(username: string, password: string): Promise<AccountSession> {
  return post('/api/v1/auth/register', { username, password })
}

export function logoutAccount(): Promise<void> {
  return del(sessionPath)
}

export function downloadMyReports(signal: AbortSignal): Promise<BlobResult> {
  return requestBlob('/api/v1/tasks/export-mine', { signal })
}
