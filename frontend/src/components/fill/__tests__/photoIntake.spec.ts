import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { recognizeDocument, recognizeProductTable } from '@/api/endpoints/photoIntake'
import type { TaskInfo } from '@/api/endpoints/tasks'
import ProductTableFill from '@/components/fill/ProductTableFill.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import TranslationSourceImport from '@/components/translate/TranslationSourceImport.vue'
import { extractFile } from '@/api/endpoints/fileIntake'
import { useCatalogStore } from '@/stores/catalog'

vi.mock('@/api/endpoints/photoIntake', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/api/endpoints/photoIntake')>(),
  recognizeDocument: vi.fn(),
  recognizeProductTable: vi.fn(),
}))
vi.mock('@/api/endpoints/fileIntake', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/api/endpoints/fileIntake')>(),
  extractFile: vi.fn(),
}))

const blank: TaskInfo = {
  product: '', selling_points: '', params: '', category: '', platform: '', market: '', languages: [],
}
let wrapper: VueWrapper | undefined

async function upload(name = 'scan.jpg', type = 'image/jpeg', camera = false): Promise<void> {
  const input = wrapper!.get(camera ? 'input[capture]' : 'input[type="file"]:not([capture])')
  Object.defineProperty(input.element, 'files', {
    value: [new File(['data'], name, { type })], configurable: true,
  })
  await input.trigger('change')
}

async function click(label: string): Promise<void> {
  const button = wrapper!.findAll('button').find((item) => item.text().startsWith(label))
  expect(button).toBeDefined()
  await button!.trigger('click')
}

beforeEach(() => vi.resetAllMocks())
afterEach(() => { wrapper?.unmount(); wrapper = undefined })

describe('照片资料导入', () => {
  it('识别文字须经核对，编辑后追加并保留原文', async () => {
    vi.mocked(recognizeDocument).mockResolvedValue({
      text: '型号 SC-100\n功率 220 W', warnings: ['功率栏请复核'], demo: false,
    })
    wrapper = mount(TranslationSourceImport, { props: { original: '第一页', disabled: false } })
    await upload('scan.jpg', 'image/jpeg', true)
    expect(recognizeDocument).not.toHaveBeenCalled()
    await click('识别原文')
    await flushPromises()
    expect(wrapper.text()).toContain('功率栏请复核')
    expect(wrapper.emitted('apply')).toBeUndefined()
    await wrapper.find('textarea').setValue('型号 SC-120\n功率 220 W')
    await click('追加到原文')
    expect(wrapper.emitted('apply')).toEqual([['第一页\n\n型号 SC-120\n功率 220 W']])
  })

  it('翻译共用一个导入区，上传文档提取原文并清除上一张照片', async () => {
    vi.mocked(extractFile).mockResolvedValue({ text: '来自说明书的原文', tables: [], truncated: false })
    wrapper = mount(TranslationSourceImport, { props: { original: '已有原文', disabled: false } })
    expect(wrapper.findAll('.file-intake')).toHaveLength(1)
    expect(wrapper.get('.file-intake').text()).toContain('拍摄文档')
    await upload()
    expect(wrapper.text()).toContain('scan.jpg')

    await upload('说明书.pdf', 'application/pdf')
    await flushPromises()
    expect(vi.mocked(extractFile).mock.calls[0][0].name).toBe('说明书.pdf')
    expect(recognizeDocument).not.toHaveBeenCalled()
    expect(wrapper.emitted('apply')).toEqual([['来自说明书的原文']])
    expect(wrapper.text()).not.toContain('scan.jpg')
  })

  it('多商品先选行，只预选可用的空白字段', async () => {
    const pinia = createPinia()
    useCatalogStore(pinia).data = {
      version: 'test', categories: [], platforms: [{ group: '平台', items: ['Amazon'] }],
      markets: [], languages: [], defaults: {},
    }
    vi.mocked(recognizeProductTable).mockResolvedValue({
      products: [
        { label: '第 2 行', fields: { product: '杯子', params: '500 mL' }, uncertain: [], evidence: {} },
        {
          label: '第 3 行', fields: { product: '碗', params: '800 mL', platform: 'Amazon', category: '未知类目' },
          uncertain: ['platform'], evidence: { params: '容量 800 mL' },
        },
      ], warnings: [], demo: false,
    })
    wrapper = mount(ProductTableFill, {
      props: { modelValue: { ...blank, product: '已有商品' } },
      global: { plugins: [pinia] },
    })
    await upload()
    await click('识别表格')
    await flushPromises()
    expect(wrapper.findAll('.field-row')).toHaveLength(0)
    wrapper.getComponent(FieldSelect).vm.$emit('update:modelValue', '1')
    await flushPromises()
    const checked = wrapper.findAll<HTMLInputElement>('.field-row input').filter((item) => item.element.checked)
    expect(checked.map((item) => item.element.value)).toEqual(['params'])
    expect(wrapper.text()).toContain('容量 800 mL')
    await click('一键填入')
    expect(wrapper.emitted('apply')).toEqual([[{ params: '800 mL' }, []]])
  })

  it('换图令前一次识别失效', async () => {
    let finish!: (value: Awaited<ReturnType<typeof recognizeProductTable>>) => void
    vi.mocked(recognizeProductTable).mockImplementation(() => new Promise((resolve) => { finish = resolve }))
    wrapper = mount(ProductTableFill, {
      props: { modelValue: blank },
      global: { plugins: [createPinia()] },
    })
    await upload('first.jpg')
    await click('识别表格')
    const signal = vi.mocked(recognizeProductTable).mock.calls[0][1]
    await upload('second.jpg')
    finish({ products: [{ label: '旧结果', fields: { product: '旧结果' }, uncertain: [], evidence: {} }], warnings: [], demo: false })
    await flushPromises()
    expect(signal.aborted).toBe(true)
    expect(wrapper.text()).not.toContain('旧结果')
    expect(wrapper.text()).toContain('second.jpg')
  })
})
