import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Router } from 'vue-router'

vi.mock('@/api/endpoints/intent', () => ({ parseIntent: vi.fn() }))
vi.mock('@/api/endpoints/images', () => ({ analyzeImage: vi.fn() }))
vi.mock('@/api/endpoints/catalog', () => ({ getCatalog: vi.fn() }))
vi.mock('@/api/endpoints/tasks', () => ({ createTask: vi.fn() }))
vi.mock('@/api/endpoints/competitors', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/api/endpoints/competitors')>(),
  importCompetitor: vi.fn(),
}))

import { parseIntent, type IntentResult } from '@/api/endpoints/intent'
import { ApiError } from '@/api/client'
import { analyzeImage, type AnalyzeResult } from '@/api/endpoints/images'
import { getCatalog } from '@/api/endpoints/catalog'
import { importCompetitor } from '@/api/endpoints/competitors'
import type { CatalogResponse } from '@/api/endpoints/catalog'
import type { TaskInfo } from '@/api/endpoints/tasks'
import IntentFill from '@/components/fill/IntentFill.vue'
import PhotoFill from '@/components/fill/PhotoFill.vue'
import Workbench from '@/views/Workbench.vue'

const mockedParse = vi.mocked(parseIntent)
const mockedAnalyze = vi.mocked(analyzeImage)
const mockedCatalog = vi.mocked(getCatalog)
const mockedImportCompetitor = vi.mocked(importCompetitor)

const CATALOG: CatalogResponse = {
  version: 'testsuite',
  categories: ['3C电子', '家居生活', '其他'],
  platforms: [{ group: '主流平台', items: ['Amazon'] }],
  markets: [{ group: '北美', items: ['美国'] }],
  languages: [
    { value: 'English', zh: '英语' },
    { value: 'Deutsch', zh: '德语' },
    { value: 'Français', zh: '法语' },
    { value: 'Español', zh: '西班牙语' },
  ],
  defaults: { 美国: 'English' },
}

const BLANK: TaskInfo = {
  product: '',
  selling_points: '',
  params: '',
  category: '',
  platform: '',
  market: '',
  languages: [],
}

function intent(overrides: Partial<IntentResult> = {}): IntentResult {
  return {
    intent: 'fill',
    product: '',
    category: '',
    platform: '',
    market: '',
    languages: [],
    selling_points: '',
    params: '',
    note: '',
    inferred: [],
    ...overrides,
  }
}

function analyzed(overrides: Partial<AnalyzeResult> = {}): AnalyzeResult {
  return {
    product: '保温杯',
    category: '家居生活',
    selling_points: ['12 小时保温', '防漏'],
    params: { 容量: '500ml' },
    uncertain: [],
    demo: false,
    ...overrides,
  }
}

function uploadFile(wrapper: VueWrapper, file: File): Promise<void> {
  const input = wrapper.find('input[type="file"]')
  Object.defineProperty(input.element, 'files', { value: [file], configurable: true })
  return input.trigger('change')
}

function findButton(wrapper: VueWrapper, text: string) {
  const found = wrapper.findAll('button').find((item) => item.text().includes(text))
  if (!found) throw new Error(`未找到按钮：${text}`)
  return found
}

async function mountWorkbench(router: Router) {
  const wrapper = mount(Workbench, {
    global: { plugins: [createPinia(), router] },
    attachTo: document.body,
  })
  await router.isReady()
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  document.body.innerHTML = ''
  mockedParse.mockReset()
  mockedAnalyze.mockReset()
  mockedCatalog.mockReset()
  mockedImportCompetitor.mockReset()
  mockedCatalog.mockResolvedValue(CATALOG)
})

