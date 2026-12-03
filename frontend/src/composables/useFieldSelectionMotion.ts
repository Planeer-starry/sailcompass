import { nextTick, onBeforeUnmount } from 'vue'

export function useFieldSelectionMotion() {
  let version = 0
  let finish: (() => void) | undefined

  function cancel(): void {
    version++
    finish?.()
  }

  function transfer(source: HTMLElement | null, destination: () => HTMLElement | undefined, text: string): void {
    cancel()
    if (!source || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    const origin = source.getBoundingClientRect()
    if (!origin.width || !origin.height) return
    const stamp = version
    void nextTick(() => {
      const target = destination()
      if (stamp !== version || !target?.isConnected || typeof target.animate !== 'function') return
      const rect = target.getBoundingClientRect()
      if (!rect.width || !rect.height) return
      const style = getComputedStyle(target)
      const input = target instanceof HTMLInputElement
      const left = rect.left + (input ? parseFloat(style.paddingLeft) + parseFloat(style.borderLeftWidth) : 0)
      const top = rect.top + rect.height / 2
      const ghost = document.createElement('span')
      ghost.className = 'field-selection-transfer'
      ghost.setAttribute('aria-hidden', 'true')
      ghost.textContent = text
      Object.assign(ghost.style, { left: left + 'px', top: top + 'px', font: style.font, color: style.color })
      const dx = origin.left - left
      const dy = origin.top + origin.height / 2 - top
      document.body.append(ghost)
      target.classList.add('field-selection-landing')
      const animation = ghost.animate([
        { transform: 'translate(' + dx + 'px, ' + dy + 'px) translateY(-50%)' },
        { transform: 'translateY(-50%)' },
      ], { duration: 280, easing: 'cubic-bezier(.18,.9,.31,1)' })
      const events = new AbortController()
      const cleanup = () => {
        events.abort()
        ghost.remove()
        target.classList.remove('field-selection-landing')
        if (finish === stop) finish = undefined
      }
      const stop = () => { animation.cancel(); cleanup() }
      finish = stop
      window.addEventListener('scroll', cancel, { passive: true, signal: events.signal })
      window.addEventListener('resize', cancel, { signal: events.signal })
      void animation.finished.then(cleanup, () => {})
    })
  }

  onBeforeUnmount(cancel)
  return { transfer, cancel }
}
