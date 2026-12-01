/** Consume UTF-8 SSE until EOF or until the caller handles a terminal event. */
export async function readSse(
  stream: ReadableStream<Uint8Array>,
  onEvent: (type: string, data: unknown) => boolean | void,
): Promise<void> {
  const reader = stream.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let type = 'message'
  let data: string[] = []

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
          if (data.length && onEvent(type, JSON.parse(data.join('\n'))) === false) return
          type = 'message'
          data = []
          continue
        }
        const colon = line.indexOf(':')
        const field = colon < 0 ? line : line.slice(0, colon)
        const value = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '')
        if (field === 'event') type = value || 'message'
        if (field === 'data') data.push(value)
      }
      buffer = buffer.slice(start)
      if (chunk.done) return
    }
  } finally {
    void reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
