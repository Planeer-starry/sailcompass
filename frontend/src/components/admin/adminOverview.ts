import type { AdminOverview } from '@/api/endpoints/admin'
import type { HealthResponse } from '@/api/endpoints/health'
import { adminTime } from './adminDisplay'

/** Keep valid metrics when a single field is missing. Never coerce null, false or '' to 0. */
export function isAdminCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

export const overviewFields = [
  { key: 'accounts', label: '账号总数', icon: 'user', note: '含管理员和停用账号' },
  { key: 'active_pro', label: '有效专业版', icon: 'star', note: '启用且权益未到期' },
  { key: 'tasks_24h', label: '近 24 小时任务', icon: 'bars', note: '不含演示任务' },
  { key: 'failed_tasks_24h', label: '近 24 小时失败任务', icon: 'alert', note: '同批任务的失败数' },
] as const

export function overviewMetrics(overview: AdminOverview | null) {
  return overviewFields.map(field => {
    const count = overview?.[field.key]
    const value = isAdminCount(count) ? count : null
    let note: string = value === null ? '暂不可用' : field.note
    if (field.key === 'failed_tasks_24h' && value !== null && isAdminCount(overview?.tasks_24h)) {
      if (value > overview.tasks_24h) note = '计数不一致，请刷新核对'
      else if (overview.tasks_24h === 0) note = '近 24 小时暂无任务'
      else if (value === 0) note = '暂无失败记录'
    }
    return { ...field, value, note, warn: field.key === 'failed_tasks_24h' && value !== null && value > 0 }
  })
}

/** Both admin counts use the server's timestamp, never the browser's current time. */
export function overviewTime(updatedAt: unknown): string {
  if (typeof updatedAt !== 'string' || !/(?:Z|[+-]\d{2}:\d{2})$/.test(updatedAt)) return ''
  const formatted = adminTime(updatedAt)
  return formatted === '—' ? '' : formatted
}

export function modelCount(health: HealthResponse | null): number | null {
  const configured = (['text', 'vision', 'image'] as const).map(key => health?.models?.[key]?.configured)
  return configured.every(value => typeof value === 'boolean') ? configured.filter(Boolean).length : null
}

/** The endpoint returns one Beijing calendar day per bucket, including days with zero tasks. */
export function taskSeries(rows: { date: string; count: number }[], days: number) {
  if (!Array.isArray(rows) || !rows.length || rows.length !== days) throw new Error('Incomplete task activity')
  let last: number | undefined
  let total = 0
  let peak = 0
  const points = rows.map(row => {
    const date = row?.date
    const millis = Date.parse(date)
    if (!isAdminCount(row?.count) || !Number.isFinite(millis)
      || new Date(millis).toISOString().slice(0, 10) !== date
      || (last !== undefined && millis - last !== 86_400_000)) {
      throw new Error('Invalid task activity')
    }
    last = millis
    total += row.count
    peak = Math.max(peak, row.count)
    return { date, value: row.count }
  })
  if (!Number.isSafeInteger(total)) throw new Error('Invalid task total')
  return { points, total, peak }
}
