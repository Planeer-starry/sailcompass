export interface GlacierFlow {
  covered: Promise<void>
  reveal: () => void
  cancel: () => void
}

// Durations include the trailing bank's stagger. Never hold navigation for a lost
// compositor callback: the cover deadline snaps to full coverage, not a blank page.
const coverTime = 250
const revealTime = 270
const stagger = 24
const outside = ['translate3d(-106%, -4%, 0) scaleY(.94)', 'translate3d(106%, 4%, 0) scaleY(.94)']
const crest = ['translate3d(-60%, 3%, 0) scaleY(1.05)', 'translate3d(63%, -3%, 0) scaleY(1.05)']
const inside = ['translate3d(-25%, 0, 0) scaleY(1)', 'translate3d(31%, 0, 0) scaleY(1)']

export function startGlacierFlow(direction: 'tool' | 'home', onFinish: () => void): GlacierFlow | undefined {
  if (typeof document === 'undefined' || !document.body || document.hidden ||
      typeof Element.prototype.animate !== 'function' || typeof window.matchMedia !== 'function') return
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
  if (reducedMotion.matches) return

  const root = document.documentElement
  const layer = document.createElement('div')
  layer.className = 'glacier-flow'
  layer.setAttribute('aria-hidden', 'true')
  layer.inert = true
  const banks = ['start', 'end'].map(side => {
    const bank = document.createElement('div')
    bank.className = `glacier-flow__bank glacier-flow__bank--${side}`
    layer.append(bank)
    return bank
  })
  let phase: 'covering' | 'covered' | 'revealing' | 'done' = 'covering'
  let timer = 0
  let motions: Animation[] = []
  let releaseCover!: () => void
  const covered = new Promise<void>(resolve => { releaseCover = resolve })

  function stopPhase() {
    window.clearTimeout(timer)
    const previous = motions
    motions = [] // A late finished/rejected promise must not settle the next phase.
    previous.forEach(motion => motion.cancel())
  }

  function cancel() {
    if (phase === 'done') return
    phase = 'done'
    stopPhase()
    layer.remove()
    delete root.dataset.glacierFlow
    reducedMotion.removeEventListener?.('change', cancel)
    document.removeEventListener('visibilitychange', cancel)
    window.removeEventListener('pagehide', cancel)
    releaseCover()
    onFinish()
  }

  function finishCover() {
    if (phase !== 'covering') return
    layer.dataset.phase = phase = 'covered'
    // Materialize the final pose even when animations are paused or finish late.
    banks.forEach((bank, index) => { bank.style.transform = inside[index] })
    stopPhase()
    // A superseded router or missing scroll hook must not leave a static veil.
    timer = window.setTimeout(cancel, revealTime)
    releaseCover()
  }

  function move(reveal: boolean) {
    const duration = reveal ? revealTime : coverTime
    const complete = reveal ? cancel : finishCover
    const group = motions
    timer = window.setTimeout(complete, duration)
    try {
      banks.forEach((bank, index) => {
        const delay = index * stagger
        const frames = [
          { transform: outside[index] }, { transform: crest[index], offset: reveal ? .44 : .56 }, { transform: inside[index] },
        ]
        // Use composited transforms only; the light edge and ribbon travel with their bank.
        group.push(bank.animate(reveal ? frames.reverse() : frames, {
          duration: duration - delay, delay, fill: 'both',
          easing: reveal ? 'cubic-bezier(.21, .68, .3, 1)' : 'cubic-bezier(.32, .05, .23, 1)',
        }))
      })
      void Promise.all(group.map(motion => motion.finished)).then(
        () => { if (motions === group) complete() },
        () => { if (motions === group) cancel() },
      )
    } catch {
      cancel()
    }
  }

  root.dataset.glacierFlow = direction
  layer.dataset.phase = phase
  reducedMotion.addEventListener?.('change', cancel)
  document.addEventListener('visibilitychange', cancel)
  window.addEventListener('pagehide', cancel)
  document.body.append(layer)
  move(false)
  if (!layer.isConnected) return

  return {
    covered,
    reveal() {
      if (phase !== 'covered') return
      // Vue Router calls this from scrollBehavior after the DOM and scroll position
      // are updated. A separate animation frame here would stall on throttled tabs.
      window.clearTimeout(timer)
      layer.dataset.phase = phase = 'revealing'
      move(true)
    },
    cancel,
  }
}