describe('IntentFill', () => {
  it('只写入识别出的非空字段，语言最多 3 种', async () => {
    mockedParse.mockResolvedValue(
      intent({
        product: '保温杯',
        platform: 'Amazon',
        params: '500ml',
        languages: ['English', 'Deutsch', 'Français', 'Español'],
      }),
    )
    const modelValue: TaskInfo = { ...BLANK, selling_points: '原有卖点' }
    const wrapper = mount(IntentFill, { props: { modelValue } })

    await wrapper.find('input.control').setValue('卖保温杯到美国亚马逊')
    await findButton(wrapper, '解析并填入').trigger('click')
    await flushPromises()

    const emitted = wrapper.emitted('apply') as unknown as [TaskInfo, string[]][] | undefined
    expect(emitted).toHaveLength(1)
    const [value, fields] = emitted![0]
    expect(value.product).toBe('保温杯')
    expect(value.platform).toBe('Amazon')
    expect(value.params).toBe('500ml')
    expect(value.languages).toEqual(['English', 'Deutsch', 'Français'])
    expect(value.selling_points).toBe('原有卖点')
    expect(fields).toEqual(['product', 'params', 'platform', 'languages'])
  })

  it('对 inferred 字段显示「🤖 已按语义推断」，并提示缺失字段', async () => {
    mockedParse.mockResolvedValue(
      intent({ product: '保温杯', platform: 'Amazon', inferred: ['platform'] }),
    )
    const wrapper = mount(IntentFill, { props: { modelValue: BLANK } })

    await wrapper.find('input.control').setValue('卖保温杯')
    await findButton(wrapper, '解析并填入').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('🤖 已按语义推断：目标平台')
    expect(wrapper.text()).toContain('还需要补充')
    expect(wrapper.text()).toContain('核心卖点')
    expect(wrapper.text()).toContain('产品种类')
  })

  it('intent 为 consult 时显示「去自由问答」且不写入表单', async () => {
    mockedParse.mockResolvedValue(intent({ intent: 'consult', note: '这是一句咨询' }))
    const wrapper = mount(IntentFill, { props: { modelValue: BLANK } })

    await wrapper.find('input.control').setValue('我应该选哪个平台？')
    await findButton(wrapper, '解析并填入').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('去自由问答')
    expect(wrapper.find('a[href="#/ask"]').exists()).toBe(true)
    expect(wrapper.emitted('apply')).toBeUndefined()
  })

  it('解析服务返回 500 时，用户可确认填入明确字段并保留品牌和原有资料', async () => {
    mockedParse.mockRejectedValue(new ApiError('INTERNAL_ERROR', '服务内部错误', {}, 500))
    const modelValue = { ...BLANK, selling_points: '原有卖点', languages: ['English'] }
    const wrapper = mount(IntentFill, { props: { modelValue, catalog: CATALOG } })
    await wrapper.get('input').setValue('我要卖一加蓝牙耳机到美国亚马逊')
    await findButton(wrapper, '解析并填入').trigger('click')
    await flushPromises()
    expect(wrapper.emitted('apply')).toBeUndefined()
    await findButton(wrapper, '填入明确字段').trigger('click')
    expect(wrapper.emitted('apply')).toEqual([[{
      ...modelValue, product: '一加蓝牙耳机', market: '美国', platform: 'Amazon',
    }, []]])
  })

  it('降级填表不解析询问句，也不覆盖不同的已有商品', async () => {
    mockedParse.mockRejectedValue(new ApiError('INTERNAL_ERROR', '服务内部错误', {}, 500))
    const wrapper = mount(IntentFill, { props: { modelValue: { ...BLANK, product: '保温杯' }, catalog: CATALOG } })
    for (const sentence of ['我要卖一加蓝牙耳机到美国亚马逊吗？', '我要卖一加蓝牙耳机到美国亚马逊']) {
      await wrapper.get('input').setValue(sentence)
      await findButton(wrapper, '解析并填入').trigger('click')
      await flushPromises()
      expect(wrapper.text()).not.toContain('填入明确字段')
    }
    expect(wrapper.emitted('apply')).toBeUndefined()
  })
})

describe('PhotoFill', () => {
  function mountPhotoFill(modelValue: TaskInfo) {
    return mount(PhotoFill, { props: { modelValue }, global: { plugins: [createPinia()] } })
  }

  it('识别中显示 is-busy 并禁用再次上传', async () => {
    let resolve: (value: AnalyzeResult) => void = () => {}
    mockedAnalyze.mockReturnValue(
      new Promise<AnalyzeResult>((done) => {
        resolve = done
      }),
    )
    const wrapper = mountPhotoFill({ ...BLANK, product: '旧产品' })

    await uploadFile(wrapper, new File(['x'], 'p.jpg', { type: 'image/jpeg' }))

    expect(wrapper.classes()).toContain('is-busy')
    expect(wrapper.find('input[type="file"]').attributes('disabled')).toBeDefined()

    resolve(analyzed())
    await flushPromises()

    expect(wrapper.classes()).not.toContain('is-busy')
    expect(wrapper.find('input[type="file"]').attributes('disabled')).toBeUndefined()
  })

  it('识别结果与当前表单逐字段 diff，且勾选框默认全部未勾选', async () => {
    mockedAnalyze.mockResolvedValue(analyzed())
    const wrapper = mountPhotoFill({ ...BLANK, product: '旧产品' })

    await uploadFile(wrapper, new File(['x'], 'p.jpg', { type: 'image/jpeg' }))
    await flushPromises()

    const rows = wrapper.findAll('.diff-row')
    expect(rows).toHaveLength(4)
    expect(rows[0].text()).toContain('旧产品')
    expect(rows[0].text()).toContain('保温杯')

    const boxes = wrapper.findAll('.diff input[type="checkbox"]')
    expect(boxes).toHaveLength(4)
    for (const box of boxes) {
      expect((box.element as HTMLInputElement).checked).toBe(false)
    }
    expect(findButton(wrapper, '写入勾选字段').attributes('disabled')).toBeDefined()
    expect(wrapper.emitted('apply')).toBeUndefined()
  })

  it('勾选后才写入对应字段', async () => {
    mockedAnalyze.mockResolvedValue(analyzed())
    const wrapper = mountPhotoFill({ ...BLANK, product: '旧产品' })

    await uploadFile(wrapper, new File(['x'], 'p.jpg', { type: 'image/jpeg' }))
    await flushPromises()

    await wrapper.findAll('.diff input[type="checkbox"]')[0].setValue(true)
    await findButton(wrapper, '写入勾选字段').trigger('click')

    const emitted = wrapper.emitted('apply') as unknown as [Partial<TaskInfo>, string[]][] | undefined
    expect(emitted).toHaveLength(1)
    expect(emitted![0][0]).toEqual({ product: '保温杯' })
    expect(emitted![0][1]).toEqual(['product'])
  })

  it('拒绝非 JPG/PNG 文件', async () => {
    const wrapper = mountPhotoFill(BLANK)
    await uploadFile(wrapper, new File(['x'], 'p.gif', { type: 'image/gif' }))

    expect(wrapper.text()).toContain('文件格式不受支持')
    expect(mockedAnalyze).not.toHaveBeenCalled()
  })
})

