import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import router from '../index'
import { startGlacierFlow } from '../glacierFlow'
import { routeEffect } from '../routeTransitions'

// Keep the real route records and metadata; the eager homepage component is not mounted here.
vi.mock('@/views/Home.vue', () => ({ default: {} }))

describe('Glacier Flow routing with the app’s real route table', () => {
  const tools = [
    '/report?section=listing', '/listing', '/products', '/insights', '/compliance', '/compare',
    '/ask', '/translate', '/image?mode=scene', '/brand-operations', '/certificates',
    '/sales-forecast', '/warehouse-risk',
  ]
  const homes = ['/', '/home#home-tools']
  const excluded = ['/plans', '/admin']
  const details = [
    '/report/project-1', '/report/project-1/listing', '/projects/project-1',
    '/drafts', '/sales-forecast/opportunity/example', '/settings', '/help', '/account', '/unrecognized',
  ]
  const effect = (from: string, to: string) => routeEffect(router.resolve(to), router.resolve(from))

  it.each([...tools, '/workspace'])('both home aliases enter and return from %s', tool => {
    for (const home of homes) {
      expect(effect(home, tool)).toBe('tool')
      expect(effect(tool, home)).toBe('home')
    }
  })

  it.each(excluded)('%s skips the full-page transition in both directions', path => {
    for (const other of [...homes, ...tools, ...excluded, ...details, '/workspace']) {
      expect(effect(other, path)).toBe('none')
      expect(effect(path, other)).toBe('none')
    }
  })

  it('keeps workspace navigation instant outside the portal', () => {
    for (const other of [...tools, ...details, '/workspace#home-workspace']) {
      expect(effect('/workspace', other)).toBe('none')
      expect(effect(other, '/workspace')).toBe('none')
    }
  })

  it('never treats an anchor, a nested detail page or a tool switch as a home ↔ tool pair', () => {
    expect(effect('/', '/home#home-tools')).toBe('none')
    expect(effect('/home', '/home#home-tools')).toBe('none')
    for (const home of homes) for (const path of details) {
      expect(effect(home, path)).toBe('page')
      expect(effect(path, home)).toBe('page')
    }
    for (const from of tools) for (const to of tools) {
      expect(['none', 'hub']).toContain(effect(from, to))
    }
    expect(effect('/products', '/listing')).toBe('hub')
    expect(effect('/listing', '/image')).toBe('none')
  })
})

