export const settingsLink = { to: '/settings', label: '设置', icon: 'settings' } as const

export const navGroups = [
  {
    links: [
      { to: '/', label: '首页', icon: 'home' },
      { to: '/report', label: '报告工作台', icon: 'report' },
    ],
  },
  {
    label: '出海工具',
    links: [
      { to: '/ask', label: '小罗盘', icon: 'chat' },
      { to: '/compare', label: '竞品对比', icon: 'compare' },
      { to: '/sales-forecast', label: '销量预测', icon: 'insight' },
      { to: '/translate', label: '多语翻译', icon: 'translate' },
      { to: '/image', label: '智能生图', icon: 'image' },
      { to: '/brand-operations', label: '品牌运营', icon: 'spark' },
      { to: '/certificates', label: '证书核验', icon: 'shield' },
    ],
  },
  {
    label: '支持',
    links: [
      { to: '/help', label: '使用帮助', icon: 'book' },
      { to: '/about', label: '罗盘介绍', icon: 'info' },
      settingsLink,
    ],
  },
] as const

export function isReportDetail(link: string, path?: string): boolean {
  return link === '/report' && Boolean(path?.startsWith('/report/'))
}

export function opensAssistant(event: MouseEvent, destination: string): boolean {
  if (destination !== '/ask' || event.button !== 0 || event.defaultPrevented
      || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false
  event.preventDefault()
  return true
}
