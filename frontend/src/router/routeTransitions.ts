import { nextTick, shallowRef } from 'vue'
import type { RouteLocationNormalized, Router, RouterScrollBehavior } from 'vue-router'
import {
  clearToolCardPress, clearToolMarks, createToolFallback, findToolCard, getToolCardPress, markToolCard,
  markToolWorkspace, remainingToolFeedback, type ToolFallback, type ToolTransition, type ToolVisit,
} from './toolCardTransition'

interface PendingTransition {
  to: RouteLocationNormalized
  source?: HTMLElement
  motion: ViewTransition
  allowNavigation: () => void
  finishUpdate: () => void
  tool?: ToolTransition
}

export const routeTransitionActive = shallowRef(false)
export const reportHeadingPreview = shallowRef<{ id: string; title: string }>()

let pending: PendingTransition | undefined
let fallback: { to: RouteLocationNormalized; motion: ToolFallback; tool: ToolTransition } | undefined

function stopFallback(reveal = false): void {
  if (!fallback) return
  const { motion, tool } = fallback
  fallback = undefined
  motion.remove()
  clearToolMarks(reveal && tool.direction === 'expand')
  document.documentElement.removeAttribute('data-glacier-fallback')
  routeTransitionActive.value = false
}

function reportSource(id: unknown): HTMLElement | undefined {
  if (typeof id !== 'string') return
  return Array.from(document.querySelectorAll<HTMLElement>('#workspace-main [data-route-report]')).find((element) => {
    if (element.dataset.routeReport !== id || element.closest('[inert]')) return false
    const bounds = element.getBoundingClientRect()
    return bounds.width > 0 && bounds.bottom > 0 && bounds.top < window.innerHeight
  })
}

function cleanup(transition: PendingTransition, finished = false): void {
  if (pending !== transition) return
  transition.source?.removeAttribute('data-route-report-active')
  if (transition.tool) clearToolMarks(finished && transition.tool.direction === 'expand')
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
  let attempt = 0
  let position = Number(router.options.history.state.position)
  const visits = new Map<number, ToolVisit>()
  const entries = new WeakMap<RouteLocationNormalized, ToolVisit>()
  router.beforeResolve(async (to, from) => {
    const currentAttempt = ++attempt
    skipPending()
    stopFallback()
    titleMotion?.cancel()
    const press = getToolCardPress(to.fullPath)
    let tool: ToolTransition | undefined
    if (press?.card.dataset.glacierCard) {
      const visit = {
        cardId: press.card.dataset.glacierCard, origin: from.fullPath, destination: to.fullPath,
        originPosition: position, scroll: { top: window.scrollY, left: window.scrollX },
      }
      entries.set(to, visit)
      tool = { visit, direction: 'expand' }
    } else {
      const returning = visits.get(position)
      const goingForward = visits.get(Number(router.options.history.state.position))
      if (returning?.destination === from.fullPath
        && (returning.origin === to.fullPath || (to.name === 'Home' && returning.origin.startsWith('/#')))) {
        tool = { visit: returning, direction: 'collapse' }
      } else if (goingForward?.origin === from.fullPath && goingForward.destination === to.fullPath
        && goingForward.originPosition === position) {
        tool = { visit: goingForward, direction: 'expand' }
      }
    }
    if (!canAnimatePage(to, from)) {
      if (press) clearToolCardPress()
      return
    }

    if (press) {
      const remaining = remainingToolFeedback(press)
      if (remaining > 0) await new Promise(resolve => window.setTimeout(resolve, remaining))
      if (attempt !== currentAttempt || getToolCardPress(to.fullPath) !== press) return
    }
    const card = tool?.direction === 'expand' ? findToolCard(tool.visit.cardId) : undefined
    const toolSurface = tool?.direction === 'collapse' ? markToolWorkspace() : undefined
    const toolSource = card ? markToolCard(card) : toolSurface
    if (!toolSource) {
      tool = undefined
      if (press) clearToolCardPress()
    }

    function runFallback() {
      if (toolSource && tool) {
        const motion = createToolFallback(toolSource)
        if (motion) {
          fallback = { to, motion, tool }
          document.documentElement.dataset.glacierFallback = tool.direction
          routeTransitionActive.value = true
        } else clearToolMarks()
      }
      if (press) clearToolCardPress()
    }

    if (typeof document.startViewTransition !== 'function') {
      runFallback()
      return
    }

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
          if (press) clearToolCardPress()
          if (tool?.direction === 'collapse') clearToolMarks()
          if (source && typeof to.params.taskId === 'string') {
            reportHeadingPreview.value = { id: to.params.taskId, title: source.dataset.routeReportTitle ?? '' }
          }
          allowNavigation()
          return updated
        })
      } catch {
        runFallback()
        allowNavigation()
        return
      }
      transition = { to, source, motion, allowNavigation, finishUpdate, tool }
      pending = transition
      source?.setAttribute('data-route-report-active', '')
      document.documentElement.dataset.routeTransition = tool ? `tool-${tool.direction}` : source ? 'report' : 'page'
      void motion.ready.catch(() => { /* Rapid navigation can skip a snapshot. */ })
      void motion.finished.then(() => cleanup(transition, true), () => cleanup(transition))
    })
  })

  router.afterEach((to, from, failure) => {
    if (failure) {
      if (pending?.to === to) skipPending()
      if (fallback?.to === to) stopFallback()
      return
    }
    position = Number(router.options.history.state.position)
    const visit = entries.get(to)
    if (visit && Number.isFinite(position)) visits.set(position, visit)
    if (to.params.taskId !== reportHeadingPreview.value?.id) reportHeadingPreview.value = undefined
    if (!pending && !fallback && canAnimatePage(to, from)) {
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
  if (anchor && !savedPosition && pending?.to !== to && fallback?.to !== to) {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    return { el: anchor, top: 88, behavior: reduced ? 'instant' : 'smooth' }
  }
  const transition = pending?.to === to ? pending : undefined
  const backup = fallback?.to === to ? fallback : undefined
  const tool = transition?.tool ?? backup?.tool
  const returnScroll = tool?.direction === 'collapse' ? tool.visit.scroll : undefined
  const position: ScrollToOptions | undefined = savedPosition
    ? { ...savedPosition, behavior: 'instant' }
    : returnScroll ? { ...returnScroll, behavior: 'instant' }
      : anchor ? { top: anchor.getBoundingClientRect().top + window.scrollY - 88, left: 0, behavior: 'instant' }
        : to.path !== from.path || (from.hash && !to.hash) ? { top: 0, left: 0, behavior: 'instant' } : undefined

  if (!transition && !backup) return position
  // Capture the new page at its final scroll position, including browser back/forward.
  if (position) window.scrollTo(position)
  const target = tool?.direction === 'expand' ? markToolWorkspace(true)
    : tool ? findToolCard(tool.visit.cardId) : undefined
  if (target && tool?.direction === 'collapse') markToolCard(target)
  if (backup) {
    const animation = target && backup.motion.play(target)
    if (animation) void animation.finished.then(() => {
      if (fallback === backup) stopFallback(true)
    }, () => { if (fallback === backup) stopFallback() })
    else stopFallback()
  }
  transition?.finishUpdate()
  return false
}
