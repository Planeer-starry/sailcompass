import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises, RouterLinkStub, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

vi.mock('@/api/endpoints/settings', () => ({
  getSettings: vi.fn(),
  testSettings: vi.fn(),
}))

import {
  getSettings,
  testSettings,
  type SettingsResponse,
  type TestSettingsResult,
} from '@/api/endpoints/settings'
import { useSessionStore } from '@/stores/session'
import { useSettingsStore } from '@/stores/settings'
import { GLOSSARY } from '@/data/glossary'
import Settings from '@/views/Settings.vue'
import About from '@/views/About.vue'
import Help from '@/views/Help.vue'

const mockedGetSettings = vi.mocked(getSettings)
const mockedTestSettings = vi.mocked(testSettings)

const BASE_SETTINGS: SettingsResponse = {
  managed: false,
  providers: {
    text: { base_url_host: 'api.text-host.com', model: 'text-model', configured: true },
    vision: { base_url_host: 'api.vision-host.com', model: 'vision-model', configured: true },
    image: { base_url_host: '', model: '', configured: false },
  },
}

let mounted: VueWrapper[] = []
let pinia = createPinia()

function mountSettings(): VueWrapper {
  const wrapper = mount(Settings, { global: { plugins: [pinia] } })
  mounted.push(wrapper)
  return wrapper
}

afterEach(() => {
  for (const wrapper of mounted) wrapper.unmount()
  mounted = []
  sessionStorage.clear()
})

beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  sessionStorage.clear()
  mockedGetSettings.mockReset()
  mockedTestSettings.mockReset()
})

describe('Settings 登录状态和实际模型能力', () => {
  it.each(['admin', 'user'] as const)('按 %s 身份展示入口和三类模型，已登录不再提示登录', (role) => {
    const session = useSessionStore()
    session.status = 'ready'
    session.session = {
      user: { id: 'preview', username: 'preview', role },
      ai: { text: true, vision: false, image: false },
    }
    const wrapper = mountSettings()
    expect(wrapper.get('.workspace-header').text()).not.toContain('登录后可')
    expect(wrapper.get('.settings-action').text()).toBe('查看账号')
    expect(wrapper.find('a[href="#/admin"]').exists()).toBe(role === 'admin')
    expect(wrapper.find('a[href="#/settings/personal-api"]').exists()).toBe(role === 'user')
    expect(wrapper.findAll('.capability-list dd').map(item => item.text())).toEqual(['可用', '暂未开通', '暂未开通'])
    expect(mockedGetSettings).not.toHaveBeenCalled()
  })

  it('身份读取失败可重试，不把加载中或请求失败显示为未登录', async () => {
    const session = useSessionStore()
    const restore = vi.spyOn(session, 'restore').mockResolvedValue()
    session.status = 'checking'
    const wrapper = mountSettings()
    expect(wrapper.get('[role=status]').text()).toContain('确认账号状态')
    expect(wrapper.find('.settings-action').exists()).toBe(false)
    session.status = 'error'
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('暂时无法读取账号设置')
    await wrapper.get('.state-retry').trigger('click')
    expect(restore).toHaveBeenCalledOnce()
    session.status = 'ready'
    await flushPromises()
    expect(wrapper.get('.settings-action').text()).toBe('前往登录')
    expect(wrapper.find('.capability-list').exists()).toBe(false)
  })
})

