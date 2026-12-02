import type { TaskSection } from '@/api/endpoints/tasks'

export const reportEntries = [
  { label: '产品分析', icon: 'report', to: '/products', keywords: '产品 商品 报告 工具' },
  { label: '市场洞察', icon: 'insight', to: '/insights', keywords: '分析 趋势 类目' },
  { label: 'Listing 优化', icon: 'edit', to: '/listing', keywords: '上架 商品详情 文案' },
  { label: '合规检测', icon: 'shield', to: '/compliance', keywords: '风险 合规 认证' },
  { label: '竞品分析', icon: 'compare', to: '/compare', keywords: '竞品 对比' },
  { label: '品牌运营', icon: 'spark', to: '/brand-operations', keywords: '品牌 定位 内容 营销 计划 Agent' },
  { label: '证书核验', icon: 'shield', to: '/certificates', keywords: '证书 真伪 有效期 认证 FCC CE UL CCC RoHS' },
] as const

export const reportHubLinks = reportEntries.slice(1, 4)

export function reportSection(value: unknown): TaskSection | undefined {
  return value === 'insight' || value === 'listing' || value === 'compliance' || value === 'quality' ? value : undefined
}

export function displayTime(iso: string): string {
  const date = new Date(iso)
  return Number.isFinite(date.getTime()) ? new Intl.DateTimeFormat('zh-CN', {
    month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit',
  }).format(date) : ''
}
