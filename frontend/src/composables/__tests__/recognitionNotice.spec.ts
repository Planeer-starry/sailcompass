import { effectScope, ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useRecognitionNotice } from '../useRecognitionNotice'
import { statusNotices } from '../useStatusNotices'

describe('识图等待提示', () => {
  let scope = effectScope()
  const busy = ref(false)

  beforeEach(() => {
    vi.useFakeTimers()
    busy.value = false
    scope = effectScope()
    scope.run(() => useRecognitionNotice(busy, '文档'))
  })

  afterEach(() => {
    scope.stop()
    vi.useRealTimers()
  })

  it('快速完成时不闪出提示', () => {
    busy.value = true
    vi.advanceTimersByTime(300)
    busy.value = false
    vi.runAllTimers()
    expect(statusNotices.value).toEqual([])
  })

  it('等待较久时出现，提示到时消失后任务仍在继续', () => {
    busy.value = true
    vi.advanceTimersByTime(900)
    expect(statusNotices.value.map(({ title }) => title)).toEqual(['正在识别文档'])
    vi.advanceTimersByTime(3600)
    expect(statusNotices.value).toEqual([])
    expect(busy.value).toBe(true)
  })

  it('结束任务或离开页面后清理提示及定时器', () => {
    busy.value = true
    vi.advanceTimersByTime(900)
    busy.value = false
    expect(statusNotices.value).toEqual([])
    busy.value = true
    scope.stop()
    vi.runAllTimers()
    expect(statusNotices.value).toEqual([])
  })
})
