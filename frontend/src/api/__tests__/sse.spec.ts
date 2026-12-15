import { describe, expect, it, vi } from 'vitest'
import { readSse } from '@/api/sse'

describe('readSse', () => {
  it('报告流忽略重复序号，缺号时请求重新同步，重连从 1 重新开始', async () => {
    const frames = (...ids: number[]) => new ReadableStream<Uint8Array>({
      start(controller) {
        for (const id of ids) controller.enqueue(new TextEncoder().encode(`id: ${id}\nevent: status\ndata: ${id}\n\n`))
        controller.close()
      },
    })
    const onEvent = vi.fn()
    await expect(readSse(frames(1, 1, 2, 4), onEvent, { numbered: true })).rejects.toThrow('Missing task event')
    await readSse(frames(1), onEvent, { numbered: true })
    expect(onEvent.mock.calls).toEqual([['status', 1], ['status', 2], ['status', 1]])
  })

  it('保留跨网络分片的中文、表情、CRLF 和多行 JSON', async () => {
    const input = ': ping\r\n\r\nevent: section_delta\r\ndata: {"text":\r\ndata: "市场🌏"}\r\n\r\n'
    const bytes = new TextEncoder().encode(input)
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        for (const byte of bytes) controller.enqueue(Uint8Array.of(byte))
        controller.close()
      },
    })
    const onEvent = vi.fn()

    await readSse(stream, onEvent)

    expect(onEvent.mock.calls).toEqual([['section_delta', { text: '市场🌏' }]])
  })

  it('接收终态后取消连接并忽略后续帧', async () => {
    const cancel = vi.fn()
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode('event: done\ndata: {}\n\nevent: extra\ndata: {}\n\n'))
      },
      cancel,
    })
    const onEvent = vi.fn(() => false)

    await readSse(stream, onEvent)

    expect(onEvent.mock.calls).toEqual([['done', {}]])
    expect(cancel).toHaveBeenCalledOnce()
    expect(stream.locked).toBe(false)
  })
})
