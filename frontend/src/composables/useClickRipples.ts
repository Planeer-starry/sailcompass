import { onBeforeUnmount, onMounted } from 'vue'

const buttonSelector = 'button, a.action-button, a.button, a.btn, a.generation-prompt, .shell--landing a.tool-link-card'

export function useClickRipples(): void {
  const active = new Set<Animation>()

  function onClick(event: MouseEvent): void {
    if (event.button !== 0 || !(event.target instanceof Element)
      || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const button = event.target.closest<HTMLElement>(buttonSelector)
    if (!button || button.matches(':disabled, [aria-disabled="true"]') || typeof button.animate !== 'function') return
    const rect = button.getBoundingClientRect()
    if (!rect.width || !rect.height) return
    const width = button.clientWidth
    const height = button.clientHeight
    const x = event.detail ? Math.min(width, Math.max(0, (event.clientX - rect.left) * width / rect.width)) : width / 2
    const y = event.detail ? Math.min(height, Math.max(0, (event.clientY - rect.top) * height / rect.height)) : height / 2
    const size = 2 * Math.hypot(Math.max(x, width - x), Math.max(y, height - y))
    const mask = document.createElement('span')
    mask.className = 'click-ripple-mask'
    mask.setAttribute('aria-hidden', 'true')
    const wave = document.createElement('span')
    wave.className = 'click-ripple-wave'
    Object.assign(wave.style, {
      width: size + 'px', height: size + 'px',
      left: x - size / 2 + 'px', top: y - size / 2 + 'px',
    })
    if (getComputedStyle(button).position === 'static') button.classList.add('click-ripple-anchor')
    mask.append(wave)
    button.append(mask)
    const animation = wave.animate([
      { transform: 'scale(.12)', opacity: .25 },
      { transform: 'scale(1)', opacity: 0 },
    ], { duration: 410, easing: 'cubic-bezier(.2,.65,.3,1)' })
    active.add(animation)
    const cleanup = () => {
      active.delete(animation)
      mask.remove()
      if (!button.querySelector(':scope > .click-ripple-mask')) button.classList.remove('click-ripple-anchor')
    }
    void animation.finished.then(cleanup, cleanup)
  }

  onMounted(() => document.addEventListener('click', onClick, true))
  onBeforeUnmount(() => {
    document.removeEventListener('click', onClick, true)
    active.forEach((animation) => animation.cancel())
  })
}
