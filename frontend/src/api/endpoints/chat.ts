import { post } from '@/api/client'
import type { TaskSection } from '@/api/endpoints/tasks'

export interface ChatResult {
  answer: string
  demo?: boolean
}

/** POST /api/v1/tasks/{id}/chat → 就当前段内容追问；演示模式返回预置答案。 */
export function chat(
  id: string,
  section: TaskSection,
  question: string,
  attachmentText?: string,
): Promise<ChatResult> {
  return post<ChatResult>(`/api/v1/tasks/${encodeURIComponent(id)}/chat`, {
    section,
    question,
    ...(attachmentText ? { attachment_text: attachmentText } : {}),
  })
}
