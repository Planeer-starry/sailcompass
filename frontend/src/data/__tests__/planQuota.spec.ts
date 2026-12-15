import { describe, expect, it } from 'vitest'
import { quotaExhausted, quotaSummary, unlockedFeatureLabels, type PlanQuota, type PlanQuotaLimits } from '@/data/planQuota'

const BASIC: PlanQuotaLimits = {
  projects: 10, analyses_per_month: 30, images_per_month: 30,
  retention_days: 30, advanced_models: false, batch_analysis: false, seats: 1,
}
const TEAM: PlanQuotaLimits = {
  projects: 500, analyses_per_month: 1500, images_per_month: 3000,
  retention_days: 1095, advanced_models: true, batch_analysis: true, seats: 10,
}

const QUOTA: PlanQuota = {
  tier: 'basic', name: '基础版', limits: BASIC,
  usage: { projects: 3, analyses_this_month: 5, images_this_month: 30 },
  remaining: { projects: 7, analyses_this_month: 25, images_this_month: 0 },
  expires_at: null,
}

describe('会员额度展示（M51）', () => {
  it('按等级 limits 列出已解锁能力；不虚标高级能力', () => {
    expect(unlockedFeatureLabels(BASIC)).toEqual(['AI 四 Agent 分析', '合规检测', '智能生图'])
    const team = unlockedFeatureLabels(TEAM)
    expect(team).toContain('高级模型选择')
    expect(team).toContain('批量分析')
    expect(team).toContain('团队席位 10（规划）')
    expect(unlockedFeatureLabels(null)).toEqual([])
  })

  it('剩余额度文案来自后端数字（剩余/总额），不用前端估算', () => {
    expect(quotaSummary(QUOTA)).toEqual({
      projects: '商品项目 3 / 10',
      analyses: '本月 AI 分析剩余 25 / 30 次',
      images: '本月生图剩余 0 / 30 张',
    })
    expect(quotaSummary(null)).toBeNull()
    expect(quotaSummary({ ...QUOTA, limits: undefined as unknown as PlanQuotaLimits })).toBeNull()
  })

  it('额度用尽时给出警告标识（剩余为 0 或更小）', () => {
    expect(quotaExhausted(QUOTA)).toBe(false)
    expect(quotaExhausted(QUOTA, 'images_this_month')).toBe(true)
    expect(quotaExhausted(QUOTA, 'analyses_this_month')).toBe(false)
    expect(quotaExhausted(null)).toBe(false)
    expect(quotaExhausted({ ...QUOTA, remaining: { ...QUOTA.remaining, projects: -1 } })).toBe(true)
  })
})
