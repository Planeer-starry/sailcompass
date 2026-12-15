import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import PageHeader from '../PageHeader.vue'
import PageTabs from '../PageTabs.vue'

const STUB = { template: '<div />' }

function buildRouter(): Router {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'Home', component: STUB },
      { path: '/warehouse-risk', name: 'WarehouseRisk', component: STUB },
      { path: '/sales-forecast', name: 'SalesForecast', component: STUB },
      { path: '/:pathMatch(.*)*', component: STUB },
    ],
  })
}

describe('PageHeader 统一页面头', () => {
  it('渲染功能图标容器、标题、描述与右侧操作区', async () => {
    const router = buildRouter()
    await router.push('/warehouse-risk')
    await router.isReady()
    const wrapper = mount(PageHeader, {
      props: { feature: 'warehouse', title: '仓库风险' },
      slots: {
        default: '<p>库存与断货风险</p>',
        actions: '<a class="action-button" href="#x">导出</a>',
      },
      global: { plugins: [router] },
    })
    const header = wrapper.find('.page-header')
    expect(header.exists()).toBe(true)
    expect(header.find('h1').text()).toBe('仓库风险')
    expect(header.find('.workspace-emblem').exists()).toBe(true)
    expect(header.text()).toContain('库存与断货风险')
    expect(header.find('.page-actions').text()).toContain('导出')
  })

  it('没有操作区时不渲染右侧页头操作区', () => {
    const wrapper = mount(PageHeader, {
      props: { feature: 'translate', title: '多语言翻译' },
      slots: { default: '<p>批量翻译商品文案</p>' },
    })
    expect(wrapper.find('.page-actions').exists()).toBe(false)
    expect(wrapper.find('h1').text()).toBe('多语言翻译')
  })

  it('支持 kicker 插槽放在标题前', () => {
    const wrapper = mount(PageHeader, {
      props: { feature: 'product', title: '商品项目' },
      slots: { kicker: '<span class="kicker">PROJECT</span>', default: '<p>项目资料</p>' },
    })
    expect(wrapper.find('.kicker').text()).toBe('PROJECT')
    expect(wrapper.find('h1').text()).toBe('商品项目')
  })
})

describe('PageTabs 统一子导航', () => {
  const TABS = [
    { key: 'workbench', label: '分析工作台', to: '/warehouse-risk' },
    { key: 'select', label: 'AI 选品机会', to: '/sales-forecast' },
  ] as const

  it('路由式 Tab：当前项 aria-current=page，其余项不带', async () => {
    const router = buildRouter()
    await router.push('/warehouse-risk')
    await router.isReady()
    const wrapper = mount(PageTabs, {
      props: { label: '智能选品与销量预测', tabs: TABS, active: 'workbench' },
      global: { plugins: [router] },
    })
    const nav = wrapper.find('nav.page-tabs')
    expect(nav.attributes('aria-label')).toBe('智能选品与销量预测')
    const links = wrapper.findAll('a.page-tab')
    expect(links).toHaveLength(2)
    expect(links.map((link) => link.text())).toEqual(['分析工作台', 'AI 选品机会'])
    expect(links[0].attributes('aria-current')).toBe('page')
    expect(links[1].attributes('aria-current')).toBeUndefined()
    expect(links[1].attributes('href')).toBe('/sales-forecast')
  })

  it('切换 active 后 aria-current 跟随变化', async () => {
    const router = buildRouter()
    await router.push('/sales-forecast')
    await router.isReady()
    const wrapper = mount(PageTabs, {
      props: { label: '智能选品与销量预测', tabs: TABS, active: 'workbench' },
      global: { plugins: [router] },
    })
    await wrapper.setProps({ active: 'select' })
    await flushPromises()
    const links = wrapper.findAll('a.page-tab')
    expect(links[0].attributes('aria-current')).toBeUndefined()
    expect(links[1].attributes('aria-current')).toBe('page')
  })

  it('按钮式 Tab：点击非当前项触发 select 事件', async () => {
    const wrapper = mount(PageTabs, {
      props: {
        label: '报告子导航',
        tabs: [
          { key: 'overview', label: '项目概览' },
          { key: 'market', label: '市场分析' },
        ],
        active: 'overview',
      },
    })
    const buttons = wrapper.findAll('button.page-tab')
    expect(buttons).toHaveLength(2)
    expect(buttons[0].attributes('aria-pressed')).toBe('true')
    expect(buttons[1].attributes('aria-pressed')).toBe('false')
    await buttons[1].trigger('click')
    expect(wrapper.emitted('select')?.[0]).toEqual(['market'])
  })
})
