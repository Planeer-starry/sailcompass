import { watch, type Ref } from 'vue'
import { showStatusNotice } from './useStatusNotices'

export function useRecognitionNotice(busy: Ref<boolean>, subject: string): void {
  watch(busy, (pending, _, onCleanup) => {
    if (!pending) return
    let dismiss: (() => void) | undefined
    const delay = setTimeout(() => {
      dismiss = showStatusNotice(`正在识别${subject}`, '可以继续操作，识别结果会显示在原处。')
    }, 900)
    onCleanup(() => {
      clearTimeout(delay)
      dismiss?.()
    })
  }, { flush: 'sync' })
}
