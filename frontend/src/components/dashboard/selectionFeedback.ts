import { onBeforeUnmount, ref, shallowRef } from 'vue'
import { ApiError } from '@/api/client'

/** 保留业务校验提示。不要把网关的 Not Found 解释成“没有商品”。 */
export function selectionMessage(cause: unknown, fallback: string): string {
  if (cause instanceof ApiError) {
    if (cause.status === 401) return '请重新登录后再试。'
    if (cause.status === 403) return '当前账号无法访问这项数据。'
    if (cause.status === 0) return fallback + '请检查网络连接。'
    if (cause.code.startsWith('HTTP_') || /^not found$/i.test(cause.message.trim())) {
      return fallback + '（HTTP ' + cause.status + '）'
    }
  }
  return cause instanceof Error && cause.message && !/^not found$/i.test(cause.message.trim())
    && !(cause instanceof SyntaxError) ? cause.message : fallback
}

/** 每份辅助列表独立加载和重试。旧响应不能覆盖新账号或新请求的数据。 */
export function useSelectionList<T>(getList: (signal: AbortSignal) => Promise<T[]>, fallback: string) {
  const rows = shallowRef<T[]>([])
  const loading = ref(false)
  const error = ref('')
  let active: AbortController | undefined

  function reset() {
    active?.abort()
    active = undefined
    loading.value = false
    error.value = ''
    rows.value = []
  }

  async function refresh() {
    active?.abort()
    const request = new AbortController()
    active = request
    loading.value = true
    error.value = ''
    try {
      const items = await getList(request.signal)
      if (request.signal.aborted) return
      if (!Array.isArray(items)) throw new Error(fallback)
      rows.value = items
    } catch (cause) {
      if (!request.signal.aborted) error.value = selectionMessage(cause, fallback)
    } finally {
      if (active === request) loading.value = false
    }
  }

  onBeforeUnmount(() => active?.abort())
  return { rows, loading, error, refresh, reset }
}
