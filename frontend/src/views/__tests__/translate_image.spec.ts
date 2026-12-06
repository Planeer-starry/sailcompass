import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'

vi.mock('@/api/endpoints/catalog', () => ({ getCatalog: vi.fn() }))
vi.mock('@/api/endpoints/tasks', () => ({ getTask: vi.fn() }))
vi.mock('@/api/endpoints/translate', () => ({ translate: vi.fn() }))
vi.mock('@/api/endpoints/ask', () => ({ ask: vi.fn() }))
vi.mock('@/api/endpoints/images', () => ({
  deleteImages: vi.fn(),
  generateImages: vi.fn(),
  listImages: vi.fn(),
  analyzeImage: vi.fn(),
}))

import { getCatalog } from '@/api/endpoints/catalog'
import type { CatalogResponse } from '@/api/endpoints/catalog'
import { translate } from '@/api/endpoints/translate'
import { ask } from '@/api/endpoints/ask'
import { ApiError } from '@/api/client'
import { deleteImages, generateImages, listImages } from '@/api/endpoints/images'
import { getTask, type Task } from '@/api/endpoints/tasks'
import type { ImageAsset } from '@/api/endpoints/images'
import Translate from '@/views/Translate.vue'
import FieldMultiSelect from '@/components/common/FieldMultiSelect.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import MarketStyleField from '@/components/common/MarketStyleField.vue'
import ImageStudio from '@/views/ImageStudio.vue'

const mockedCatalog = vi.mocked(getCatalog)
const mockedTranslate = vi.mocked(translate)
const mockedAsk = vi.mocked(ask)
const mockedGenerate = vi.mocked(generateImages)
const mockedList = vi.mocked(listImages)
const mockedDelete = vi.mocked(deleteImages)

const CATALOG: CatalogResponse = {
  version: 'testsuite',
  categories: ['3C电子'],
  platforms: [{ group: '主流平台', items: ['Amazon'] }],
  markets: [{ group: '北美', items: ['美国'] }, { group: '亚洲', items: ['日本'] }],
  languages: [
    { value: 'English', zh: '英语' },
    { value: 'Deutsch', zh: '德语' },
    { value: 'Français', zh: '法语' },
    { value: 'Español', zh: '西班牙语' },
  ],
  defaults: { 美国: 'English' },
}

const TRANSLATION = `## English

Vacuum bottle 500ml keeps drinks hot for 12 hours.

### 中文对照

保温杯 500ml，保温 12 小时。

## Deutsch

Thermosflasche 500ml hält Getränke 12 Stunden warm.

### 中文对照

德语中文对照：保温杯 500ml，保温 12 小时。
`

const ASSETS: ImageAsset[] = [
  {
    id: 1,
    kind: 'main',
    scene: 'outdoor',
    url: 'https://cdn.example.com/a.png',
    demo: true,
    created_at: 2,
  },
  {
    id: 2,
    kind: 'detail',
    scene: 'home',
    url: 'https://cdn.example.com/b.png',
    demo: false,
    created_at: 1,
  },
]

function mountTranslate(): VueWrapper {
  return mount(Translate, { global: { plugins: [createPinia()] } })
}

function mountImageStudio(props: { report?: string } = {}): VueWrapper {
  return mount(ImageStudio, { props, global: { plugins: [createPinia()], stubs: { teleport: true } } })
}

async function pickLanguages(wrapper: VueWrapper, labels: string[]): Promise<void> {
  for (const label of labels) {
    const chip = wrapper.findAll('button.lang-chip').find((item) => item.text() === label)
    expect(chip, `语言 ${label} 应可选`).toBeTruthy()
    await chip!.trigger('click')
  }
}

