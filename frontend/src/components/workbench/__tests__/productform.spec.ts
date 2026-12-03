import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { defineComponent, h } from 'vue'

vi.mock('@/api/endpoints/catalog', () => ({ getCatalog: vi.fn() }))

import { getCatalog } from '@/api/endpoints/catalog'
import type { CatalogResponse } from '@/api/endpoints/catalog'
import type { Task, TaskInfo } from '@/api/endpoints/tasks'
import ProductForm from '@/components/workbench/ProductForm.vue'
import { deriveSectionStates } from '@/composables/useTaskStream'

const mockedGetCatalog = vi.mocked(getCatalog)

const CATALOG: CatalogResponse = {
  version: 'testsuite',
  categories: [
    '3C电子',
    '家居生活',
    '家具家居',
    '户外运动',
    '户外用品',
    '美妆个护',
    '母婴玩具',
    '医疗器械',
    '宠物用品',
    '服饰鞋包',
    '服装鞋帽',
    '皮具箱包',
    '食品饮料',
    '汽车用品',
    '汽车配件',
    '五金工具',
    '办公文具',
    '珠宝饰品',
    '运动健身',
    '园艺工具',
    '其他',
  ],
  platforms: [
    { group: '主流平台', items: ['Amazon', 'TikTok Shop'] },
    { group: '自建渠道', items: ['独立站'] },
  ],
  markets: [{ group: '北美', items: ['美国', '加拿大'] }],
  languages: [
    { value: 'English', zh: '英语' },
    { value: 'Español', zh: '西班牙语' },
    { value: 'Deutsch', zh: '德语' },
    { value: 'Français', zh: '法语' },
  ],
  defaults: { 美国: 'English' },
}

function blank(overrides: Partial<TaskInfo> = {}): TaskInfo {
  return {
    product: '',
    selling_points: '',
    params: '',
    category: '',
    platform: '',
    market: '',
    languages: [],
    ...overrides,
  }
}

function mountForm(info: TaskInfo = blank(), submitting = false) {
  return mount(ProductForm, {
    props: { modelValue: info, submitting },
    global: {
      plugins: [createPinia()],
      stubs: {
        FieldPopover: defineComponent({
          props: ['open', 'id', 'role', 'label'],
          setup(props, { slots }) {
            return () => h('div', [
              slots.default?.(),
              props.open ? h('div', { id: props.id, role: props.role, 'aria-label': props.label }, slots.panel?.()) : null,
            ])
          },
        }),
      },
    },
    // 聚焦断言依赖元素真实挂载在 document 上。
    attachTo: document.body,
  })
}

type FormWrapper = ReturnType<typeof mountForm>

/** 模拟父级 v-model：把最近一次 update:modelValue 回灌成 props。 */
async function syncModel(wrapper: FormWrapper): Promise<void> {
  const events = wrapper.emitted('update:modelValue') as [TaskInfo][] | undefined
  if (!events?.length) return
  await wrapper.setProps({ modelValue: events[events.length - 1][0] })
  await flushPromises()
}

function button(wrapper: FormWrapper, text: string) {
  const found = wrapper.findAll('button').find((item) => item.text() === text)
  if (!found) throw new Error(`未找到按钮：${text}`)
  return found
}

beforeEach(() => {
  document.body.innerHTML = ''
  mockedGetCatalog.mockReset()
  mockedGetCatalog.mockResolvedValue(CATALOG)
})