describe('Settings 三块 provider 与托管只读', () => {
  it('渲染 text/vision/image 三块并展示服务端地址、模型与配置状态', async () => {
    mockedGetSettings.mockResolvedValue(BASE_SETTINGS)
    const wrapper = mountSettings()
    await flushPromises()

    const cards = wrapper.findAll('.provider')
    expect(cards).toHaveLength(3)
    expect(wrapper.find('[data-provider="text"]').text()).toContain('文本模型')
    expect(wrapper.find('[data-provider="text"]').text()).toContain('api.text-host.com')
    expect(wrapper.find('[data-provider="text"]').text()).toContain('text-model')
    expect(wrapper.find('[data-provider="vision"]').text()).toContain('识图模型')
    expect(wrapper.find('[data-provider="image"]').text()).toContain('生图模型')
    expect(wrapper.find('[data-provider="image"]').text()).toContain('未配置')

    expect(wrapper.find('.managed-note').exists()).toBe(false)
    expect(
      wrapper.find('[data-provider="text"] .provider-base-url').attributes('disabled'),
    ).toBeUndefined()
    expect(wrapper.find('[data-provider="text"] .test-btn').attributes('disabled')).toBeUndefined()
  })

  it('managed=true 时整页只读并说明「模型由服务端统一配置」', async () => {
    mockedGetSettings.mockResolvedValue({ ...BASE_SETTINGS, managed: true })
    const wrapper = mountSettings()
    await flushPromises()

    expect(wrapper.find('.managed-note').text()).toBe('模型由服务端统一配置')

    const inputs = wrapper.findAll('.provider input')
    expect(inputs).toHaveLength(9)
    for (const input of inputs) expect(input.attributes('disabled')).toBeDefined()

    const toggles = wrapper.findAll('.key-toggle')
    expect(toggles).toHaveLength(3)
    for (const toggle of toggles) expect(toggle.attributes('disabled')).toBeDefined()

    const testButtons = wrapper.findAll('.test-btn')
    expect(testButtons).toHaveLength(3)
    for (const button of testButtons) expect(button.attributes('disabled')).toBeDefined()

    const serverModel = wrapper.find('[data-provider="text"] .provider-model-input')
    expect((serverModel.element as HTMLInputElement).value).toBe('text-model')
  })
})

describe('Settings 密钥显隐', () => {
  it('默认 password，点击显隐切换为 text 且值保留并写入 store', async () => {
    mockedGetSettings.mockResolvedValue(BASE_SETTINGS)
    const wrapper = mountSettings()
    await flushPromises()

    const keyInput = wrapper.find('[data-provider="text"] .provider-api-key')
    expect(keyInput.attributes('type')).toBe('password')

    await keyInput.setValue('sk-test-key')
    expect(useSettingsStore().apiKeys.text).toBe('sk-test-key')

    await wrapper.find('[data-provider="text"] .key-toggle').trigger('click')
    expect(keyInput.attributes('type')).toBe('text')
    expect((keyInput.element as HTMLInputElement).value).toBe('sk-test-key')
    expect(wrapper.find('[data-provider="text"] .key-toggle').attributes('aria-label')).toBe(
      '隐藏密钥',
    )

    await wrapper.find('[data-provider="text"] .key-toggle').trigger('click')
    expect(wrapper.find('[data-provider="text"] .provider-api-key').attributes('type')).toBe(
      'password',
    )
  })
})

