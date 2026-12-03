import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'

vi.mock('@/api/endpoints/tasks', () => ({
  getTask: vi.fn(),
  retryTask: vi.fn(),
}))

const { routeState } = vi.hoisted(() => ({
  routeState: {
    taskId: 'task-1' as string | undefined,
    section: undefined as string | undefined,
  },
}))

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: routeState }),
  useRouter: () => ({ replace: vi.fn() }),
}))

import { getTask } from '@/api/endpoints/tasks'
import type { Task, TaskInfo, TaskSections } from '@/api/endpoints/tasks'
import SectionTabs from '@/components/report/SectionTabs.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import ProductSummary from '@/components/report/ProductSummary.vue'
import StageProgress from '@/components/workbench/StageProgress.vue'
import Report from '@/views/Report.vue'

const mockedGetTask = vi.mocked(getTask)

const INFO: TaskInfo = {
  product: '保温杯',
  selling_points: '12 小时保温、防漏',
  params: '500ml',
  category: '家居生活',
  platform: 'Amazon',
  market: '美国',
  languages: ['English', 'Deutsch'],
}

const EMPTY_SECTIONS: TaskSections = { insight: '', listing: '', compliance: '', quality: '' }

function makeTask(overrides: Partial<Task> = {}): Task {
  return {
    id: 'task-1',
    status: 'running',
    stage: '',
    progress: 0,
    error: '',
    created: 0,
    info: { ...INFO, languages: [...INFO.languages] },
    sections: { ...EMPTY_SECTIONS },
    compliance_rows: [],
    demo: false,
    demo_notice: '',
    ...overrides,
  }
}

const DONE_TASK = makeTask({
  status: 'done',
  sections: {
    insight: '## 市场机会\n\n北美保温杯需求稳定。',
    listing: '## 商品标题\n\n12 小时保温杯',
    compliance: '## 合规提示\n\n注意 FDA 声明。',
    quality: '## 质检结论\n\n整体通过。',
  },
})

let reportWrapper: ReturnType<typeof mountReport> | null = null

function mountReport() {
  return mount(Report, { global: { plugins: [createPinia()] } })
}

beforeEach(() => {
  routeState.taskId = 'task-1'
  routeState.section = undefined
  mockedGetTask.mockReset()
})

afterEach(() => {
  reportWrapper?.unmount()
  reportWrapper = null
})

describe('SectionTabs', () => {
  const sections: TaskSections = { insight: '# 洞察', listing: '', compliance: '', quality: '' }

  it('桌面渲染进度条与四标签，listing 使用首次完整文案', async () => {
    const wrapper = mount(SectionTabs, { props: { sections, activeSection: 'insight' } })

    expect(wrapper.findAll('.progress-dot')).toHaveLength(4)
    const tabs = wrapper.findAll('.tabs-desktop .tab')
    expect(tabs.map((tab) => tab.text())).toEqual([
      '市场洞察',
      '上架文案（商品详情页内容）',
      '合规体检',
      '交叉质检',
    ])
    expect(tabs[0].attributes('aria-selected')).toBe('true')

    await tabs[2].trigger('click')
    expect(wrapper.emitted('change')?.[0]).toEqual(['compliance'])
  })

  it('移动端一行选择器切换段落并 emit change', async () => {
    const wrapper = mount(SectionTabs, { props: { sections, activeSection: 'insight' } })

    const select = wrapper.getComponent({ name: 'FieldSelect' })
    expect(select.props('options')).toHaveLength(4)

    select.vm.$emit('update:modelValue', 'listing')
    expect(wrapper.emitted('change')?.[0]).toEqual(['listing'])
  })

  it('点击当前段不重复触发 change', async () => {
    const wrapper = mount(SectionTabs, { props: { sections, activeSection: 'insight' } })

    await wrapper.findAll('.tabs-desktop .tab')[0].trigger('click')
    expect(wrapper.emitted('change')).toBeUndefined()
  })
})

describe('MarkdownView', () => {
  it('生成 h2/h3 目录锚点并清洗危险内容', () => {
    const wrapper = mount(MarkdownView, {
      props: {
        content:
          '## 市场机会\n\n正文内容\n\n### 细分人群\n\n<script>alert(1)</script><a href="javascript:alert(2)">点我</a>',
      },
    })

    expect(wrapper.find('.md-body script').exists()).toBe(false)
    expect(wrapper.html()).not.toContain('javascript:')

    const links = wrapper.findAll('.md-toc-link')
    expect(links.map((link) => link.text())).toEqual(['市场机会', '细分人群'])

    const headings = wrapper.findAll('.md-body h2, .md-body h3')
    expect(headings).toHaveLength(2)
    const ids = headings.map((heading) => heading.attributes('id'))
    expect(ids[0]).toBeTruthy()
    expect(ids[1]).toBeTruthy()
    expect(ids[0]).not.toBe(ids[1])
    expect(links[0].attributes('href')).toBe(`#${ids[0]}`)
    expect(links[1].attributes('href')).toBe(`#${ids[1]}`)
  })

  it('没有任何标题时不渲染目录', () => {
    const wrapper = mount(MarkdownView, { props: { content: '只有正文段落。' } })

    expect(wrapper.find('.md-toc').exists()).toBe(false)
    expect(wrapper.find('.md-body').text()).toContain('只有正文段落。')
  })
})

