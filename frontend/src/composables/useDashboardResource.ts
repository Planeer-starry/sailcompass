import { onBeforeUnmount, ref, shallowRef } from 'vue'

const dashboardDeadline = 8_000

export async function readWithDashboardDeadline<T>(
  read: (signal: AbortSignal) => Promise<T>,
  signal: AbortSignal,
): Promise<T> {
  if (signal.aborted) throw new DOMException('Dashboard request cancelled', 'AbortError')
  const request = new AbortController()
  const cancel = () => request.abort()
  let rejectOnAbort: () => void = () => undefined
  const cancelled = new Promise<never>((_, reject) => {
    rejectOnAbort = () => reject(new DOMException('Dashboard request cancelled', 'AbortError'))
    request.signal.addEventListener('abort', rejectOnAbort, { once: true })
  })
  signal.addEventListener('abort', cancel, { once: true })
  const timer = window.setTimeout(cancel, dashboardDeadline)
  try {
    return await Promise.race([cancelled, read(request.signal)])
  } finally {
    window.clearTimeout(timer)
    signal.removeEventListener('abort', cancel)
    request.signal.removeEventListener('abort', rejectOnAbort)
  }
}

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
      const response = await readWithDashboardDeadline(read, request.signal)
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
