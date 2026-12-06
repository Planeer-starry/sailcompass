import { onUnmounted, ref } from 'vue'
import { ApiError, newRequestId } from '@/api/client'

export function useFeedbackSubmission<T extends object>(
  send: (payload: T & { submission_id: string }, signal: AbortSignal) => Promise<unknown>,
) {
  const pending = ref(false)
  const submitted = ref(false)
  const error = ref('')
  let attempt: { signature: string; id: string } | undefined
  let controller: AbortController | undefined

  onUnmounted(() => controller?.abort())

  async function submit(body: T) {
    if (pending.value) return
    const signature = JSON.stringify(body)
    if (attempt?.signature !== signature) attempt = { signature, id: newRequestId() }
    const request = new AbortController()
    controller = request
    pending.value = true
    error.value = ''
    try {
      await send({ ...body, submission_id: attempt.id }, request.signal)
      if (!request.signal.aborted) submitted.value = true
    } catch (err) {
      if (err instanceof ApiError && err.code === 'FEEDBACK_CONFLICT') attempt = undefined
      if (!request.signal.aborted) error.value = err instanceof Error ? err.message : '提交失败，请重试。'
    } finally {
      pending.value = false
      controller = undefined
    }
  }

  function reset() {
    submitted.value = false
    error.value = ''
    attempt = undefined
  }

  return { pending, submitted, error, submit, reset }
}