describe('Translate.vue', () => {
  beforeEach(() => {
    mockedCatalog.mockResolvedValue(CATALOG)
    mockedTranslate.mockReset()
    mockedAsk.mockReset()
    mockedList.mockResolvedValue({ images: [] })
    mockedGenerate.mockReset()
  })

  it('从 catalog 渲染 32 语言多选并限制最多 3 种', async () => {
    const wrapper = mountTranslate()
    await flushPromises()

    expect(wrapper.findAll('button.lang-chip')).toHaveLength(4)

    await pickLanguages(wrapper, ['英语', '德语', '法语'])
    expect(wrapper.text()).toContain('已选 3/3')

    const blocked = wrapper.findAll('button.lang-chip').find((item) => item.text() === '西班牙语')
    expect(blocked).toBeTruthy()
    expect(blocked!.attributes('disabled')).toBeDefined()

    // 即使禁用按钮被脚本触发，也不得越过 3 种上限。
    await blocked!.trigger('click')
    expect(blocked!.attributes('aria-pressed')).toBe('false')
    expect(wrapper.text()).toContain('已选 3/3')
  })

  it('提交后按语言分节切换并显示每节中文对照', async () => {
    mockedTranslate.mockResolvedValue({
      translation: TRANSLATION, localization: { market: '美国', market_style: 'evidence' },
    })
    const wrapper = mountTranslate()
    await flushPromises()

    await wrapper.find('#tr-text').setValue('保温杯 500ml 保冷 12 小时。')
    const fields = wrapper.findAllComponents({ name: 'FieldSelect' })
    fields.find((field) => field.props('inputId') === 'tr-market')!.vm.$emit('update:modelValue', '美国')
    fields.find((field) => field.props('inputId') === 'tr-platform')!.vm.$emit('update:modelValue', 'Amazon')
    await flushPromises()
    wrapper.getComponent(MarketStyleField).getComponent(FieldSelect).vm.$emit('update:modelValue', 'evidence')
    await pickLanguages(wrapper, ['英语', '德语'])
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mockedTranslate).toHaveBeenCalledWith(
      '保温杯 500ml 保冷 12 小时。',
      '商品上架文案',
      ['English', 'Deutsch'],
      '',
      '美国',
      'Amazon',
      undefined,
      'evidence',
    )
    expect(wrapper.text()).toContain('翻译完成 · 2 种语言')
    expect(wrapper.text()).toContain('美国 · 参数与证据 · 已应用')
    expect(wrapper.text()).toContain('保温杯 500ml，保温 12 小时。')
    expect(wrapper.text()).toContain('中文对照')

    const germanTab = wrapper.findAll('button.tab').find((item) => item.text() === '德语')
    expect(germanTab).toBeTruthy()
    await germanTab!.trigger('click')
    expect(wrapper.text()).toContain('德语中文对照：保温杯 500ml，保温 12 小时。')
    expect(wrapper.text()).toContain('Thermosflasche 500ml')
    expect(wrapper.text()).not.toContain('Vacuum bottle 500ml')
  })

  it('初始为空态，失败时展示错误并可重试', async () => {
    mockedTranslate.mockRejectedValue(new Error('翻译失败：模型不可用'))
    const wrapper = mountTranslate()
    await flushPromises()

    expect(wrapper.text()).toContain('译文会显示在这里')

    await wrapper.find('#tr-text').setValue('保温杯 500ml 保冷 12 小时。')
    await pickLanguages(wrapper, ['英语'])
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('翻译失败：模型不可用')
    expect(wrapper.find('#tr-text').element).toHaveProperty('value', '保温杯 500ml 保冷 12 小时。')
  })

  it('按当前市场和风格解析理由，切换市场后不展示旧回复', async () => {
    mockedAsk.mockResolvedValueOnce({ answer: '参数清楚时，买家能直接比较可用规格。', demo: false })
    const wrapper = mountTranslate()
    await flushPromises()
    const market = wrapper.findAllComponents({ name: 'FieldSelect' }).find((item) => item.props('inputId') === 'tr-market')!
    market.vm.$emit('update:modelValue', '美国')
    await flushPromises()
    const field = wrapper.getComponent(MarketStyleField)
    expect(field.text()).toContain('市场预设')
    expect(mockedAsk).not.toHaveBeenCalled()
    field.getComponent(FieldSelect).vm.$emit('update:modelValue', 'evidence')
    await flushPromises()
    await field.get('button.reason-button').trigger('click')
    await flushPromises()
    expect(mockedAsk).toHaveBeenCalledWith(expect.stringContaining('面向美国，采用「参数与证据」'), [], undefined,
      { signal: expect.any(AbortSignal) })
    expect(field.text()).toContain('参数清楚时，买家能直接比较可用规格。')

    let finish!: (value: Awaited<ReturnType<typeof ask>>) => void
    mockedAsk.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
    await field.get('button.reason-button').trigger('click')
    const signal = mockedAsk.mock.calls.at(-1)?.[3]?.signal
    market.vm.$emit('update:modelValue', '日本')
    await flushPromises()
    expect(signal?.aborted).toBe(true)
    finish({ answer: '已取消的旧解析', demo: false })
    await flushPromises()
    expect(field.text()).toContain('使用细节')
    expect(field.text()).not.toContain('已取消的旧解析')
    wrapper.unmount()
  })
})

