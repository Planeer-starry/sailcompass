/**
 * M51 会员额度展示辅助（纯函数，便于单测）。
 * 后端 /api/v1/plans 的 quota 快照：tier / limits / usage / remaining。
 */

export interface PlanQuotaLimits {
  projects: number
  analyses_per_month: number
  images_per_month: number
  retention_days: number
  advanced_models: boolean
  batch_analysis: boolean
  seats: number
}

export interface PlanQuota {
  tier: string
  name: string
  limits: PlanQuotaLimits
  usage: { projects: number; analyses_this_month: number; images_this_month: number }
  remaining: { projects: number; analyses_this_month: number; images_this_month: number }
  expires_at?: number | null
}

/** 当前等级已解锁的能力标签（仅按后端 limits 如实展示，不含未实现能力）。 */
export function unlockedFeatureLabels(limits?: PlanQuotaLimits | null): string[] {
  if (!limits) return []
  const labels = ['AI 四 Agent 分析', '合规检测', '智能生图']
  if (limits.advanced_models) labels.push('高级模型选择')
  if (limits.batch_analysis) labels.push('批量分析')
  if (limits.seats > 1) labels.push(`团队席位 ${limits.seats}（规划）`)
  return labels
}

/** 首页会员条用的额度文案；缺少数据返回空串，不编造数字。 */
export function quotaSummary(quota?: PlanQuota | null): { projects: string; analyses: string; images: string } | null {
  if (!quota?.limits || !quota.remaining || !quota.usage) return null
  return {
    projects: `商品项目 ${quota.usage.projects} / ${quota.limits.projects}`,
    analyses: `本月 AI 分析剩余 ${quota.remaining.analyses_this_month} / ${quota.limits.analyses_per_month} 次`,
    images: `本月生图剩余 ${quota.remaining.images_this_month} / ${quota.limits.images_per_month} 张`,
  }
}

/** 额度是否已用尽（用于把文案标成警告色）。 */
export function quotaExhausted(quota?: PlanQuota | null, metric: 'projects' | 'analyses_this_month' | 'images_this_month' = 'projects'): boolean {
  if (!quota?.remaining) return false
  const value = quota.remaining[metric]
  return typeof value === 'number' && value <= 0
}