describe('Settings 测试连通四态', () => {
  it('检测中用 LoadingState，成功后显示延迟 ms', async () => {
    mockedGetSettings.mockResolvedValue(BASE_SETTINGS)
    let resolveTest!: (value: TestSettingsResult) => void
    mockedTestSettings.mockReturnValue(
      new Promise<TestSettingsResult>((resolve) => {
        resolveTest = resolve
      }),
    )

    const wrapper = mountSettings()
    await flushPromises()

    await wrapper.find('[data-provider="text"] .provider-base-url').setValue('https://api.text-host.com/v1')
    await wrapper.find('[data-provider="text"] .provider-model-input').setValue('text-model')

    await wrapper.find('[data-provider="text"] .test-btn').trigger('click')
    expect(wrapper.find('[data-provider="text"] .test-state').text()).toContain('检测中')
    expect(wrapper.find('[data-provider="text"] .test-state').attributes('data-phase')).toBe(
      'loading',
    )
    expect(
      wrapper.find('[data-provider="text"] .test-btn').attributes('disabled'),
    ).toBeDefined()

    resolveTest({ ok: true, latency_ms: 128 })
    await flushPromises()

    expect(mockedTestSettings).toHaveBeenCalledWith(
      'https://api.text-host.com/v1',
      '',
      'text-model',
    )
    expect(wrapper.find('[data-provider="text"] .test-state').attributes('data-phase')).toBe(
      'success',
    )
    expect(wrapper.find('[data-provider="text"] .test-state').text()).toContain('延迟 128ms')
    expect(wrapper.find('[data-provider="text"] .test-state .state--success').exists()).toBe(true)
  })

  it('失败显示 error 且保留输入，重试再次发起测试', async () => {
    mockedGetSettings.mockResolvedValue(BASE_SETTINGS)
    mockedTestSettings.mockResolvedValue({ ok: false, error: '鉴权失败（401）' })

    const wrapper = mountSettings()
    await flushPromises()

    await wrapper.find('[data-provider="vision"] .provider-base-url').setValue(
      'https://my-vision.example.com/v1',
    )
    await wrapper.find('[data-provider="vision"] .provider-api-key').setValue('sk-keep-me')
    await wrapper.find('[data-provider="vision"] .provider-model-input').setValue('my-vision')

    await wrapper.find('[data-provider="vision"] .test-btn').trigger('click')
    await flushPromises()

    const card = wrapper.find('[data-provider="vision"]')
    expect(card.find('.test-state').attributes('data-phase')).toBe('error')
    expect(card.find('.test-state').text()).toContain('鉴权失败（401）')
    expect(card.find('.test-state .state--error').exists()).toBe(true)

    expect((card.find('.provider-base-url').element as HTMLInputElement).value).toBe(
      'https://my-vision.example.com/v1',
    )
    expect((card.find('.provider-model-input').element as HTMLInputElement).value).toBe('my-vision')
    expect((card.find('.provider-api-key').element as HTMLInputElement).value).toBe('sk-keep-me')
    expect(useSettingsStore().apiKeys.vision).toBe('sk-keep-me')

    await card.find('.test-state .state-retry').trigger('click')
    await flushPromises()
    expect(mockedTestSettings).toHaveBeenCalledTimes(2)
    expect(mockedTestSettings).toHaveBeenLastCalledWith(
      'https://my-vision.example.com/v1',
      'sk-keep-me',
      'my-vision',
    )
  })

  it('读取配置失败显示 ErrorState，重试后恢复三块', async () => {
    mockedGetSettings.mockRejectedValueOnce(new Error('读取配置失败'))
    const wrapper = mountSettings()
    await flushPromises()

    expect(wrapper.find('.state--error').text()).toContain('读取配置失败')

    mockedGetSettings.mockResolvedValueOnce(BASE_SETTINGS)
    await wrapper.find('.state-retry').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('.provider')).toHaveLength(3)
  })
})

describe('Settings 演示/正常模式切换', () => {
  it('点击正常模式调用 store.setMode 并提示刷新页面生效', async () => {
    mockedGetSettings.mockResolvedValue(BASE_SETTINGS)
    const wrapper = mountSettings()
    await flushPromises()

    const store = useSettingsStore()
    expect(store.mode).toBe('demo')
    const options = wrapper.findAll('.mode-option')
    expect(options).toHaveLength(2)
    expect(options[0].attributes('aria-pressed')).toBe('true')

    await options[1].trigger('click')

    expect(store.mode).toBe('normal')
    expect(wrapper.find('.mode-notice').text()).toBe('已切换，刷新页面生效')
    expect(wrapper.findAll('.mode-option')[1].attributes('aria-pressed')).toBe('true')
  })
})

describe('About 定位、四段流程与风险卡', () => {
  it('展示一句话定位、四段箭头流程、人工确认风险卡与返回工作台', () => {
    const wrapper = mount(About, { global: { stubs: { RouterLink: RouterLinkStub } } })
    mounted.push(wrapper)

    expect(wrapper.find('.lead').text()).toContain('上架前')
    expect(wrapper.find('.lead').text()).toContain('跨境卖家')

    const titles = wrapper.findAll('.flow-title').map((node) => node.text())
    expect(titles).toEqual(['产品分析', '市场洞察', 'Listing 优化', '合规检测'])
    expect(wrapper.findAll('.flow-arrow')).toHaveLength(3)

    expect(wrapper.find('.risk-card').text()).toContain('人工确认')
    expect(wrapper.find('.risk-badge').text()).toContain('红')

    const link = wrapper.findComponent(RouterLinkStub)
    expect(link.props('to')).toBe('/report')
    expect(link.text()).toBe('返回工作台')
  })
})

describe('Help 复核', () => {
  it('三步上手 + 可展开术语表复用 glossary', async () => {
    const wrapper = mount(Help)
    mounted.push(wrapper)

    expect(wrapper.findAll('.step')).toHaveLength(3)
    expect(wrapper.text()).toContain('三步拿到出海四项报告')

    const terms = wrapper.findAll('.glossary-term')
    expect(terms).toHaveLength(GLOSSARY.length)

    await terms[0].trigger('click')
    expect(wrapper.find('.glossary-tip-text').text()).toBe(GLOSSARY[0].tip)
  })
})
