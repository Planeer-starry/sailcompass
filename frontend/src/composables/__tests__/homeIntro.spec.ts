import { mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { provideHomeIntro } from '../useHomeIntro'

describe('首页入场', () => {
  const frames = new Map<number, FrameRequestCallback>()
  let nextFrame = 0
  let view: ReturnType<typeof mount> | undefined
  let intro: ReturnType<typeof provideHomeIntro>
  let preference: EventTarget & { matches: boolean }
  let hidden = false
  let readyState: DocumentReadyState = 'complete'

  function paint(at: number): void {
    const callbacks = [...frames.values()]
    frames.clear()
    for (const callback of callbacks) callback(at)
  }

  beforeEach(() => {
    vi.useFakeTimers()
    hidden = false
    readyState = 'complete'
    preference = Object.assign(new EventTarget(), { matches: false })
    vi.stubGlobal('matchMedia', () => preference)
    vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
      frames.set(++nextFrame, callback)
      return nextFrame
    })
    vi.stubGlobal('cancelAnimationFrame', (id: number) => frames.delete(id))
    vi.spyOn(document, 'hidden', 'get').mockImplementation(() => hidden)
    vi.spyOn(document, 'readyState', 'get').mockImplementation(() => readyState)
    view = mount(defineComponent({
      setup() {
        intro = provideHomeIntro()
        return () => h('div')
      },
    }))
  })

  afterEach(() => {
    view?.unmount()
    frames.clear()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('页面资源还在加载时也能入场，遇到掉帧后等待连续绘制', () => {
    readyState = 'loading'
    intro.play()
    expect(frames.size).toBe(1)
    for (const at of [20, 40, 1000, 1020, 1040, 1060, 1080]) paint(at)
    expect(intro.phase.value).toBe('waiting')
    paint(1100)
    expect(intro.phase.value).toBe('playing')
    vi.runAllTimers()
    expect(intro.phase.value).toBe('idle')
  })

  it('标签页隐藏或帧始终不稳定时结束入场等待', () => {
    hidden = true
    intro.play()
    vi.advanceTimersByTime(500)
    expect(intro.phase.value).toBe('idle')
    hidden = false
    document.dispatchEvent(new Event('visibilitychange'))
    expect(frames.size).toBe(0)

    intro.play()
    paint(20)
    paint(160)
    vi.advanceTimersByTime(500)
    expect(intro.phase.value).toBe('idle')
    expect(frames.size).toBe(0)
  })

  it('后台标签页不开始入场，切回后可以播放和重播', () => {
    hidden = true
    intro.play()
    expect(frames.size).toBe(0)
    hidden = false
    document.dispatchEvent(new Event('visibilitychange'))
    for (const at of [20, 40, 60, 80, 100, 120]) paint(at)
    expect(intro.phase.value).toBe('playing')
    intro.play()
    expect(intro.phase.value).toBe('waiting')
    intro.stop()
    expect(frames.size).toBe(0)
    expect(intro.phase.value).toBe('idle')
  })
})