describe('ProductForm', () => {
  it('类目来自 catalog 并含「帮我推荐」占位', async () => {
    const wrapper = mountForm()
    await flushPromises()

    const trigger = wrapper.get('#pf-category')
    expect(trigger.text()).toBe('帮我推荐')
    await trigger.trigger('click')
    const options = wrapper.findAll('[role="listbox"] [role="option"]').map((option) => option.text())
    expect(options[0]).toBe('帮我推荐')
    expect(options).toContain('3C电子')
    expect(options).toContain('其他')
    expect(options).toHaveLength(CATALOG.categories.length + 1)
  })

  it('平台/市场按 catalog 分组渲染', async () => {
    const wrapper = mountForm()
    await flushPromises()

    const platform = wrapper.get('#pf-platform')
    await platform.trigger('click')
    expect(wrapper.findAll('[role="listbox"] [role="group"]')).toHaveLength(2)
    const option = wrapper.findAll('[aria-label="主流平台"] [role="option"]').find((item) => item.text() === 'Amazon')
    expect(option).toBeDefined()
    await option?.trigger('click')
    await syncModel(wrapper)
    expect(platform.text()).toBe('Amazon')

    await wrapper.get('#pf-market').trigger('click')
    expect(wrapper.findAll('[aria-label="北美"] [role="option"]').map((entry) => entry.text())).toContain('美国')
  })

  it('产品名为空时提示「请填写产品名」并聚焦产品名输入框，不触发提交', async () => {
    const wrapper = mountForm()
    await flushPromises()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('.form-error').text()).toBe('请填写产品名')
    expect(document.activeElement).toBe(wrapper.find('#pf-product').element)
    expect(wrapper.emitted('submit')).toBeUndefined()
  })

  it('填写产品名后提交，携带完整 7 字段', async () => {
    const wrapper = mountForm()
    await flushPromises()

    const input = wrapper.find('#pf-product')
    await input.setValue('保温杯')
    await syncModel(wrapper)

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('.form-error').exists()).toBe(false)
    const submitted = wrapper.emitted('submit')?.[0][0] as TaskInfo
    expect(submitted.product).toBe('保温杯')
    expect(Object.keys(submitted)).toHaveLength(7)
  })

  it('「清空资料」弹出二次确认，取消后不清空', async () => {
    const wrapper = mountForm(blank({ product: '保温杯', selling_points: '防漏' }))
    await flushPromises()

    await button(wrapper, '清空资料').trigger('click')
    expect(wrapper.find('[role="dialog"]').exists()).toBe(true)

    await button(wrapper, '取消').trigger('click')
    expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    expect((wrapper.props('modelValue') as TaskInfo).product).toBe('保温杯')
  })

  it('确认清空后 7 项资料归零', async () => {
    const wrapper = mountForm(
      blank({
        product: '保温杯',
        selling_points: '防漏',
        params: '500ml',
        category: '家居生活',
        platform: 'Amazon',
        market: '美国',
        languages: ['English'],
      }),
    )
    await flushPromises()

    await button(wrapper, '清空资料').trigger('click')
    await button(wrapper, '确认清空').trigger('click')

    const cleared = wrapper.emitted('update:modelValue')?.at(-1)?.[0] as TaskInfo
    expect(cleared).toEqual(blank())
  })

  it('语言最多选 3 种，已满后其余禁选', async () => {
    const wrapper = mountForm()
    await flushPromises()

    for (const value of ['English', 'Español', 'Deutsch']) {
      await wrapper.get(`button.lang-chip[value="${value}"]`).trigger('click')
      await syncModel(wrapper)
    }

    expect((wrapper.props('modelValue') as TaskInfo).languages).toEqual([
      'English',
      'Español',
      'Deutsch',
    ])
    expect(wrapper.get('button.lang-chip[value="Français"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('button.lang-chip[value="English"]').attributes('disabled')).toBeUndefined()
    expect(wrapper.get('button.lang-chip[value="English"]').attributes('aria-pressed')).toBe('true')
  })

  it('再次点击已选语言可取消，取消后恢复可选', async () => {
    const wrapper = mountForm(blank({ languages: ['English', 'Español', 'Deutsch'] }))
    await flushPromises()

    expect(wrapper.get('button.lang-chip[value="Français"]').attributes('disabled')).toBeDefined()

    await wrapper.get('button.lang-chip[value="Deutsch"]').trigger('click')
    await syncModel(wrapper)

    expect((wrapper.props('modelValue') as TaskInfo).languages).toEqual(['English', 'Español'])
    expect(wrapper.get('button.lang-chip[value="Français"]').attributes('disabled')).toBeUndefined()
  })

  it('submitting 时提交按钮禁用', async () => {
    const wrapper = mountForm(blank({ product: '保温杯' }), true)
    await flushPromises()

    expect(button(wrapper, '生成中…').attributes('disabled')).toBeDefined()
  })
})

describe('四段状态推导', () => {
  function makeTask(overrides: Partial<Task> = {}): Task {
    return {
      id: 't1',
      status: 'running',
      stage: '',
      progress: 0,
      error: '',
      created: 0,
      info: blank(),
      sections: { insight: '', listing: '', compliance: '', quality: '' },
      compliance_rows: [],
      demo: false,
      demo_notice: '',
      ...overrides,
    }
  }

  it('未载入任务时四段均为等待', () => {
    expect(deriveSectionStates(null)).toEqual({
      insight: 'waiting',
      listing: 'waiting',
      compliance: 'waiting',
      quality: 'waiting',
    })
  })

  it('当前 stage=生成中，已有内容=已完成，其余等待', () => {
    const task = makeTask({
      stage: 'listing',
      sections: { insight: '# 洞察', listing: '', compliance: '', quality: '' },
    })
    expect(deriveSectionStates(task)).toEqual({
      insight: 'done',
      listing: 'running',
      compliance: 'waiting',
      quality: 'waiting',
    })
  })

  it('failed 且 stage 对应的段落为失败，其前段仍已完成', () => {
    const task = makeTask({
      status: 'failed',
      stage: 'compliance',
      error: '模型超时',
      sections: { insight: '# 洞察', listing: '# 文案', compliance: '', quality: '' },
    })
    expect(deriveSectionStates(task)).toEqual({
      insight: 'done',
      listing: 'done',
      compliance: 'failed',
      quality: 'waiting',
    })
  })

  it('done 后四段均为已完成', () => {
    const task = makeTask({ status: 'done' })
    expect(deriveSectionStates(task)).toEqual({
      insight: 'done',
      listing: 'done',
      compliance: 'done',
      quality: 'done',
    })
  })
})
