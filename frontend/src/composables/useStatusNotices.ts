import { shallowRef } from 'vue'

interface StatusNotice {
  id: number
  title: string
  description: string
}

export const statusNotices = shallowRef<readonly StatusNotice[]>([])
let nextId = 0

export function showStatusNotice(title: string, description: string): () => void {
  const id = ++nextId
  statusNotices.value = [...statusNotices.value.slice(-2), { id, title, description }]

  function dismiss(): void {
    clearTimeout(timer)
    if (statusNotices.value.some((notice) => notice.id === id)) {
      statusNotices.value = statusNotices.value.filter((notice) => notice.id !== id)
    }
  }

  const timer = setTimeout(dismiss, 3600)
  return dismiss
}
