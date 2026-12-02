import { onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { ApiError } from '@/api/client'
import { useRecognitionNotice } from './useRecognitionNotice'

export function usePhotoRecognition<Result>(
  recognize: (file: File, signal: AbortSignal) => Promise<Result>,
  unavailable: string,
  subject: string,
) {
  const photo = shallowRef<File | null>(null)
  const result = shallowRef<Result | null>(null)
  const busy = ref(false)
  const error = ref('')
  useRecognitionNotice(busy, subject)
  let active: AbortController | undefined

  function cancel(): void {
    active?.abort()
    active = undefined
    busy.value = false
  }

  watch(photo, () => {
    cancel()
    result.value = null
    error.value = ''
  }, { flush: 'sync' })
  onBeforeUnmount(cancel)

  async function run(): Promise<void> {
    if (!photo.value || active) return
    const request = new AbortController()
    active = request
    busy.value = true
    result.value = null
    error.value = ''
    try {
      const response = await recognize(photo.value, request.signal)
      if (!response || typeof response !== 'object') throw new Error('Invalid recognition response')
      if (active === request) result.value = response
    } catch (cause) {
      if (active !== request) return
      if (cause instanceof ApiError && [404, 501].includes(cause.status)) {
        error.value = unavailable
      } else {
        error.value = cause instanceof ApiError && !cause.code.startsWith('HTTP_') && cause.status > 0
          ? cause.message : '识别失败，请重试或换一张照片。'
      }
    } finally {
      if (active === request) {
        active = undefined
        busy.value = false
      }
    }
  }

  return { photo, result, busy, error, run, cancel }
}
