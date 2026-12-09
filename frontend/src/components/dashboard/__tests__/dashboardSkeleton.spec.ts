import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import { computed, ref } from 'vue'
import DashboardOverview from '../DashboardOverview.vue'
import { useMarketTrend } from '@/composables/useMarketTrend'
import type { DashboardOverview as DashboardOverviewData } from '@/api/endpoints/dashboard'

// 首页骨架的数据源只有 useMarketTrend；ActivityFeed 的接口请求对本用例无关，全部 mock。
vi.mock('@/composables/useMarketTrend', () => ({ useMarketTrend: vi.fn() }))
vi.mock('@/api/endpoints/dashboard', () => ({ getActivity: vi.fn(async () => ({ activities: [], unread_count: 0 })) }))
vi.mock('@/api/endpoints/tasks', () => ({ listTasks: vi.fn(async () => ({ tasks: [] })) }))

const mockedUseMarketTrend = vi.mocked(useMarketTrend)

const SAMPLE: DashboardOverviewData = {
  demo: false,
  metrics: {
    products: { value: 27, change: 0.125 },
    opportunities: { value: 12, change: 0.08 },
    risks: { value: 3, change: -0.25 },
    rating: { value: 4.6, change: 0.1 },
  },
  trend: { label: '市场机会指数', unit: '点', points: [{ date: '2026-12-08', value: 80 }] },
}

const STUB = { template: '<div />' }

function buildRouter(): Router {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'Home', component: STUB },
      { path: '/report', name: 'Workbench', component: STUB },
      { path: '/report/:taskId', name: 'Report', component: STUB },
      { path: '/report/:taskId/:section', name: 'ReportSection', component: STUB },
      { path: '/drafts', name: 'ReportDrafts', component: STUB },
      { path: '/products', name: 'ProductOverview', component: STUB },
      { path: '/insights', name: 'MarketInsights', component: STUB },
      { path: '/listing', name: 'ListingOverview', component: STUB },
      { path: '/compliance', name: 'ComplianceOverview', component: STUB },
      { path: '/ask', name: 'Ask', component: STUB },
      { path: '/plans', name: 'Plans', component: STUB },
      { path: '/settings/skills', name: 'Skills', component: STUB },
      { path: '/:pathMatch(.*)*', component: STUB },
    ],
  })
}

describe('DashboardOverview 骨架屏', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('首次加载显示 4 个指标卡骨架与趋势图骨架；数据到达后骨架消失、真实卡片出现', async () => {
    const loading = ref(true)
    const overview = ref<DashboardOverviewData | null>(null)
    mockedUseMarketTrend.mockReturnValue({
      overview: computed(() => overview.value), status: computed(() => ''),
      loading: computed(() => loading.value), error: computed(() => false),
      load: vi.fn(async () => undefined),
    })
    const router = buildRouter()
    const wrapper = mount(DashboardOverview, { global: { plugins: [router] } })
    await router.isReady()

    // 加载中：4 个指标骨架 + 趋势骨架，且不渲染真实卡片
    const metricsList = wrapper.get('ul.metrics')
    expect(wrapper.findAll('.metric-skeleton')).toHaveLength(4)
    expect(wrapper.find('.trend-skeleton').exists()).toBe(true)
    expect(wrapper.find('.metric-card.action-card').exists()).toBe(false)
    expect(metricsList.attributes('aria-busy')).toBe('true')

    // 数据到达：同一 ul 内骨架替换为真实卡片（容器节点不重建，避免布局闪烁）
    loading.value = false
    overview.value = SAMPLE
    await flushPromises()

    expect(wrapper.findAll('.metric-skeleton')).toHaveLength(0)
    expect(wrapper.find('.trend-skeleton').exists()).toBe(false)
    const cards = wrapper.findAll('.metric-card.action-card')
    expect(cards).toHaveLength(4)
    expect(wrapper.get('ul.metrics').element).toBe(metricsList.element)
    expect(metricsList.attributes('aria-busy')).toBeUndefined()
    wrapper.unmount()
  })

  it('已有数据时刷新（loading 重新为 true）不再显示骨架，保留旧数据避免闪烁', async () => {
    const loading = ref(false)
    mockedUseMarketTrend.mockReturnValue({
      overview: computed(() => SAMPLE), status: computed(() => ''),
      loading: computed(() => loading.value), error: computed(() => false),
      load: vi.fn(async () => undefined),
    })
    const router = buildRouter()
    const wrapper = mount(DashboardOverview, { global: { plugins: [router] } })
    await router.isReady()

    expect(wrapper.findAll('.metric-skeleton')).toHaveLength(0)
    expect(wrapper.findAll('.metric-card.action-card')).toHaveLength(4)

    // 刷新期间 loading=true，但 overview 仍有旧数据：不替换为骨架
    loading.value = true
    await flushPromises()
    expect(wrapper.findAll('.metric-skeleton')).toHaveLength(0)
    expect(wrapper.findAll('.metric-card.action-card')).toHaveLength(4)
    wrapper.unmount()
  })
})