describe('ProductSummary', () => {
  it('默认折叠，展开后展示 7 项产品资料，可再次收起', async () => {
    const wrapper = mount(ProductSummary, { props: { info: INFO } })

    expect(wrapper.get('.report-disclosure').attributes('aria-hidden')).toBe('true')
    expect(wrapper.find('.summary-toggle').attributes('aria-expanded')).toBe('false')
    expect(wrapper.text()).toContain('保温杯')

    await wrapper.find('.summary-toggle').trigger('click')

    expect(wrapper.get('.report-disclosure').attributes('aria-hidden')).toBe('false')
    expect(wrapper.findAll('.summary-fields dt')).toHaveLength(7)
    const fields = wrapper.find('.summary-fields').text()
    expect(fields).toContain('12 小时保温、防漏')
    expect(fields).toContain('English、Deutsch')
    expect(wrapper.find('.summary-toggle').attributes('aria-expanded')).toBe('true')

    await wrapper.find('.summary-toggle').trigger('click')
    expect(wrapper.get('.report-disclosure').attributes('aria-hidden')).toBe('true')
  })
})

describe('Report', () => {
  it('新版报告默认打开产品分析，并在合规检测逐项展示三个已核验版本', async () => {
    mockedGetTask.mockResolvedValue({ task: {
      ...DONE_TASK,
      workflow_version: 2,
      sections: { ...DONE_TASK.sections, product: '## 产品事实\n\n容量 500 mL。' },
      compliance_review: {
        state: 'current',
        checks: {
          product: { status: 'pass', summary: '参数有依据', version: 1 },
          insight: { status: 'manual_review', summary: '市场数据待核验', version: 2 },
          listing: { status: 'risk', summary: '文案承诺需整改', version: 3 },
        },
      },
    } })
    const wrapper = mountReport()
    reportWrapper = wrapper
    await flushPromises()

    expect(wrapper.find('.md-body').text()).toContain('产品事实')
    const tabs = wrapper.findAll('.tabs-desktop .tab')
    expect(tabs.map((tab) => tab.text())).toEqual(['产品分析', '市场洞察', 'Listing 优化', '合规检测'])
    await tabs[3].trigger('click')
    const checks = wrapper.findAll('.review-checks li')
    expect(checks.map((check) => check.get('small').text())).toEqual(['核验第 1 版', '核验第 2 版', '核验第 3 版'])
    expect(checks[1].text()).toContain('需人工核验')
    expect(checks[2].text()).toContain('发现风险')
  })

  it('新版报告没有当前核验时禁止导出，即使没有待处理风险行', async () => {
    mockedGetTask.mockResolvedValue({ task: {
      ...DONE_TASK,
      workflow_version: 2,
      sections: { ...DONE_TASK.sections, product: '产品事实' },
      compliance_review: { state: 'stale', checks: {} },
    } })
    const wrapper = mountReport()
    reportWrapper = wrapper
    await flushPromises()

    const exportRegion = wrapper.get('#export-region')
    expect(exportRegion.text()).toContain('请重新核验后导出')
    await exportRegion.get('.export-open').trigger('click')
    expect(exportRegion.get('button.btn-primary').attributes('disabled')).toBeDefined()
  })

  it('载入后按 P0 顺序装配并渲染首段 Markdown', async () => {
    mockedGetTask.mockResolvedValue({ task: DONE_TASK })
    const wrapper = mountReport()
    reportWrapper = wrapper
    await flushPromises()

    expect(wrapper.find('.stage-progress').exists()).toBe(true)
    expect(wrapper.find('.product-summary').exists()).toBe(true)
    expect(wrapper.find('.section-tabs').exists()).toBe(true)
    expect(wrapper.find('.md-body').text()).toContain('市场机会')
    expect(wrapper.find('#compliance-region').exists()).toBe(true)
    expect(wrapper.find('#export-region').exists()).toBe(true)

    const order = ['.stage-progress', '.product-summary', '.section-tabs', '.section-body'].map(
      (selector) => wrapper.find(selector).element,
    )
    for (let index = 1; index < order.length; index += 1) {
      const follows = order[index - 1].compareDocumentPosition(order[index])
      expect(follows & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    }
  })

  it('切换段落只渲染对应段落的 Markdown', async () => {
    mockedGetTask.mockResolvedValue({ task: DONE_TASK })
    const wrapper = mountReport()
    reportWrapper = wrapper
    await flushPromises()

    await wrapper.findAll('.tabs-desktop .tab')[2].trigger('click')

    expect(wrapper.find('.md-body').text()).toContain('合规提示')
    expect(wrapper.find('.md-body').text()).not.toContain('市场机会')
  })

  it('路由段落参数可直接打开对应段', async () => {
    routeState.section = 'quality'
    mockedGetTask.mockResolvedValue({ task: DONE_TASK })
    const wrapper = mountReport()
    reportWrapper = wrapper
    await flushPromises()

    expect(wrapper.find('.md-body').text()).toContain('质检结论')
  })

  it('载入失败时展示错误提示', async () => {
    mockedGetTask.mockRejectedValue(new Error('任务不存在'))
    const wrapper = mountReport()
    reportWrapper = wrapper
    await flushPromises()

    expect(wrapper.find('.report-state--error').text()).toContain('任务不存在')
    expect(wrapper.find('.section-tabs').exists()).toBe(false)
  })
})

describe('StageProgress', () => {
  it('新版任务从失败段重试时，将该段之后的旧结果显示为等待', async () => {
    const wrapper = mount(StageProgress, { props: { task: makeTask({
      workflow_version: 2,
      status: 'failed',
      stage: 'insight',
      sections: { ...DONE_TASK.sections, product: '产品事实' },
    }) } })

    expect(wrapper.findAll('[data-state]').map((step) => step.attributes('data-state')))
      .toEqual(['done', 'failed', 'waiting', 'waiting'])
    await wrapper.get('.retry-btn').trigger('click')
    expect(wrapper.emitted('retry')?.[0]).toEqual(['insight'])
    wrapper.unmount()
  })
})
