import { onBeforeUnmount, onMounted } from 'vue'

const WHEEL_SETTLE_MS = 55
const localControl = 'textarea, select, input[type="range"], [contenteditable]:not([contenteditable="false"]), dialog, [role="dialog"], [role="listbox"]'

function wheelStep(event: WheelEvent): number {
  const mode = event.deltaMode
  const delta = event.deltaY
  if (!event.cancelable || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey
    || !delta || event.deltaX) return 0
  if (mode === WheelEvent.DOM_DELTA_LINE) {
    return delta * (parseFloat(getComputedStyle(document.body).lineHeight) || 16)
  }
  // Pixel-based touchpad input already carries native momentum. Ease conventional wheel ticks.
  return mode === WheelEvent.DOM_DELTA_PIXEL && (delta % 100 === 0 || delta % 120 === 0) ? delta : 0
}

function usesLocalScroll(event: WheelEvent): boolean {
  for (const node of event.composedPath()) {
    if (node === event.currentTarget) break
    if (!(node instanceof HTMLElement)) continue
    if (node.matches(localControl)) return true
    const { overflowY, overscrollBehaviorY } = getComputedStyle(node)
    if (/^(auto|scroll|overlay)$/.test(overflowY)
      && (node.scrollHeight > node.clientHeight || overscrollBehaviorY !== 'auto')) return true
  }
  return false
}

export function useSmoothPageScroll() {
  let frame = 0
  let target = 0
  let position = 0
  let lastTime = 0
  let reducedMotion: MediaQueryList | undefined

  function stop(): void {
    if (frame) cancelAnimationFrame(frame)
    frame = 0
  }

  function advance(time: number): void {
    // Native scrolling, focus changes and route resets take over immediately.
    if (reducedMotion?.matches || Math.abs(window.scrollY - position) > 2) {
      stop()
      return
    }
    const remaining = target - position
    const finished = Math.abs(remaining) < 1
    const elapsed = Math.max(0, time - lastTime)
    position = finished ? target : position + remaining * (1 - Math.exp(-elapsed / WHEEL_SETTLE_MS))
    lastTime = time
    window.scrollTo({ top: position, behavior: 'instant' })
    frame = finished ? 0 : requestAnimationFrame(advance)
  }

  function onWheel(event: WheelEvent): void {
    const step = reducedMotion?.matches ? 0 : wheelStep(event)
    const scroller = document.scrollingElement
    if (!step || !scroller || usesLocalScroll(event)) {
      stop()
      return
    }

    const current = window.scrollY
    const limit = Math.max(0, scroller.scrollHeight - scroller.clientHeight)
    const base = frame && step * (target - current) > 0 ? target : current
    target = Math.min(limit, Math.max(0, base + step))
    if (target === current) {
      stop()
      return
    }
    event.preventDefault()
    if (frame) return
    position = current
    lastTime = performance.now()
    window.scrollTo({ top: current, behavior: 'instant' })
    frame = requestAnimationFrame(advance)
  }

  onMounted(() => {
    reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
    window.addEventListener('pointerdown', stop, { capture: true, passive: true })
    window.addEventListener('keydown', stop, true)
  })
  onBeforeUnmount(() => {
    stop()
    window.removeEventListener('pointerdown', stop, true)
    window.removeEventListener('keydown', stop, true)
  })

  return { onWheel, stop }
}