describe('Workbench 填表入口', () => {
  function makeRouter(): Router {
    return createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', component: { template: '<div />' } },
        { path: '/report/:taskId', component: { template: '<div />' } },
      ],
    })
  }

  it('四种入口共用同一个 ProductForm', async () => {
    const wrapper = await mountWorkbench(makeRouter())

    expect(wrapper.findAll('.entry-card')).toHaveLength(4)
    await findButton(wrapper, '拍照填表').trigger('click')
    expect(wrapper.findAll('.photo-fill')).toHaveLength(1)
    expect(wrapper.findAll('#pf-product')).toHaveLength(1)

    await findButton(wrapper, '一句话填表').trigger('click')
    expect(wrapper.findAll('.intent-fill')).toHaveLength(1)
    expect(wrapper.findAll('.photo-fill')).toHaveLength(0)
    expect(wrapper.findAll('#pf-product')).toHaveLength(1)
  })

  it('导入商品链接后只写入勾选字段，已填卖点默认保留', async () => {
    mockedImportCompetitor.mockResolvedValue({
      product: { name: '保温杯', specs: '500 mL', selling_points: '防漏', quote: { amount_minor: 1999, currency: 'USD' } },
      demo: false,
    })
    const wrapper = await mountWorkbench(makeRouter())
    const name = wrapper.get<HTMLInputElement>('#pf-product')
    const specs = wrapper.get<HTMLTextAreaElement>('#pf-params')
    const sellingPoints = wrapper.get<HTMLTextAreaElement>('#pf-selling-points')
    await sellingPoints.setValue('自有文案')
    await findButton(wrapper, '链接填表').trigger('click')
    await wrapper.get('input[aria-label="商品链接"]').setValue('https://example.com/product')
    await findButton(wrapper, '导入资料').trigger('click')
    await flushPromises()

    expect(mockedImportCompetitor).toHaveBeenCalledWith('https://example.com/product', expect.any(AbortSignal))
    expect(name.element.value).toBe('')
    const preview = wrapper.get('.import-preview')
    expect(preview.text()).not.toContain('报价')
    expect(preview.get<HTMLInputElement>('input[value="sellingPoints"]').element.checked).toBe(false)
    await findButton(wrapper, '填入所选资料').trigger('click')
    expect(name.element.value).toBe('保温杯')
    expect(specs.element.value).toBe('500 mL')
    expect(sellingPoints.element.value).toBe('自有文案')
    wrapper.unmount()
  })

  it('AI 写入字段显示黄标，用户输入后摘除', async () => {
    mockedParse.mockResolvedValue(intent({ product: '保温杯', inferred: ['product'] }))
    const wrapper = await mountWorkbench(makeRouter())

    await findButton(wrapper, '一句话填表').trigger('click')
    await wrapper.find('.intent-fill input.control').setValue('卖保温杯')
    await findButton(wrapper, '解析并填入').trigger('click')
    await flushPromises()

    const product = wrapper.find('#pf-product')
    expect((product.element as HTMLInputElement).value).toBe('保温杯')
    expect(wrapper.text()).toContain('AI 推测，请确认')

    await product.setValue('我的保温杯')
    await flushPromises()

    expect(wrapper.text()).not.toContain('AI 推测，请确认')
  })
})
