import { nextTick, onUnmounted, watch, type Ref } from 'vue'

const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled]):not([type="hidden"])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[contenteditable="true"]',
  '[tabindex]:not([tabindex="-1"])',
].join(',')

/** 模态内可聚焦元素按 DOM 顺序返回；隐藏/禁用项不参与 Tab 循环。 */
function focusableItems(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (el) => !el.hasAttribute('hidden') && el.getAttribute('aria-hidden') !== 'true',
  )
}

/**
 * 模态焦点陷阱：打开时聚焦首个可聚焦元素，Tab/Shift+Tab 在容器内循环，
 * Escape 触发关闭，关闭后焦点归还打开前的触发元素。
 */
export function useFocusTrap(
  container: Ref<HTMLElement | null>,
  active: Ref<boolean>,
  onEscape: () => void,
): void {
  let restoreTarget: HTMLElement | null = null

  function focusFirst(): void {
    const node = container.value
    if (!node) return
    const first = focusableItems(node)[0]
    if (first) {
      first.focus()
      return
    }
    // 无内部可聚焦元素时让容器自身可聚焦，避免焦点留在背景页面上。
    if (!node.hasAttribute('tabindex')) node.setAttribute('tabindex', '-1')
    node.focus()
  }

  function onKeydown(event: KeyboardEvent): void {
    if (event.defaultPrevented) return
    if (event.key === 'Escape') {
      event.preventDefault()
      onEscape()
      return
    }
    if (event.key !== 'Tab') return

    const node = container.value
    if (!node) return
    const items = focusableItems(node)
    if (!items.length) {
      event.preventDefault()
      node.focus()
      return
    }

    const first = items[0]
    const last = items[items.length - 1]
    const current = document.activeElement
    if (!(current instanceof Node) || !node.contains(current)) {
      event.preventDefault()
      first.focus()
      return
    }
    if (event.shiftKey && current === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && current === last) {
      event.preventDefault()
      first.focus()
    }
  }

  watch(
    active,
    async (isActive) => {
      if (isActive) {
        restoreTarget = document.activeElement instanceof HTMLElement ? document.activeElement : null
        await nextTick()
        focusFirst()
        document.addEventListener('keydown', onKeydown)
      } else {
        document.removeEventListener('keydown', onKeydown)
        if (restoreTarget?.isConnected) restoreTarget.focus()
        restoreTarget = null
      }
    },
    { immediate: true },
  )

  onUnmounted(() => {
    document.removeEventListener('keydown', onKeydown)
  })
}