describe('ImageStudio.vue', () => {
  beforeEach(() => {
    mockedList.mockResolvedValue({ images: ASSETS })
    mockedDelete.mockReset()
    mockedGenerate.mockReset()
    mockedCatalog.mockResolvedValue(CATALOG)
    mockedTranslate.mockReset()
    mockedAsk.mockReset()
    vi.mocked(getTask).mockReset()
  })

  it('图集来自 listImages(60)，每条含 AI 角标（demo 标演示）', async () => {
    const wrapper = mountImageStudio()
    await flushPromises()

    expect(mockedList).toHaveBeenCalledWith(60)
    expect(wrapper.text()).toContain('图集共 2 张')

    const items = wrapper.findAll('.gallery-item')
    expect(items).toHaveLength(2)
    expect(wrapper.findAll('.gallery-grid img').map((img) => img.attributes('src'))).toEqual([
      'https://cdn.example.com/a.png',
      'https://cdn.example.com/b.png',
    ])
    items.forEach((item) => expect(item.text()).toContain('AI 生成'))
    expect(items[0].text()).toContain('演示')
    expect(items[1].text()).not.toContain('演示')
  })

  it('确认后调用批量删除接口并刷新图集，取消不删除', async () => {
    mockedDelete.mockResolvedValue({ deleted_ids: [1] })
    const wrapper = mountImageStudio()
    await flushPromises()

    await wrapper.findAll('.gallery-item input[type="checkbox"]')[0].setValue(true)
    const remove = wrapper.findAll('button').find((item) => item.text().startsWith('删除'))
    expect(remove).toBeTruthy()
    expect(remove!.attributes('disabled')).toBeUndefined()

    await remove!.trigger('click')
    const dialog = wrapper.get('[role="dialog"]')
    expect(dialog.text()).toContain('删除 1 张图片？')
    expect(wrapper.findAll('.gallery-item')).toHaveLength(2)
    expect(mockedDelete).not.toHaveBeenCalled()
    await dialog.get('button:first-child').trigger('click')
    expect(mockedDelete).not.toHaveBeenCalled()

    await remove!.trigger('click')
    mockedList.mockResolvedValue({ images: [ASSETS[1]] })
    await wrapper.get('.gallery-confirm-delete').trigger('click')
    await flushPromises()
    expect(mockedDelete).toHaveBeenCalledWith([1], expect.any(AbortSignal))
    expect(wrapper.findAll('.gallery-item')).toHaveLength(1)
    expect(wrapper.findAll('.gallery-grid img').map((img) => img.attributes('src'))).toEqual([
      'https://cdn.example.com/b.png',
    ])
    expect(wrapper.text()).toContain('已删除 1 张图片')
    wrapper.unmount()
  })

  it('删除接口未接通时保留图片和勾选状态', async () => {
    mockedDelete.mockRejectedValue(new ApiError('HTTP_404', 'Not Found', undefined, 404))
    const wrapper = mountImageStudio()
    await flushPromises()
    const checkbox = wrapper.get<HTMLInputElement>('.gallery-item input[type="checkbox"]')
    await checkbox.setValue(true)
    await wrapper.get('.gallery-actions .danger').trigger('click')
    await wrapper.get('.gallery-confirm-delete').trigger('click')
    await flushPromises()

    expect(wrapper.get('.gallery-delete-error').text()).toContain('尚未接入图片删除')
    expect(wrapper.findAll('.gallery-item')).toHaveLength(2)
    expect(checkbox.element.checked).toBe(true)
    wrapper.unmount()
  })

  it('生成后展示当前大图与演示角标', async () => {
    mockedGenerate.mockResolvedValue({
      images: [{ url: 'https://cdn.example.com/gen.png' }],
      demo: true,
    })
    const wrapper = mountImageStudio()
    await flushPromises()

    await wrapper.find('#im-product').setValue('保温杯')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mockedGenerate).toHaveBeenCalledWith(
      expect.objectContaining({
        product: '保温杯',
        image_kind: 'main',
        scene: 'outdoor',
        count: 1,
      }),
    )
    expect(wrapper.find('.hero img').attributes('src')).toBe('https://cdn.example.com/gen.png')
    expect(wrapper.find('.hero').text()).toContain('AI 生成')
    expect(wrapper.find('.hero').text()).toContain('演示')
  })

  it('按类型保留成功图片，重试只提交失败类型', async () => {
    mockedGenerate
      .mockResolvedValueOnce({
        images: [{ url: 'https://cdn.example.com/main.png' }], localization: { market: '日本', market_style: 'soft' },
      })
      .mockRejectedValueOnce(new Error('暂时不可用'))
      .mockResolvedValueOnce({ images: [{ url: 'https://cdn.example.com/detail.png' }] })
    const wrapper = mountImageStudio()
    await flushPromises()
    const market = wrapper.findAllComponents({ name: 'FieldSelect' }).find((field) => field.props('inputId') === 'im-market')!
    market.vm.$emit('update:modelValue', '美国')
    await flushPromises()
    expect(wrapper.getComponent(MarketStyleField).text()).toContain('清晰棚拍')
    market.vm.$emit('update:modelValue', '日本')
    await flushPromises()
    expect(wrapper.getComponent(MarketStyleField).text()).toContain('柔光简约')
    mockedAsk.mockResolvedValueOnce({ answer: '演示回答', demo: true })
    await wrapper.getComponent(MarketStyleField).get('button.reason-button').trigger('click')
    await flushPromises()
    expect(mockedAsk).toHaveBeenCalledWith(expect.stringContaining('图种为主图，场景为户外，采用「柔光简约」'), [], undefined,
      { signal: expect.any(AbortSignal) })
    expect(wrapper.text()).toContain('当前为演示模式，已保留风格参考')
    expect(wrapper.text()).not.toContain('演示回答')
    await wrapper.get('#im-product').setValue('保温杯')
    wrapper.getComponent(FieldMultiSelect).vm.$emit('update:modelValue', ['main', 'detail'])
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(wrapper.findAll('.result-group img').map((image) => image.attributes('src'))).toEqual([
      'https://cdn.example.com/main.png',
    ])
    expect(wrapper.text()).toContain('详情图（1 张）暂时不可用')
    const retry = wrapper.findAll('button').find((button) => button.text() === '重试未完成')
    expect(retry).toBeDefined()
    await retry?.trigger('click')
    await flushPromises()
    expect(mockedGenerate.mock.calls.map(([body]) => body.image_kind)).toEqual(['main', 'detail', 'detail'])
    expect(mockedGenerate.mock.calls.map(([body]) => [body.market, body.market_style])).toEqual([
      ['日本', 'soft'], ['日本', 'soft'], ['日本', 'soft'],
    ])
    expect(wrapper.text()).toContain('已确认应用于 1 / 2 张')
    expect(wrapper.findAll('.result-group img').map((image) => image.attributes('src'))).toEqual([
      'https://cdn.example.com/main.png', 'https://cdn.example.com/detail.png',
    ])
    wrapper.unmount()
  })

  it('从报告导入上架文案卖点，并将编辑后的描述交给生图接口', async () => {
    const task: Task = {
      id: 'test-report', status: 'done', stage: '', progress: 4, error: '', created: 1, demo: false, demo_notice: '',
      info: { product: '保温杯', selling_points: '原始卖点', params: '', category: '', platform: '', market: '', languages: [] },
      sections: { insight: '', listing: '## 中文上架文案\n\n### 五点描述\n- **防漏杯盖**\n- 容量 500 mL\n\n### 后台关键词\n- 不应带入', compliance: '', quality: '' },
      compliance_rows: [],
    }
    const mockedTask = vi.mocked(getTask)
    mockedTask.mockResolvedValue({ task })
    mockedGenerate.mockResolvedValue({ images: [{ url: 'https://cdn.example.com/gen.png' }] })
    const wrapper = mountImageStudio({ report: task.id })
    await flushPromises()

    expect(wrapper.get('#im-product').element).toHaveProperty('value', '保温杯')
    expect(wrapper.get('#im-desc').element).toHaveProperty('value', '- 防漏杯盖\n- 容量 500 mL')
    expect(mockedGenerate).not.toHaveBeenCalled()
    await wrapper.get('#im-desc').setValue('防漏杯盖，室内自然光')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mockedGenerate).toHaveBeenCalledWith(expect.objectContaining({ description: '防漏杯盖，室内自然光' }))
    wrapper.unmount()
  })
})
