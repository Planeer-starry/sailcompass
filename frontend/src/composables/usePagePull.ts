import { computed, nextTick, onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import { useRoute, useRouter, type RouteLocationNormalized } from 'vue-router'
import { scrollPages } from '@/components/layout/navLinks'

type Direction = -1 | 1
type ScrollPage = (typeof scrollPages)[number]
type Pull = { direction: Direction; destination: ScrollPage; distance: number; input: 'wheel' | 'touch' }
type TouchStart = { x: number; y: number; direction?: Direction }

const TRIGGER = 112
const WHEEL_GAP = 340
const LANDING_PAUSE = 260
const INTERIOR_GAP = 100
const EDGE_TOLERANCE = 2
const AXIS_THRESHOLD = 10
const editingControls = 'input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="slider"]'
const reservedAreas = `${editingControls}, canvas, [data-page-pull="off"]`

function atEdge(direction: Direction): boolean {
  const root = document.scrollingElement
  if (!root) return false
  return direction === 1
    ? root.scrollHeight - root.clientHeight - root.scrollTop <= EDGE_TOLERANCE
    : root.scrollTop <= EDGE_TOLERANCE
}

function hasModal(): boolean {
  return document.querySelector('dialog[open], [role="dialog"][aria-modal="true"]') !== null
}

function canPullFrom(target: EventTarget | null, main: HTMLElement | null): boolean {
  if (!(target instanceof Element) || !main?.contains(target) || hasModal()) return false
  if (target.closest(reservedAreas) || document.activeElement?.matches(editingControls)) return false
  if (window.getSelection()?.type === 'Range') return false

  for (let element: Element | null = target; element && element !== main; element = element.parentElement) {
    if (element.scrollHeight <= element.clientHeight + EDGE_TOLERANCE) continue
    if (/^(auto|scroll|overlay)$/.test(getComputedStyle(element).overflowY)) return false
  }
  return true
}

export function usePagePull(main: Ref<HTMLElement | null>, surface: Ref<HTMLElement | null>) {
  const route = useRoute()
  const router = useRouter()
  const pull = ref<Pull | null>(null)
  const switching = ref(false)
  const announcement = ref('')
  const anchor = ref<Direction>(1)
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
  const progress = computed(() => Math.min(1, (pull.value?.distance ?? 0) / TRIGGER))
  const pullStyle = computed(() => {
    const tension = progress.value
    const displacement = 53 * (1 - (1 - tension) ** 2.15)
    return {
      '--page-pull-transform': tension
        ? `translate3d(0, ${-anchor.value * displacement}px, 0) scale(${1 - tension * .011})`
        : 'none',
      '--page-pull-origin': anchor.value === 1 ? 'bottom' : 'top',
    }
  })

  let touch: TouchStart | undefined
  let timer: number | undefined
  let lastWheel = -Infinity
  let lastInterior = -Infinity
  let waitForQuiet = false
  let wheelUnlockAt = 0
  let run = 0
  let animation: Animation | undefined
  let expectedPath: string | undefined
  let explicitNavigation: RouteLocationNormalized | undefined

  function targetFor(direction: Direction): ScrollPage | undefined {
    const index = scrollPages.findIndex((page) => page.to === route.path)
    return index < 0 ? undefined : scrollPages[index + direction]
  }

  function clearPull(): void {
    window.clearTimeout(timer)
    pull.value = null
  }

  function cancel(): void {
    run++
    animation?.cancel()
    animation = undefined
    expectedPath = undefined
    touch = undefined
    clearPull()
    switching.value = false
  }

  async function play(element: HTMLElement, frames: Keyframe[], timing: KeyframeAnimationOptions): Promise<boolean> {
    if (reducedMotion.matches || typeof element.animate !== 'function') return true
    const current = element.animate(frames, { ...timing, fill: 'both' })
    animation = current
    return current.finished.then(() => true, () => false)
  }

  async function release(gesture: Pull): Promise<void> {
    const element = surface.value
    if (!element || switching.value || explicitNavigation) return
    const stamp = ++run
    const { destination, direction, input } = gesture
    const from = route.fullPath
    window.clearTimeout(timer)
    switching.value = true
    announcement.value = ''
    if (input === 'wheel') waitForQuiet = true
    const pullTransform = getComputedStyle(element).transform
    const flight = -direction * Math.min(480, window.innerHeight * .6)

    try {
      const finished = await play(element, [
        { transform: pullTransform, opacity: 1 },
        { transform: `translate3d(0, ${flight * .62}px, 0) scale(.98)`, opacity: .62, offset: .64 },
        { transform: `translate3d(0, ${flight}px, 0) scale(.955)`, opacity: 0 },
      ], { duration: 265, easing: 'cubic-bezier(.46,.02,.84,.55)' })
      if (!finished || stamp !== run || route.fullPath !== from || hasModal()) return

      expectedPath = destination.to
      const failure = await router.push(destination.to)
      if (failure || stamp !== run || route.path !== destination.to) return
      await nextTick()
      if (stamp !== run) return
      animation?.cancel()
      clearPull()
      await nextTick()
      main.value?.focus({ preventScroll: true })
      announcement.value = `已打开${destination.label}`
      await play(element, [
        { transform: `translate3d(0, ${direction * 68}px, 0) scale(.989)`, opacity: .45 },
        { transform: `translate3d(0, ${-direction * 5}px, 0) scale(1)`, opacity: 1, offset: .76 },
        { transform: 'none', opacity: 1 },
      ], { duration: 380, easing: 'cubic-bezier(.18,.82,.28,1)' })
    } catch {
      // A failed route load leaves the current page in place.
    } finally {
      if (stamp === run) {
        if (input === 'wheel') wheelUnlockAt = performance.now() + LANDING_PAUSE
        cancel()
      }
    }
  }

  function updatePull(direction: Direction, destination: ScrollPage, distance: number, input: Pull['input']): void {
    anchor.value = direction
    pull.value = { direction, destination, distance, input }
  }

  function onWheel(event: WheelEvent): void {
    if (event.ctrlKey || event.shiftKey || Math.abs(event.deltaY) <= Math.abs(event.deltaX)) return
    const now = performance.now()
    const quiet = now - lastWheel > WHEEL_GAP
    lastWheel = now
    if (explicitNavigation) {
      waitForQuiet = true
      return
    }
    if (waitForQuiet && quiet && !switching.value && now >= wheelUnlockAt) waitForQuiet = false
    const direction: Direction = event.deltaY > 0 ? 1 : -1
    if (switching.value || waitForQuiet) {
      if (event.cancelable && canPullFrom(event.target, main.value) && (switching.value || atEdge(direction))) {
        event.preventDefault()
      }
      return
    }
    if (!canPullFrom(event.target, main.value)) {
      if (pull.value?.input === 'wheel') clearPull()
      return
    }

    if (!atEdge(direction)) {
      lastInterior = now
      clearPull()
      return
    }
    const destination = targetFor(direction)
    if (!destination || touch || now - lastInterior < INTERIOR_GAP) return
    if (pull.value && (quiet || pull.value.direction !== direction)) clearPull()
    if (event.cancelable) event.preventDefault()
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? window.innerHeight : 1
    const distance = (pull.value?.distance ?? 0) + Math.min(48, Math.abs(event.deltaY * unit))
    updatePull(direction, destination, distance, 'wheel')
    window.clearTimeout(timer)
    if (distance >= TRIGGER && pull.value) void release(pull.value)
    else timer = window.setTimeout(clearPull, WHEEL_GAP)
  }

  function onTouchStart(event: TouchEvent): void {
    if (switching.value || explicitNavigation) return
    clearPull()
    touch = undefined
    if (event.touches.length !== 1 || !canPullFrom(event.target, main.value)) return
    if (!atEdge(1) && !atEdge(-1)) return
    const point = event.touches[0]
    touch = { x: point.clientX, y: point.clientY }
  }

  function onTouchMove(event: TouchEvent): void {
    if (event.touches.length !== 1) {
      onTouchCancel()
      return
    }
    if (switching.value) {
      if (event.cancelable) event.preventDefault()
      return
    }
    if (!touch) return
    if (!event.cancelable || hasModal()) {
      onTouchCancel()
      return
    }
    const finger = event.touches[0]
    const delta = touch.y - finger.clientY
    if (!touch.direction) {
      const horizontal = Math.abs(finger.clientX - touch.x)
      if (Math.max(horizontal, Math.abs(delta)) < AXIS_THRESHOLD) return
      if (Math.abs(delta) <= horizontal * 1.2) {
        onTouchCancel()
        return
      }
    }
    const direction = touch.direction ?? (delta > 0 ? 1 : -1)
    const destination = targetFor(direction)
    if (!destination || !atEdge(direction)) {
      onTouchCancel()
      return
    }
    touch.direction = direction
    event.preventDefault()
    const distance = Math.max(0, delta * direction - AXIS_THRESHOLD)
    updatePull(direction, destination, distance, 'touch')
  }

  function onTouchCancel(): void {
    touch = undefined
    if (pull.value?.input === 'touch' && !switching.value) clearPull()
  }

  function onTouchEnd(): void {
    if (touch && pull.value?.input === 'touch' && progress.value === 1) void release(pull.value)
    onTouchCancel()
  }

  function yieldToNavigation(): void {
    cancel()
    if (performance.now() - lastWheel <= WHEEL_GAP) waitForQuiet = true
  }

  function onLinkClick(event: MouseEvent): void {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
    if (!(event.target instanceof Element)) return
    const link = event.target.closest<HTMLAnchorElement>('a[href^="#/"]')
    if (link && !link.hasAttribute('download') && (!link.target || link.target === '_self')) yieldToNavigation()
  }

  function finishNavigation(to: RouteLocationNormalized): void {
    if (explicitNavigation !== to) return
    explicitNavigation = undefined
    if (waitForQuiet) wheelUnlockAt = performance.now() + LANDING_PAUSE
  }

  const removeNavigationGuard = router.beforeEach((to) => {
    if (switching.value && to.fullPath === expectedPath) return
    yieldToNavigation()
    explicitNavigation = to
  })
  const removeAfterNavigation = router.afterEach(finishNavigation)
  const removeNavigationError = router.onError((_error, to) => finishNavigation(to))

  const controller = new AbortController()
  const options = { signal: controller.signal }
  onMounted(() => {
    window.addEventListener('wheel', onWheel, { ...options, passive: false })
    main.value?.addEventListener('touchstart', onTouchStart, { ...options, passive: true })
    main.value?.addEventListener('touchmove', onTouchMove, { ...options, passive: false })
    main.value?.addEventListener('touchend', onTouchEnd, options)
    main.value?.addEventListener('touchcancel', onTouchCancel, options)
    document.addEventListener('click', onLinkClick, { ...options, capture: true })
    window.addEventListener('blur', cancel, options)
    window.addEventListener('keydown', (event) => { if (event.key === 'Escape') cancel() }, options)
  })
  onBeforeUnmount(() => {
    controller.abort()
    removeNavigationGuard()
    removeAfterNavigation()
    removeNavigationError()
    cancel()
  })

  return { pull, progress, pullStyle, switching, announcement, cancel }
}
