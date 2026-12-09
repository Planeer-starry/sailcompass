import { shallowRef } from 'vue'

/**
 * 操作级 Toast 通知：提交失败、复制成功等即时反馈。
 * 与右上角 StatusToastStack（系统状态通知）互不影响，本栈固定在右下角。
 */

export type ToastKind = 'error' | 'success' | 'info'

export interface ToastItem {
  id: number
  kind: ToastKind
  message: string
}

/** 当前堆叠中的 Toast 列表（新的追加在末尾，即视觉上更靠下）。 */
export const toasts = shallowRef<readonly ToastItem[]>([])

const TOAST_LIMIT = 4
const TOAST_DURATION = 3000
let nextId = 0
const dismissBy = new Map<number, () => void>()

/** 按 id 关闭一条 Toast（Toast.vue 的关闭按钮调用）。 */
export function dismissToast(id: number): void {
  const handler = dismissBy.get(id)
  if (handler) handler()
}

/** 追加一条 Toast；返回手动关闭函数。 */
export function pushToast(kind: ToastKind, message: string): () => void {
  const id = ++nextId
  toasts.value = [...toasts.value.slice(-(TOAST_LIMIT - 1)), { id, kind, message }]

  function dismiss(): void {
    clearTimeout(timer)
    dismissBy.delete(id)
    if (toasts.value.some((item) => item.id === id)) {
      toasts.value = toasts.value.filter((item) => item.id !== id)
    }
  }

  dismissBy.set(id, dismiss)
  const timer = setTimeout(dismiss, TOAST_DURATION)
  return dismiss
}

/** 页面组件内的操作反馈入口：useToast().error('保存失败') 等。 */
export function useToast(): {
  error: (message: string) => void
  success: (message: string) => void
  info: (message: string) => void
} {
  return {
    error: (message: string) => { void pushToast('error', message) },
    success: (message: string) => { void pushToast('success', message) },
    info: (message: string) => { void pushToast('info', message) },
  }
}