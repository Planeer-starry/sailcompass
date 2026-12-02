import { onBeforeUnmount, ref, shallowRef } from 'vue'

export function useDashboardResource<T>(
  read: (signal: AbortSignal) => Promise<T>,
  { keepPreviousData = false } = {},
) {
  const data = shallowRef<T | null>(null)
  const loading = ref(false)
  const error = ref(false)
  let active: AbortController | undefined

  async function load(): Promise<void> {
    active?.abort()
    const request = new AbortController()
    active = request
    loading.value = true
    error.value = false
    if (!keepPreviousData) data.value = null
    try {
      const response = await read(request.signal)
      if (!request.signal.aborted) data.value = response
    } catch {
      if (!request.signal.aborted) error.value = true
    } finally {
      if (!request.signal.aborted) loading.value = false
    }
  }

  onBeforeUnmount(() => active?.abort())
  return { data, loading, error, load }
}