describe('Glacier Flow fail-open behavior', () => {
  const original = Object.getOwnPropertyDescriptor(Element.prototype, 'animate')
  const setAnimate = (value: unknown) => Object.defineProperty(Element.prototype, 'animate', { configurable: true, value })
  beforeEach(() => {
    vi.useFakeTimers()
    vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
  })
  afterEach(() => {
    window.dispatchEvent(new Event('pagehide'))
    if (original) Object.defineProperty(Element.prototype, 'animate', original)
    else Reflect.deleteProperty(Element.prototype, 'animate')
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('does not create a blocking layer if motion is disabled, hidden, or unsupported', () => {
    setAnimate(undefined)
    expect(startGlacierFlow('home', vi.fn())).toBeUndefined()
    const animate = vi.fn()
    setAnimate(animate)
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
    expect(startGlacierFlow('tool', vi.fn())).toBeUndefined()
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
    vi.stubGlobal('matchMedia', () => ({ matches: true }))
    expect(startGlacierFlow('tool', vi.fn())).toBeUndefined()
    expect(animate).not.toHaveBeenCalled()
    expect(document.querySelector('.glacier-flow')).toBeNull()
  })

  it('clears the first animation if the second animation cannot start', () => {
    const first = { finished: new Promise<void>(() => {}), cancel: vi.fn() }
    setAnimate(vi.fn().mockReturnValueOnce(first).mockImplementationOnce(() => { throw Error('animation unavailable') }))
    const finished = vi.fn()
    expect(startGlacierFlow('tool', finished)).toBeUndefined()
    expect(first.cancel).toHaveBeenCalledOnce()
    expect(finished).toHaveBeenCalledOnce()
    expect(document.documentElement.dataset.glacierFlow).toBeUndefined()
    expect(document.querySelector('.glacier-flow')).toBeNull()
  })

  it.each(['deadline', 'pagehide', 'visibilitychange', 'cancel'])('releases a stalled cover on %s, exactly once', async event => {
    const cancel = vi.fn()
    setAnimate(() => ({ finished: new Promise<void>(() => {}), cancel }))
    const finished = vi.fn()
    const motion = startGlacierFlow('home', finished)!
    expect(document.documentElement.dataset.glacierFlow).toBe('home')
    expect(document.querySelector('.glacier-flow')?.getAttribute('aria-hidden')).toBe('true')
    if (event === 'deadline') vi.advanceTimersByTime(800)
    else if (event === 'cancel') motion.cancel()
    else if (event === 'pagehide') window.dispatchEvent(new Event(event))
    else document.dispatchEvent(new Event(event))
    await motion.covered
    motion.cancel()
    motion.reveal()
    vi.runAllTimers()
    expect(cancel).toHaveBeenCalledTimes(2)
    expect(finished).toHaveBeenCalledOnce()
    expect(document.querySelector('.glacier-flow')).toBeNull()
    expect(document.documentElement.dataset.glacierFlow).toBeUndefined()
  })

  it('bounds a stalled route guard at the 360ms cover budget and cleans up the 440ms reveal', async () => {
    const cancel = vi.fn()
    const animate = vi.fn((frames: Keyframe[], options: KeyframeAnimationOptions) => ({
      frames, options, finished: new Promise<void>(() => {}), cancel,
    }))
    setAnimate(animate)
    const done = vi.fn()
    const motion = startGlacierFlow('tool', done)!
    const released = vi.fn()
    void motion.covered.then(released)
    await vi.advanceTimersByTimeAsync(359)
    expect(released).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(released).toHaveBeenCalledOnce()
    const layer = document.querySelector<HTMLElement>('.glacier-flow')!
    expect(layer.dataset.phase).toBe('covered')
    expect(Array.from(layer.children, bank => (bank as HTMLElement).style.transform)).toEqual([
      expect.stringContaining('-25%'), expect.stringContaining('31%'),
    ])
    motion.reveal()
    motion.reveal()
    expect(layer.dataset.phase).toBe('revealing')
    expect(animate.mock.calls.map(([, options]) => Number(options.duration) + Number(options.delay)))
      .toEqual([360, 360, 440, 440])
    await vi.advanceTimersByTimeAsync(439)
    expect(done).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(done).toHaveBeenCalledOnce()
    expect(cancel).toHaveBeenCalledTimes(4)
    expect(layer.isConnected).toBe(false)
    expect(vi.getTimerCount()).toBe(0)
  })

  it('a cancelled cover promise cannot cancel the new reveal or the next navigation', async () => {
    setAnimate(() => {
      let reject!: (error: Error) => void
      const finished = new Promise<void>((_resolve, fail) => { reject = fail })
      return { finished, cancel: () => reject(new Error('old animation stopped')) }
    })
    const done = vi.fn()
    const first = startGlacierFlow('home', done)!
    vi.advanceTimersByTime(360)
    await first.covered
    first.reveal()
    await vi.advanceTimersByTimeAsync(1)
    expect(document.querySelector<HTMLElement>('.glacier-flow')?.dataset.phase).toBe('revealing')
    expect(done).not.toHaveBeenCalled()
    first.cancel()
    const second = startGlacierFlow('tool', done)!
    first.reveal()
    first.cancel()
    await vi.advanceTimersByTimeAsync(1)
    expect(document.documentElement.dataset.glacierFlow).toBe('tool')
    expect(document.querySelectorAll('.glacier-flow')).toHaveLength(1)
    expect(done).toHaveBeenCalledOnce()
    second.cancel()
    expect(done).toHaveBeenCalledTimes(2)
    expect(vi.getTimerCount()).toBe(0)
  })

  it.each(['covering', 'covered', 'revealing'])('honors reduced motion immediately while %s', async phase => {
    const media = Object.assign(new EventTarget(), { matches: false })
    vi.stubGlobal('matchMedia', () => media)
    const done = vi.fn()
    setAnimate(() => ({ finished: new Promise<void>(() => {}), cancel: vi.fn() }))
    const motion = startGlacierFlow('tool', done)!
    if (phase !== 'covering') vi.advanceTimersByTime(360)
    if (phase === 'revealing') motion.reveal()
    expect(document.querySelector<HTMLElement>('.glacier-flow')?.dataset.phase).toBe(phase)
    media.matches = true
    media.dispatchEvent(new Event('change'))
    await motion.covered
    motion.reveal()
    expect(done).toHaveBeenCalledOnce()
    expect(document.querySelector('.glacier-flow')).toBeNull()
    expect(vi.getTimerCount()).toBe(0)
  })
})
