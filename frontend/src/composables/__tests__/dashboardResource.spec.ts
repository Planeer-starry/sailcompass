import { mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { useDashboardResource } from '../useDashboardResource'

afterEach(() => vi.useRealTimers())

it('超时结束骨架状态并允许重试，即使旧读取没有响应或后来成功', async () => {
  vi.useFakeTimers()
  let finishOldRequest!: (value: string) => void
  const read = vi.fn<(signal: AbortSignal) => Promise<string>>()
    .mockImplementationOnce(() => new Promise((resolve) => { finishOldRequest = resolve }))
    .mockResolvedValueOnce('新的读数')
  let resource!: ReturnType<typeof useDashboardResource<string>>
  const view = mount(defineComponent({
    setup() {
      resource = useDashboardResource(read)
      return () => h('div')
    },
  }))

  try {
    const firstLoad = resource.load()
    expect(resource.loading.value).toBe(true)
    await vi.advanceTimersByTimeAsync(8_000)
    await firstLoad
    expect(read.mock.calls[0][0].aborted).toBe(true)
    expect(resource.loading.value).toBe(false)
    expect(resource.error.value).toBe(true)

    await resource.load()
    finishOldRequest('过期读数')
    expect(resource.data.value).toBe('新的读数')
    expect(resource.error.value).toBe(false)
  } finally {
    view.unmount()
  }
})
