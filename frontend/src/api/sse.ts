/** Consume UTF-8 SSE until EOF or until the caller handles a terminal event. */
export async function readSse(
  stream: ReadableStream<Uint8Array>,
  onEvent: (type: string, data: unknown) => boolean | void,
  options: { numbered?: boolean } = {},
): Promise<void> {
  const reader = stream.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let type = 'message'
  let data: string[] = []
  let sequence = 0
  let id: number | undefined

  try {
    while (true) {
      const chunk = await reader.read()
      buffer += decoder.decode(chunk.value, { stream: !chunk.done })
      const lines = /\r\n|[\r\n]/g
      let start = 0
      for (let match = lines.exec(buffer); match; match = lines.exec(buffer)) {
        if (!chunk.done && match[0] === '\r' && lines.lastIndex === buffer.length) break
        const line = buffer.slice(start, match.index)
        start = lines.lastIndex
        if (!line) {
          if (data.length && (id === undefined || id > sequence)) {
            if (id !== undefined) {
              if (!Number.isSafeInteger(id) || id !== sequence + 1) throw new Error('Missing task event')
              sequence = id
            }
            if (onEvent(type, JSON.parse(data.join('\n'))) === false) return
          }
          id = undefined
          type = 'message'
          data = []
          continue
        }
        const colon = line.indexOf(':')
        const field = colon < 0 ? line : line.slice(0, colon)
        const value = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '')
        if (field === 'event') type = value || 'message'
        if (field === 'data') data.push(value)
        if (field === 'id' && options.numbered && /^\d+$/.test(value)) id = Number(value)
      }
      buffer = buffer.slice(start)
      if (chunk.done) return
    }
  } finally {
    void reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
