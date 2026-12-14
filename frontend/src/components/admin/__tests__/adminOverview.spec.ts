import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import AdminOverviewPanel from '../AdminOverviewPanel.vue'
import { isAdminCount, modelCount, overviewMetrics, overviewTime, taskSeries } from '../adminOverview'
import type { HealthResponse } from '@/api/endpoints/health'

const { overview, activity, audit, health, rules, skills } = vi.hoisted(() => ({
  overview: vi.fn(), activity: vi.fn(), audit: vi.fn(), health: vi.fn(), rules: vi.fn(), skills: vi.fn(),
}))
vi.mock('@/api/endpoints/admin', () => ({ getAdminOverview: overview, getAdminTaskActivity: activity, listAdmin: audit }))
vi.mock('@/api/endpoints/health', () => ({ getHealth: health }))
vi.mock('@/api/endpoints/complianceRules', () => ({ getRules: rules }))
vi.mock('@/api/endpoints/skills', () => ({ getSkills: skills }))

const snapshot = { accounts: 2, active_pro: 1, tasks_24h: 0, failed_tasks_24h: 0, updated_at: '2026-12-11T17:14:00Z' }
const series = (days: number, count = 0) => Array.from({ length: days }, (_, i) => ({
  date: new Date(Date.UTC(2026, 11, 13 - days + i)).toISOString().slice(0, 10), count,
}))

describe('后台数据口径', () => {
  it('缺值、非法值和非数字不得转为 0；未提供时区的时间不冒充统计时点', () => {
    for (const value of [false, null, undefined, '', '0', NaN, -1, 2.1, Infinity, Number.MAX_SAFE_INTEGER + 1]) {
      expect(isAdminCount(value)).toBe(false)
    }
    expect(isAdminCount(0)).toBe(true)
    expect(overviewTime('2026-12-12 01:14:00')).toBe('')
    expect(overviewTime(snapshot.updated_at)).toContain('01:14')
  })

  it('计数矛盾时保留原值，提示核对，不推导成功率', () => {
    const rows = overviewMetrics({ ...snapshot, failed_tasks_24h: 1 })
    expect(rows.map(row => row.value)).toEqual([2, 1, 0, 1])
    expect(rows[3].note).toContain('计数不一致')
    expect(rows[3].warn).toBe(true)
  })

  it('趋势要求连续且完整的北京时间自然日，不将缺失的日期或计数补成 0', () => {
    const rows = series(7)
    rows[1].count = 3
    rows[3].count = 5
    expect(taskSeries(rows, 7)).toMatchObject({ total: 8, peak: 5 })
    expect(() => taskSeries(rows.slice(1), 7)).toThrow()
    expect(() => taskSeries([rows[1], ...rows.slice(1)], 7)).toThrow()
    expect(() => taskSeries([{ date: '2026-02-30', count: 0 }], 1)).toThrow()
    expect(() => taskSeries([{ date: '2026-02-28', count: -1 }], 1)).toThrow()
  })

  it('残缺模型状态不得冒充已配置数量', () => {
    expect(modelCount(null)).toBeNull()
    expect(modelCount({ models: { vision: { configured: true } } } as HealthResponse)).toBeNull()
  })
})

