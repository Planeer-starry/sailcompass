import { onUnmounted, ref } from 'vue'
import { ApiError } from '@/api/client'
import { ask, type AskMessage } from '@/api/endpoints/ask'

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

  let sequence = 0
  let lastQuestion = ''
  let disposed = false

  async function requestAnswer(content: string): Promise<void> {
    pending.value = true
    try {
      const action = await prepareQuestion?.(content)
      if (disposed) return
      if (action) {
        await action()
        return
      }

      const result = await ask(content, history.value.slice(-6))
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
    messages.value.push({ id: ++sequence, role: 'user', content })
    void requestAnswer(content)
  }

  function retry(): void {
    if (pending.value || !lastQuestion || messages.value[messages.value.length - 1]?.role !== 'error') return
    messages.value.pop()
    void requestAnswer(lastQuestion)
  }

  onUnmounted(() => {
    disposed = true
    question.value = ''
    pending.value = false
    messages.value.length = 0
    history.value.length = 0
    lastQuestion = ''
  })

  return { question, messages, history, pending, submit, retry }
}
