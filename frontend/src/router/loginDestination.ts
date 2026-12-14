import type { RouteLocationNormalized, RouteLocationResolved, Router } from 'vue-router'

export const entryOptions = [
  { value: 'home', label: '首页' },
  { value: 'workspace', label: 'AI 工作台' },
  { value: 'last', label: '上次访问的页面' },
] as const

type EntryPreference = typeof entryOptions[number]['value']
const preferenceKey = (owner: string) => `sailcompass:entry-page:${encodeURIComponent(owner)}`
const previousKey = (owner: string) => `sailcompass:last-page:${encodeURIComponent(owner)}`

export function readEntryPreference(owner: string): EntryPreference {
  try {
    const value = localStorage.getItem(preferenceKey(owner))
    return value === 'workspace' || value === 'last' ? value : 'home'
  } catch { return 'home' }
}

export function saveEntryPreference(owner: string, value: string): boolean {
  if (!entryOptions.some(option => option.value === value)) return false
  try {
    localStorage.setItem(preferenceKey(owner), value)
    return true
  } catch { return false }
}

function isWorkspacePage(route: Pick<RouteLocationResolved, 'meta' | 'name'>): boolean {
  return route.meta.glacierTool === true || [
    'UserHome', 'AiWorkspace', 'ProductOverview', 'MarketInsights', 'ComplianceOverview',
    'ProductProject', 'Report', 'ReportSection', 'ReportDrafts', 'SelectionOpportunity', 'MarketResearchProduct',
  ].some(name => name === route.name)
}

export function rememberWorkspacePage(owner: string, route: RouteLocationNormalized): void {
  if (!isWorkspacePage(route)) return
  try { localStorage.setItem(previousKey(owner), route.path) } catch { /* Storage is optional. */ }
}

export function loginDestination(owner: string, router: Router) {
  const preference = readEntryPreference(owner)
  if (preference === 'workspace') return { name: 'AiWorkspace' }
  if (preference === 'last') {
    try {
      const path = localStorage.getItem(previousKey(owner))
      if (path && /^\/(?!\/)[^?#\\]*$/u.test(path) && isWorkspacePage(router.resolve(path))) return path
    } catch { /* Use the default destination. */ }
  }
  return { name: 'UserHome' }
}
