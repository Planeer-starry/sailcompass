const selector = '#workspace-main .workspace-page:not([inert])'
const motionPreference = '(prefers-reduced-motion: reduce)'
const easing = 'cubic-bezier(.22, 1, .36, 1)'

interface CardIntent { card: HTMLElement; target: string; started: number }

export interface ToolVisit {
  cardId: string
  origin: string
  destination: string
  originPosition: number
  scroll: { top: number; left: number }
}

export interface ToolTransition {
  visit: ToolVisit
  direction: 'expand' | 'collapse'
}

let intent: CardIntent | undefined
let pressTimer: number | undefined

export function beginToolCardPress(card: HTMLElement, target: string): void {
  clearToolCardPress()
  intent = { card, target, started: performance.now() }
  if (!window.matchMedia(motionPreference).matches) card.setAttribute('data-glacier-pressed', '')
  pressTimer = window.setTimeout(clearToolCardPress, 1500)
}

export function clearToolCardPress(): void {
  window.clearTimeout(pressTimer)
  intent?.card.removeAttribute('data-glacier-pressed')
  intent = undefined
}

export function getToolCardPress(target: string): CardIntent | undefined {
  return intent?.target === target && intent.card.isConnected ? intent : undefined
}

export function remainingToolFeedback(press: CardIntent): number {
  return Math.max(0, 100 - (performance.now() - press.started))
}

function isVisible(node: HTMLElement): boolean {
  const rect = node.getBoundingClientRect()
  return rect.width > 0 && rect.height > 0 && rect.left < window.innerWidth
    && rect.right > 0 && rect.top < window.innerHeight && rect.bottom > 0
}

export function findToolCard(id: string): HTMLElement | undefined {
  return Array.from(document.querySelectorAll<HTMLElement>('#workspace-main [data-glacier-card]'))
    .find(card => card.dataset.glacierCard === id && !card.closest('[inert]') && isVisible(card))
}

export function markToolCard(card: HTMLElement): HTMLElement {
  card.setAttribute('data-glacier-active', '')
  return card
}

export function markToolWorkspace(entering = false): HTMLElement | undefined {
  const page = document.querySelector<HTMLElement>(selector)
  const frame = document.querySelector<HTMLElement>('#workspace-main > .page-surface')
  const surface = frame?.querySelector<HTMLElement>(':scope > .glacier-surface')
  if (!page || !frame || !surface) return
  const rect = frame.getBoundingClientRect()
  const topbar = document.querySelector('.topbar')?.getBoundingClientRect().bottom ?? 0
  const top = Math.max(topbar, rect.top)
  const height = Math.min(window.innerHeight, rect.bottom) - top
  if (height <= 0) return

  surface.style.insetBlockStart = `${top - rect.top}px`
  surface.style.height = `${height}px`
  surface.setAttribute('data-glacier-active', '')
  page.setAttribute('data-glacier-page', '')
  const heading = page.querySelector<HTMLElement>(':scope > .workspace-header')
  if (heading && isVisible(heading)) heading.setAttribute('data-glacier-heading', '')
  if (entering) markArrival(page, heading)
  return surface
}

function markArrival(page: HTMLElement, heading: HTMLElement | null): void {
  const upload = page.querySelector<HTMLElement>('.file-intake')
  const form = page.querySelector<HTMLElement>('form')
  const body = Array.from(page.children).find((element): element is HTMLElement =>
    element instanceof HTMLElement && element !== heading && element !== upload)
  const submit = form?.querySelector<HTMLElement>('button[type="submit"]')
    ?? heading?.querySelector<HTMLElement>('.button.primary, .action-button--primary')
  const stages = [form ?? body, upload, submit]
  for (const [index, node] of stages.entries()) {
    if (node) node.dataset.glacierStage = String(index)
  }
}

export function clearToolMarks(reveal = false): void {
  const pages = document.querySelectorAll<HTMLElement>('[data-glacier-page]')
  for (const page of pages) {
    const stages = page.querySelectorAll<HTMLElement>('[data-glacier-stage]')
    for (const node of stages) {
      const delay = Number(node.dataset.glacierStage) * 52
      node.removeAttribute('data-glacier-stage')
      if (!reveal || !node.animate || node.matches(':focus-within')) continue
      const animation = node.animate(
        [{ opacity: 0, transform: 'translateY(12px)' }, { opacity: 1, transform: 'none' }],
        { duration: 270, delay, easing, fill: 'backwards' },
      )
      const cancelOnFocus = () => animation.cancel()
      const removeListener = () => node.removeEventListener('focusin', cancelOnFocus)
      node.addEventListener('focusin', cancelOnFocus, { once: true })
      void animation.finished.then(removeListener, removeListener)
    }
    page.removeAttribute('data-glacier-page')
  }
  document.querySelectorAll('[data-glacier-active], [data-glacier-heading]').forEach(node => {
    node.removeAttribute('data-glacier-active')
    node.removeAttribute('data-glacier-heading')
  })
}

export interface ToolFallback {
  play: (target: HTMLElement) => Animation | undefined
  remove: () => void
}

/** A short-lived, noninteractive snapshot for engines without View Transitions. */
export function createToolFallback(source: HTMLElement): ToolFallback | undefined {
  if (typeof source.animate !== 'function') return
  const start = source.getBoundingClientRect()
  if (!start.width || !start.height) return
  const overlay = document.createElement('div')
  const copy = source.cloneNode(true) as HTMLElement
  copy.removeAttribute('href')
  copy.removeAttribute('id')
  copy.removeAttribute('data-glacier-card')
  copy.removeAttribute('data-glacier-active')
  copy.removeAttribute('data-glacier-pressed')
  copy.removeAttribute('tabindex')
  overlay.className = 'glacier-fallback'
  overlay.setAttribute('aria-hidden', 'true')
  overlay.inert = true
  Object.assign(overlay.style, {
    left: `${start.left}px`, top: `${start.top}px`, width: `${start.width}px`, height: `${start.height}px`,
    borderRadius: getComputedStyle(source).borderRadius,
  })
  overlay.append(copy)
  document.body.append(overlay)
  let animation: Animation | undefined

  function remove() {
    animation?.cancel()
    overlay.remove()
  }

  return {
    play(target) {
      const end = target.getBoundingClientRect()
      if (!end.width || !end.height) return
      const scale = `translate(${end.left - start.left}px, ${end.top - start.top}px) scale(${end.width / start.width}, ${end.height / start.height})`
      animation = overlay.animate([
        { transform: 'none', opacity: 1, borderRadius: overlay.style.borderRadius },
        { opacity: .8, offset: .6 },
        { transform: scale, opacity: 0, borderRadius: getComputedStyle(target).borderRadius },
      ], { duration: window.innerWidth <= 767 ? 250 : 380, easing, fill: 'both' })
      return animation
    },
    remove,
  }
}
