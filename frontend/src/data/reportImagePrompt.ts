import { marked, type Tokens } from 'marked'
import type { Task } from '@/api/endpoints/tasks'

const SELLING_POINTS_HEADING = /^(五点描述|五点卖点|核心卖点|主要卖点|产品卖点|商品卖点|卖点)(?:[：:（(].*)?$/
const MAX_PROMPT_CHARS = 900

function plainText(markdown: string): string {
  return markdown
    .replace(/![[^]]*]\([^)]+\)/g, '')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/<[^>]+>/g, '')
    .replace(/[\x60*_~]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function listingPoints(listing: string): string[] {
  let level: number | undefined
  const points: string[] = []
  for (const token of marked.lexer(listing)) {
    if (token.type === 'heading') {
      const heading = token as Tokens.Heading
      if (level !== undefined && heading.depth <= level) {
        if (points.length) break
        level = undefined
      }
      const title = plainText(heading.text).replace(/^\d+[.、)）]\s*/, '')
      if (level === undefined && SELLING_POINTS_HEADING.test(title)) level = heading.depth
    } else if (token.type === 'list' && level !== undefined) {
      points.push(...(token as Tokens.List).items.map((item) => plainText(item.text)).filter(Boolean))
    }
  }
  return [...new Set(points)].slice(0, 5)
}

export function reportImagePrompt(task: Task): { description: string; from: 'listing' | 'input' | null } {
  const points = task.demo ? [] : listingPoints(task.sections?.listing || '')
  if (points.length) {
    const description = points.map((point) => `- ${point}`).join('\n').slice(0, MAX_PROMPT_CHARS)
    return { description, from: 'listing' }
  }
  const input = task.info.selling_points?.trim().slice(0, MAX_PROMPT_CHARS) ?? ''
  return { description: input, from: input ? 'input' : null }
}

export function assistantImageDraft(task: Task, market: string) {
  const source = reportImagePrompt(task)
  // Avoid treating a demo insight or an analysis of another market as evidence.
  const insight = !task.demo && (!market || market === task.info.market)
    ? plainText(task.sections?.insight || '').replace(/^#+\s*/, '').slice(0, 260) : ''
  const description = [
    market && '目标市场：' + market,
    source.description.slice(0, 650),
    insight && '市场分析摘录（仅供构图参考）：' + insight,
  ].filter(Boolean).join('\n')
  return { ...source, description }
}
