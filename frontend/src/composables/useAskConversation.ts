import { onUnmounted, ref } from 'vue'
import { ApiError } from '@/api/client'
import { ask, type AskMessage } from '@/api/endpoints/ask'
import { extractFile } from '@/api/endpoints/fileIntake'

export const ASK_QUESTION_LIMIT = 200

export const ASK_EXAMPLES = [
  { key: '认证', question: 'CE 认证一定要做吗？' },
  { key: '平台', question: '新手如何选择跨境电商平台？' },
  { key: '物流', question: '跨境物流怎么选？' },
  { key: '选品', question: '新手做跨境，怎么选第一个产品？' },
] as const

interface Bubble {
  id: number
  role: 'user' | 'assistant' | 'error'
  content: string
  demo?: boolean
}

type PrepareQuestion = (question: string) => Promise<(() => Promise<unknown>) | undefined>

function answerError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429) return '提问太频繁，请稍后重试。'
    if (error.code === 'NETWORK_ERROR') return '网络连接中断，请检查连接后重试。'
    if (!error.code.startsWith('HTTP_')) return error.message
  }
  return '小罗盘暂时无法回复，请稍后重试。'
}

export function useAskConversation(prepareQuestion?: PrepareQuestion) {
  const question = ref('')
  const messages = ref<Bubble[]>([])
  const history = ref<AskMessage[]>([])
  const pending = ref(false)
  const attachment = ref<{ name: string; text: string }>()

  let sequence = 0
  let lastQuestion = ''
  let lastAttachment: string | undefined
  let disposed = false

  async function requestAnswer(content: string, source?: string): Promise<void> {
    pending.value = true
    try {
      const action = source ? undefined : await prepareQuestion?.(content)
      if (disposed) return
      if (action) {
        await action()
        return
      }

      const result = source ? await ask(content, history.value.slice(-6), source) : await ask(content, history.value.slice(-6))
      if (disposed) return
      if (!result.answer.trim()) throw new Error('Empty answer')
      messages.value.push({ id: ++sequence, role: 'assistant', content: result.answer, demo: result.demo })
      history.value.push(
        { role: 'user', content },
        { role: 'assistant', content: result.answer },
      )
    } catch (error) {
      if (disposed) return
      messages.value.push({
        id: ++sequence,
        role: 'error',
        content: answerError(error),
      })
    } finally {
      if (!disposed) pending.value = false
    }
  }

  function submit(): void {
    const content = question.value.trim()
    if (!content || content.length > ASK_QUESTION_LIMIT || pending.value) return
    question.value = ''
    lastQuestion = content
    lastAttachment = attachment.value?.text
    messages.value.push({ id: ++sequence, role: 'user', content })
    void requestAnswer(content, lastAttachment)
  }

  function retry(): void {
    if (pending.value || !lastQuestion || messages.value[messages.value.length - 1]?.role !== 'error') return
    messages.value.pop()
    void requestAnswer(lastQuestion, lastAttachment)
  }

  async function attachFile(file: File, signal: AbortSignal) {
    const source = await extractFile(file, signal)
    if (signal.aborted || disposed) return
    if (source.truncated || Array.from(source.text).length > 8_000) {
      throw new Error('附件正文超过 8,000 字，请拆分后再分析。')
    }
    attachment.value = { name: file.name, text: source.text }
    if (!question.value.trim()) question.value = '请分析附件内容，提炼关键信息并给出下一步建议。'
  }

  function removeAttachment() { attachment.value = undefined }

  onUnmounted(() => {
    disposed = true
    question.value = ''
    pending.value = false
    messages.value.length = 0
    history.value.length = 0
    lastQuestion = ''
  })

  return { question, messages, history, pending, attachment, attachFile, removeAttachment, submit, retry }
}
