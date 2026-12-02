import { onBeforeUnmount, provide, ref, type InjectionKey } from 'vue'

const settleTime = 1050
const visibleFrameWindow = 96
const frameGapLimit = 70
const revealFallbackTime = 2800

export const homeIntroKey: InjectionKey<ReturnType<typeof provideHomeIntro>> = Symbol('homeIntro')

export function provideHomeIntro() {
  const preference = window.matchMedia('(prefers-reduced-motion: reduce)')
  const enabled = ref(!preference.matches)
  const phase = ref<'idle' | 'waiting' | 'playing'>('idle')
  let listeners: AbortController | undefined
  let frame = 0
  let timer = 0

  function stop(): void {
    listeners?.abort()
    listeners = undefined
    window.cancelAnimationFrame(frame)
    window.clearTimeout(timer)
    phase.value = 'idle'
  }

  function play(): void {
    stop()
    if (!enabled.value) return

    phase.value = 'waiting'
    const controller = new AbortController()
    listeners = controller
    const options = { signal: controller.signal }
    let previousFrame = 0
    let stableSince = 0

    function waitForStableFrames(now: number): void {
      if (document.hidden) return
      if (!previousFrame || now - previousFrame > frameGapLimit) stableSince = now
      previousFrame = now
      if (now - stableSince < visibleFrameWindow) {
        frame = window.requestAnimationFrame(waitForStableFrames)
        return
      }

      window.clearTimeout(timer)
      phase.value = 'playing'
      timer = window.setTimeout(stop, settleTime)
    }

    function schedule(): void {
      window.cancelAnimationFrame(frame)
      if (document.hidden || phase.value !== 'waiting') return
      window.clearTimeout(timer)
      timer = window.setTimeout(() => { if (!document.hidden) stop() }, revealFallbackTime)
      if (document.readyState !== 'complete') return
      previousFrame = 0
      frame = window.requestAnimationFrame(waitForStableFrames)
    }

    window.addEventListener('load', schedule, options)
    document.addEventListener('visibilitychange', schedule, options)
    schedule()
  }

  function onPreferenceChange(event: MediaQueryListEvent): void {
    enabled.value = !event.matches
    if (!enabled.value) stop()
  }

  preference.addEventListener('change', onPreferenceChange)
  onBeforeUnmount(() => {
    stop()
    preference.removeEventListener('change', onPreferenceChange)
  })

  const intro = { enabled, phase, play, stop }
  provide(homeIntroKey, intro)
  return intro
}
