export const settingsLink = { to: '/settings', label: '设置', icon: 'settings' } as const
export const plansLink = { to: '/plans', label: '专业版', icon: 'spark' } as const
export const skillsLink = { to: '/settings/skills', label: '项目 Skill', icon: 'book' } as const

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
      { to: '/warehouse-risk', label: '仓库风险', icon: 'box' },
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

export function isReportDetail(link: string, path?: string, section?: unknown): boolean {
  if (path === '/report' || path === '/drafts') return link === '/products'
  if (!path?.startsWith('/report/')) return false
  const destination = section === 'insight' ? '/insights' : section === 'listing' ? '/listing'
    : section === 'compliance' ? '/compliance' : '/products'
  return link === destination || link === '/report'
}

export function opensAssistant(event: MouseEvent, destination: string): boolean {
  if (destination !== '/ask' || event.button !== 0 || event.defaultPrevented
      || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false
  event.preventDefault()
  return true
}
