export interface GlacierFlow {
  covered: Promise<void>
  reveal: () => void
  cancel: () => void
}

const ease = 'cubic-bezier(.22, 1, .36, 1)'

export function startGlacierFlow(direction: 'tool' | 'home', onFinish: () => void): GlacierFlow | undefined {
  if (typeof Element.prototype.animate !== 'function') return

  const root = document.documentElement
  const layer = document.createElement('div')
  layer.className = 'glacier-flow'
  layer.setAttribute('aria-hidden', 'true')
  const banks = ['start', 'end'].map(side => {
    const bank = document.createElement('div')
    bank.className = `glacier-flow__bank glacier-flow__bank--${side}`
    layer.append(bank)
    return bank
  })
  const mobile = window.matchMedia('(max-width: 767px)').matches
  const returning = direction === 'home'
  const coverTime = mobile ? 295 : returning ? 345 : 370
  const revealTime = mobile ? 345 : returning ? 405 : 430
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
  const outside = ['translate3d(-104%, 0, 0)', 'translate3d(104%, 0, 0)']
  const inside = ['translate3d(-32%, 0, 0)', 'translate3d(39%, 0, 0)']
  let active = true
  let revealing = false
  let frame = 0
  let timer = 0
  let motions: Animation[] = []
  let releaseCover!: () => void
  const cancelled = new Promise<void>(resolve => { releaseCover = resolve })

  function preventScroll(event: WheelEvent) { event.preventDefault() }
  function cancel() {
    if (!active) return
    active = false
    releaseCover()
    window.clearTimeout(timer)
    window.cancelAnimationFrame(frame)
    motions.forEach(motion => motion.cancel())
    layer.remove()
    delete root.dataset.glacierFlow
    reducedMotion.removeEventListener('change', cancel)
    document.removeEventListener('visibilitychange', cancel)
    window.removeEventListener('pagehide', cancel)
    onFinish()
  }

  function move(reveal: boolean): Promise<void> {
    const duration = reveal ? revealTime : coverTime
    motions = []
    try {
      banks.forEach((bank, index) => {
        const delay = index === Number(returning) ? 0 : 24
        const start = reveal ? inside[index] : outside[index]
        const end = reveal ? outside[index] : inside[index]
        motions.push(bank.animate([{ transform: start }, { transform: end }], {
          duration: duration - delay, delay, easing: ease, fill: 'both',
        }))
      })
      return Promise.all(motions.map(motion => motion.finished)).then(() => {}, cancel)
    } catch {
      cancel()
      return Promise.resolve()
    }
  }

  root.dataset.glacierFlow = direction
  layer.dataset.phase = 'covering'
  layer.addEventListener('wheel', preventScroll, { passive: false })
  reducedMotion.addEventListener('change', cancel)
  document.addEventListener('visibilitychange', cancel)
  window.addEventListener('pagehide', cancel)
  document.body.append(layer)
  // A deadline also releases the guard if an engine never settles an animation.
  timer = window.setTimeout(cancel, 1500)
  const covered = Promise.race([move(false), cancelled]).then(() => {
    if (active) layer.dataset.phase = 'covered'
  })
  if (!active) return

  return {
    covered,
    reveal() {
      if (!active || revealing) return
      revealing = true
      // Scroll and render the new route behind the fully opaque layer before withdrawing it.
      frame = window.requestAnimationFrame(() => {
        frame = window.requestAnimationFrame(() => {
          layer.dataset.phase = 'revealing'
          const previous = motions
          void move(true).then(cancel)
          previous.forEach(motion => motion.cancel())
        })
      })
    },
    cancel,
  }
}
