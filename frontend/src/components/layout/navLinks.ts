import { workspaceIcons as icons } from '@/data/workspaceIcons'

export const settingsLink = { to: '/settings', label: '设置', icon: icons.settings } as const
export const plansLink = { to: '/plans', label: '专业版', icon: icons.plans } as const
export const skillsLink = { to: '/settings/skills', label: '项目 Skill', icon: icons.skills } as const
export const homeLink = { to: '/home', label: '首页', icon: icons.home } as const
export const aiWorkspaceLink = { to: '/workspace', label: 'AI 工作台', icon: 'tools' } as const
export const reportWorkbenchLink = { to: '/report', label: '报告工作台', icon: icons.report } as const

export const navGroups = [
  {
    links: [
      homeLink,
      aiWorkspaceLink,
      reportWorkbenchLink,
    ],
  },
  {
    label: '出海工具',
    links: [
      { to: '/ask', label: '小罗盘', icon: icons.ask },
      { to: '/compare', label: '竞品分析', icon: icons.compare },
      { to: '/sales-forecast', label: '智能选品与销量预测', icon: icons.forecast },
      { to: '/warehouse-risk', label: '仓库风险', icon: icons.warehouse },
      { to: '/translate', label: '多语言翻译', icon: icons.translate },
      { to: '/image', label: '智能生图', icon: icons.image },
      { to: '/brand-operations', label: '品牌运营', icon: icons.brand },
      { to: '/certificates', label: '证书核验', icon: icons.certificates },
    ],
  },
  {
    label: '支持',
    links: [
      { to: '/help', label: '使用帮助', icon: icons.help },
      { to: '/about', label: '罗盘介绍', icon: icons.about },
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