describe('运营概览组件', () => {
  const render = () => mount(AdminOverviewPanel, { global: { stubs: { RouterLink: RouterLinkStub } } })
  let wrapper: ReturnType<typeof render>
  beforeEach(() => {
    vi.resetAllMocks()
    overview.mockResolvedValue(snapshot)
    activity.mockImplementation(async (days: number) => ({ points: series(days) }))
    audit.mockResolvedValue({ items: [], next_cursor: null })
    health.mockResolvedValue({ ok: true, models: { text: { configured: false }, vision: { configured: false }, image: { configured: false } } })
    rules.mockResolvedValue({ rules: [], can_edit: false })
    skills.mockResolvedValue({ total: 0 })
  })
  afterEach(() => wrapper?.unmount())

  it('首载骨架不显示假零；真实零、未监控、空目录和空审计分别表达', async () => {
    wrapper = render()
    expect(wrapper.findAll('.overview-metrics [data-skeleton]')).toHaveLength(8)
    expect(wrapper.find('.snapshot-time').exists()).toBe(false)
    await flushPromises()
    expect(wrapper.findAll('.overview-metrics dd').map(row => row.text())).toEqual(['2', '1', '0', '0'])
    expect(wrapper.text()).toContain('近 24 小时暂无任务')
    expect(wrapper.text()).toContain('该周期暂无真实报告任务')
    expect(wrapper.text()).toContain('已配置 0 / 3')
    expect(wrapper.text()).toContain('0 条规则 · 只读')
    expect(wrapper.text()).toContain('暂无管理活动')
    expect(wrapper.text()).not.toMatch(/100%|平台正常/)
    expect(wrapper.findAll('.not-monitored')).toHaveLength(3)
  })

  it('单项缺失只影响对应指标；模型字段、目录与审计读取异常不会伪装为空', async () => {
    overview.mockResolvedValue({ ...snapshot, active_pro: null, updated_at: undefined })
    health.mockResolvedValue({ ok: false, models: { image: null } })
    rules.mockResolvedValue({})
    skills.mockRejectedValue(new Error('internal-error-text'))
    audit.mockResolvedValue({})
    wrapper = render()
    await flushPromises()
    expect(wrapper.findAll('.overview-metrics dd').map(row => row.text())).toEqual(['2', '—', '0', '0'])
    expect(wrapper.text()).toContain('统计时间未提供')
    expect(wrapper.text()).toContain('响应异常')
    expect(wrapper.text()).toContain('状态未知')
    expect(wrapper.text()).toContain('规则数量暂不可用')
    expect(wrapper.text()).toContain('技能数量暂不可用')
    expect(wrapper.text()).toContain('无法读取最近操作')
    expect(wrapper.text()).not.toMatch(/暂无管理活动|internal-error-text/)
  })

  it('首次失败可以重试，非权限类刷新失败保留原时点和旧值；新快照不借用旧值', async () => {
    overview.mockRejectedValueOnce(new Error('offline'))
    wrapper = render()
    await flushPromises()
    expect(wrapper.text()).toContain('无法读取运营统计')
    expect(wrapper.find('.overview-metrics').exists()).toBe(false)
    await wrapper.get('.overview-summary .state-retry').trigger('click')
    await flushPromises()
    const previous = wrapper.get('.snapshot-time').text()
    overview.mockRejectedValueOnce(new ApiError('UNAVAILABLE', 'hidden', {}, 503))
    await wrapper.get('.overview-refresh').trigger('click')
    await flushPromises()
    expect(wrapper.get('.snapshot-warning').text()).toContain('上次读取')
    expect(wrapper.get('.snapshot-time').text()).toBe(previous)
    expect(wrapper.get('.overview-metrics dd').text()).toBe('2')
    overview.mockResolvedValueOnce({ ...snapshot, accounts: undefined })
    await wrapper.get('.overview-refresh').trigger('click')
    await flushPromises()
    expect(wrapper.get('.overview-metrics dd').text()).toBe('—')
  })

  it.each([401, 403])('受保护的读取返回 %i 时通知父组件卸载全部后台数据', async status => {
    wrapper = render()
    await flushPromises()
    audit.mockRejectedValueOnce(new ApiError('AUTH', 'private', {}, status))
    await wrapper.get('.overview-refresh').trigger('click')
    await flushPromises()
    expect(wrapper.emitted('denied')).toEqual([[status]])
    expect(wrapper.text()).not.toContain('private')
  })

  it('切换周期丢弃迟到响应；连续点击刷新不发重复请求', async () => {
    let resolveSlow!: (rows: unknown) => void
    activity.mockReturnValueOnce(new Promise(resolve => { resolveSlow = resolve }))
    wrapper = render()
    await flushPromises()
    await wrapper.get('.overview-refresh').trigger('click')
    expect(overview).toHaveBeenCalledTimes(1)
    activity.mockResolvedValueOnce({ points: series(30, 2) })
    await wrapper.findAll('.range-options button')[1].trigger('click')
    await flushPromises()
    resolveSlow({ points: series(7, 9) })
    await flushPromises()
    expect(wrapper.findAll('.daily-bars button')).toHaveLength(30)
    expect(wrapper.get('.trend-summary').text()).toContain('60 份')
    expect(wrapper.get('.trend-summary').text()).not.toContain('63 份')
  })
})
