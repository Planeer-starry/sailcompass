import { nextTick, shallowRef } from 'vue'
import type { RouteLocationNormalized, Router, RouterScrollBehavior } from 'vue-router'

interface PendingTransition {
  to: RouteLocationNormalized
  source?: HTMLElement
  motion: ViewTransition
  allowNavigation: () => void
  finishUpdate: () => void
}

export const routeTransitionActive = shallowRef(false)
export const reportHeadingPreview = shallowRef<{ id: string; title: string }>()

let pending: PendingTransition | undefined

function reportSource(id: unknown): HTMLElement | undefined {
  if (typeof id !== 'string') return
  return Array.from(document.querySelectorAll<HTMLElement>('#workspace-main [data-route-report]')).find((element) => {
    if (element.dataset.routeReport !== id || element.closest('[inert]')) return false
    const bounds = element.getBoundingClientRect()
    return bounds.width > 0 && bounds.bottom > 0 && bounds.top < window.innerHeight
  })
}

function cleanup(transition: PendingTransition): void {
  if (pending !== transition) return
  transition.source?.removeAttribute('data-route-report-active')
  document.documentElement.removeAttribute('data-route-transition')
  routeTransitionActive.value = false
  pending = undefined
}

function skipPending(): void {
  const transition = pending
  if (!transition) return
  transition.motion.skipTransition()
  transition.allowNavigation()
  transition.finishUpdate()
  cleanup(transition)
}

function canAnimatePage(to: RouteLocationNormalized, from: RouteLocationNormalized): boolean {
  return Boolean(from.matched.length && to.path !== from.path
    && !(to.params.taskId && to.params.taskId === from.params.taskId)
    && document.visibilityState === 'visible'
    && !window.matchMedia('(prefers-reduced-motion: reduce)').matches)
}

function animateTitle(): Animation | undefined {
  const title = document.querySelector<HTMLElement>('#workspace-main .workspace-page:not([inert]) > .workspace-header h1')
  return title?.animate?.([
    { opacity: .42, transform: 'translateY(3px) scale(.94, 1.1) skewX(-4deg)', transformOrigin: 'left center' },
    { opacity: 1, transform: 'scale(1.015, .985)', offset: .68 },
    { opacity: 1, transform: 'none', transformOrigin: 'left center' },
  ], { duration: 280, easing: 'cubic-bezier(.2, .75, .28, 1)' })
}

export function installRouteTransitions(router: Router): void {
  let titleMotion: Animation | undefined
  router.beforeResolve((to, from) => {
    skipPending()
    titleMotion?.cancel()
    if (!canAnimatePage(to, from) || typeof document.startViewTransition !== 'function') return

    const source = reportSource(to.params.taskId)
    return new Promise<void>((allowNavigation) => {
      let finishUpdate!: () => void
      const updated = new Promise<void>((resolve) => { finishUpdate = resolve })
      let transition: PendingTransition
      let motion: ViewTransition
      try {
        motion = document.startViewTransition(() => {
          if (pending !== transition) return
          routeTransitionActive.value = true
          if (source && typeof to.params.taskId === 'string') {
            reportHeadingPreview.value = { id: to.params.taskId, title: source.dataset.routeReportTitle ?? '' }
          }
          allowNavigation()
          return updated
        })
      } catch {
        allowNavigation()
        return
      }
      transition = { to, source, motion, allowNavigation, finishUpdate }
      pending = transition
      source?.setAttribute('data-route-report-active', '')
      document.documentElement.dataset.routeTransition = source ? 'report' : 'page'
      void motion.ready.catch(() => { /* Rapid navigation can skip a snapshot. */ })
      void motion.finished.then(() => cleanup(transition), () => cleanup(transition))
    })
  })

  router.afterEach((to, from, failure) => {
    if (failure) {
      if (pending?.to === to) skipPending()
      return
    }
    if (to.params.taskId !== reportHeadingPreview.value?.id) reportHeadingPreview.value = undefined
    if (!pending && canAnimatePage(to, from)) {
      void nextTick(() => {
        if (router.currentRoute.value === to) titleMotion = animateTitle()
      })
    }
  })
}

export const scrollWithRouteTransition: RouterScrollBehavior = (to, from, savedPosition) => {
  const anchor = to.name === 'Home' && to.hash.startsWith('#home-')
    ? document.getElementById(to.hash.slice(1))
    : null
  if (anchor && !savedPosition && pending?.to !== to) {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    return { el: anchor, top: 88, behavior: reduced ? 'instant' : 'smooth' }
  }
  const position: ScrollToOptions | undefined = savedPosition
    ? { ...savedPosition, behavior: 'instant' }
    : anchor ? { top: anchor.getBoundingClientRect().top + window.scrollY - 88, left: 0, behavior: 'instant' }
      : to.path !== from.path || (from.hash && !to.hash) ? { top: 0, left: 0, behavior: 'instant' } : undefined

  const transition = pending
  if (transition?.to !== to) return position
  // Capture the new page at its final scroll position, including browser back/forward.
  if (position) window.scrollTo(position)
  transition.finishUpdate()
  return false
}
