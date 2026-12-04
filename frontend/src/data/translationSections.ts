export interface TranslationSection {
  lang: string
  body: string
  zh: string
}

/** 每节由目标语言标题和可选的「中文对照」组成。 */
export function parseTranslationSections(markdown: string): TranslationSection[] {
  const sections: { lang: string; lines: string[] }[] = []
  let current: { lang: string; lines: string[] } | undefined
  for (const line of markdown.split(/\r?\n/)) {
    const heading = /^##\s+(.+?)\s*$/.exec(line)
    if (heading) {
      current = { lang: heading[1].trim(), lines: [] }
      sections.push(current)
    } else {
      current?.lines.push(line)
    }
  }
  return sections.map(({ lang, lines }) => {
    const zhAt = lines.findIndex((line) => /^###\s*中文对照\s*$/.test(line))
    return {
      lang,
      body: (zhAt >= 0 ? lines.slice(0, zhAt) : lines).join('\n').trim(),
      zh: zhAt >= 0 ? lines.slice(zhAt + 1).join('\n').trim() : '',
    }
  })
}
