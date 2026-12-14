import { workspaceIcons as icons } from './workspaceIcons'

export const reportEntries = [
  { label: '产品分析', icon: icons.product, to: '/products', keywords: '产品 商品 报告 工具' },
  { label: '市场调研', icon: icons.insights, to: '/insights', keywords: '市场洞察 分析 趋势 类目' },
  { label: 'Listing 优化', icon: icons.listing, to: '/listing', keywords: '上架 商品详情 文案' },
  { label: '合规检测', icon: icons.compliance, to: '/compliance', keywords: '风险 合规 认证' },
  { label: '竞品分析', icon: icons.compare, to: '/compare', keywords: '竞品 对比' },
  { label: '品牌运营', icon: icons.brand, to: '/brand-operations', keywords: '品牌 定位 内容 营销 计划 Agent' },
  { label: '证书核验', icon: icons.certificates, to: '/certificates', keywords: '证书 真伪 有效期 认证 FCC CE UL CCC RoHS' },
  { label: '合规变化 Agent', icon: 'shield', to: '/settings/compliance-watch', keywords: '认证变化 合规条目 知识库 Skill 更新' },
] as const

export const reportHubLinks = reportEntries.slice(1, 4)

export function displayTime(iso: string): string {
  const date = new Date(iso)
  return Number.isFinite(date.getTime()) ? new Intl.DateTimeFormat('zh-CN', {
    month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit',
  }).format(date) : ''
}
