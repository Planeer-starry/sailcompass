import { lexer, type Tokens } from 'marked'
import type { ProjectOperation } from '@/api/endpoints/projects'

export type MarketingEntry = { period: string; channel: string; content: string; format: string }
const periodPattern = /^(?:\*\*)?((?:第\s*[0-9一二三四五六七八九十]+\s*(?:天|周|阶段)|\d{4}-\d{1,2}-\d{1,2})(?:[（(][^）)]+[）)])?)\s*[:：]?\s*(?:\*\*)?\s*[:：]?\s*(.+)$/s

function scheduleEntry(text: string, channel: string): MarketingEntry[] {
  const match = text.trim().match(periodPattern)
  return match ? [{ period: match[1], content: match[2], channel, format: '' }] : []
}

/** Parse only actual dates/periods. A plan with weekly actions stays weekly. */
export function marketingCalendar(markdown: string, channel: string): MarketingEntry[] {
  return lexer(markdown).flatMap(token => {
    if (token.type === 'list') return token.items.flatMap((item: Tokens.ListItem) => scheduleEntry(item.text, channel))
    if (token.type === 'paragraph') return token.text.split('\n').flatMap((line: string) => scheduleEntry(line, channel))
    if (token.type !== 'table') return []
    const table = token as Tokens.Table
    const headers = table.header.map(cell => cell.text.trim())
    const date = headers.findIndex(text => /日期|时间|周期|阶段|天数|日程/.test(text))
    const topic = headers.findIndex(text => /主题|选题|行动|任务|^内容$/.test(text))
    const target = headers.findIndex(text => /渠道|平台/.test(text))
    const format = headers.findIndex(text => /类型|形式/.test(text))
    return table.rows.flatMap(row => {
      if (date < 0 || topic < 0) return scheduleEntry(row.map(cell => cell.text).join(' '), channel)
      const period = row[date]?.text.trim()
      const content = row[topic]?.text.trim()
      if (!period || !content) return []
      return [{ period, content, channel: row[target]?.text.trim() || channel, format: row[format]?.text.trim() || '' }]
    })
  })
}

export function operationFields(entry: MarketingEntry): Pick<ProjectOperation, 'title' | 'day' | 'channel'> {
  const title = [entry.format, entry.content].filter(Boolean).join(' · ')
  return { title, day: entry.period, channel: entry.channel }
}

export function operationFor(entry: MarketingEntry, operations: ProjectOperation[]) {
  const fields = operationFields(entry)
  return operations.find(op => op.title === fields.title && op.day === fields.day && op.channel === fields.channel)
}

export function calendarRequest(now = new Date()) {
  const today = [now.getFullYear(), String(now.getMonth() + 1).padStart(2, '0'), String(now.getDate()).padStart(2, '0')].join('-')
  return '请在按周期行动清单中，从 ' + today + ' 起按日规划 30 天，按「日期（YYYY-MM-DD）|发布渠道|内容主题|内容类型」输出 Markdown 表格，仅作建议，不得声称已执行。'
}
