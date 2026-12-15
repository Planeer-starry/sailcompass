import { effectScope, ref } from 'vue'
import { expect, it, vi } from 'vitest'
import { useTaskStream } from '@/composables/useTaskStream'

const { stream, snapshot } = vi.hoisted(() => ({ stream: vi.fn(), snapshot: vi.fn() }))
vi.mock('@/api/client', () => ({ get: stream, ApiError: Error }))
vi.mock('@/api/endpoints/tasks', () => ({ getTask: snapshot }))

it('断线后同步快照，按 1/2/4 秒重连，耗尽次数后只轮询，终态自动停止', async () => {
  vi.useFakeTimers()
  const scope = effectScope()
  try {
    stream.mockRejectedValue(new Error('offline'))
    snapshot.mockResolvedValue({ task: { status: 'running' } })
    scope.run(() => useTaskStream(ref('a')))
    await vi.advanceTimersByTimeAsync(0)
    expect(snapshot).toHaveBeenCalledTimes(1)
    for (const [index, wait] of [1000, 2000, 4000].entries()) {
      await vi.advanceTimersByTimeAsync(wait)
      expect(stream).toHaveBeenCalledTimes(index + 2)
    }
    await vi.advanceTimersByTimeAsync(10000)
    expect(stream).toHaveBeenCalledTimes(4)
    snapshot.mockResolvedValue({ task: { status: 'done' } })
    await vi.advanceTimersByTimeAsync(1500)
    expect(vi.getTimerCount()).toBe(0)
  } finally {
    scope.stop()
    vi.useRealTimers()
  }
})
