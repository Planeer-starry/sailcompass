import type { TaskLite } from '@/api/endpoints/tasks'

export function workspaceDate(value: number) {
  const date = new Date(value < 1e12 ? value * 1000 : value)
  return Number.isFinite(date.getTime()) ? date.toLocaleString('zh-CN', { dateStyle: 'short', timeStyle: 'short' }) : '时间未提供'
}

const taskStates = {
  queued: ['等待执行', 'neutral'], pending: ['等待执行', 'neutral'],
  running: ['执行中', 'info'], done: ['已完成', 'success'], failed: ['执行失败', 'danger'],
} as const

export function workspaceTaskState({ status }: Pick<TaskLite, 'status'>) {
  return Object.prototype.hasOwnProperty.call(taskStates, status)
    ? taskStates[status as keyof typeof taskStates]
    : ['状态待更新', 'neutral'] as const
}

export function projectImageKey(owner: string, reportId: string) {
  return 'sailcompass:project-images:' + encodeURIComponent(owner) + ':' + encodeURIComponent(reportId)
}

export function readProjectImages(owner: string, reportId: string): number[] {
  try {
    const values: unknown = JSON.parse(localStorage.getItem(projectImageKey(owner, reportId)) || '[]')
    return Array.isArray(values) ? values.filter((id): id is number => Number.isSafeInteger(id) && id > 0) : []
  } catch {
    return []
  }
}

export function linkProjectImages(owner: string, reportId: string, ids: number[]) {
  const linked = new Set([...ids, ...readProjectImages(owner, reportId)])
  localStorage.setItem(projectImageKey(owner, reportId), JSON.stringify([...linked].slice(0, 60)))
}

