import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises, RouterLinkStub } from '@vue/test-utils'

vi.mock('@/api/endpoints/health', () => ({
  getHealth: vi.fn(),
}))

import { getHealth } from '@/api/endpoints/health'
import type { HealthResponse } from '@/api/endpoints/health'
import ModeBadge from '@/components/layout/ModeBadge.vue'
import TopBar from '@/components/layout/TopBar.vue'
import SideNav from '@/components/layout/SideNav.vue'
import MobileMenu from '@/components/layout/MobileMenu.vue'

const mockedGetHealth = vi.mocked(getHealth)

const routerStub = { global: { stubs: { RouterLink: RouterLinkStub } } }

function makeHealth(demo: boolean): HealthResponse {
  const model = { configured: false, model: 'test-model', provider: 'test-provider' }
  return {
    ok: true,
    version: '1.0.0',
    build: 'test-build',
    git_sha: 'testsuite',
    mode: { demo, source: demo ? 'demo' : 'env' },
    models: { text: model, vision: model, image: model },
  }
}

beforeEach(() => {
  mockedGetHealth.mockReset()
})

describe('ModeBadge', () => {
  it('加载中默认显示「演示模式」', () => {
    mockedGetHealth.mockReturnValue(new Promise<HealthResponse>(() => {}))
    const wrapper = mount(ModeBadge)
    expect(wrapper.text()).toBe('演示模式')
    expect(wrapper.attributes('data-mode')).toBe('demo')
  })

  it('mode.demo=true 时显示「演示模式」及对应指示灯', async () => {
    mockedGetHealth.mockResolvedValue(makeHealth(true))
    const wrapper = mount(ModeBadge)
    await flushPromises()
    expect(wrapper.text()).toBe('演示模式')
    expect(wrapper.attributes('data-mode')).toBe('demo')
    expect(wrapper.get('.mode-indicator-dot').attributes('aria-hidden')).toBe('true')
  })

  it('mode.demo=false 时显示「真实模型」及对应指示灯', async () => {
    mockedGetHealth.mockResolvedValue(makeHealth(false))
    const wrapper = mount(ModeBadge)
    await flushPromises()
    expect(wrapper.text()).toBe('真实模型')
    expect(wrapper.attributes('data-mode')).toBe('real')
  })

  it('请求失败时回退为「演示模式」且不抛错', async () => {
    mockedGetHealth.mockRejectedValue(new Error('network down'))
    const wrapper = mount(ModeBadge)
    await flushPromises()
    expect(wrapper.text()).toBe('演示模式')
    expect(wrapper.attributes('data-mode')).toBe('demo')
  })
})

describe('TopBar', () => {
  it('渲染品牌名与右侧模式徽标', async () => {
    mockedGetHealth.mockResolvedValue(makeHealth(true))
    const wrapper = mount(TopBar, routerStub)
    await flushPromises()
    expect(wrapper.text()).toContain('出海罗盘 SailCompass')
    expect(wrapper.getComponent(RouterLinkStub).props('to')).toBe('/home')
    expect(wrapper.find('.mode-badge').exists()).toBe(true)
  })

  it('账号服务在线时模式徽标跟随账号的 AI 权限', async () => {
    const wrapper = mount(TopBar, { ...routerStub, props: { accountPolicy: true, liveAi: true } })
    expect(wrapper.get('.mode-badge').text()).toBe('真实模型')
    await wrapper.setProps({ liveAi: false })
    expect(wrapper.get('.mode-badge').text()).toBe('演示模式')
    expect(mockedGetHealth).not.toHaveBeenCalled()
  })
})

describe('SideNav', () => {
  it('渲染主导航，桌面侧栏不重复显示小罗盘', () => {
    const wrapper = mount(SideNav, routerStub)
    const text = wrapper.text()
    expect(wrapper.get('.rail-brand').attributes('aria-label')).toBe('SailCompass 返回首页')
    expect(wrapper.findAll('.nav-list > li').slice(0, 3).map(item => item.text())).toEqual(['首页', 'AI 工作台', '产品分析'])
    expect(text).toContain('产品分析')
    expect(text).toContain('设置')
    expect(wrapper.findAllComponents(RouterLinkStub).map((link) => link.props('to'))).toEqual([
      '/home', '/home', '/workspace', '/products', '/insights', '/listing', '/compliance', '/compare', '/sales-forecast', '/warehouse-risk', '/translate', '/image', '/brand-operations', '/certificates', '/plans', '/settings',
    ])
    expect(wrapper.get('.settings-link').text()).toBe('设置')
  })
})

describe('MobileMenu', () => {
  it('点击汉堡按钮展开抽屉并展示导航', async () => {
    const wrapper = mount(MobileMenu, routerStub)
    expect(wrapper.find('.hamburger').exists()).toBe(true)
    expect(wrapper.find('.drawer').exists()).toBe(false)

    await wrapper.find('.hamburger').trigger('click')
    expect(wrapper.find('.drawer').exists()).toBe(true)
    expect(wrapper.text()).toContain('首页')
    expect(wrapper.findAllComponents(RouterLinkStub).map((link) => link.props('to'))).toEqual(expect.arrayContaining(['/home', '/workspace', '/report', '/compare']))
  })
})
