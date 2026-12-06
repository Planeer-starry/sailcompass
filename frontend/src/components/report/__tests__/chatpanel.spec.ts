import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'

vi.mock('@/api/endpoints/tasks', () => ({
  getTask: vi.fn(),
  retryTask: vi.fn(),
}))

vi.mock('@/api/endpoints/sections', () => ({
  patchSection: vi.fn(),
  getRevisions: vi.fn(),
  restoreVersion: vi.fn(),
  deleteRevisions: vi.fn(),
  qualityRecheck: vi.fn(),
}))

vi.mock('@/api/endpoints/compliance', () => ({
  recheckCompliance: vi.fn(),
  updateComplianceStatus: vi.fn(),
}))

vi.mock('@/api/endpoints/chat', () => ({
  chat: vi.fn(),
}))

vi.mock('@/api/endpoints/fileIntake', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/api/endpoints/fileIntake')>(),
  readAnalysisAttachment: vi.fn(),
}))

vi.mock('@/api/endpoints/export', () => ({
  exportTask: vi.fn(),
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
import { ApiError } from '@/api/client'
import type { Task, TaskInfo, TaskSection, TaskSections } from '@/api/endpoints/tasks'
import { getRevisions } from '@/api/endpoints/sections'
import { chat } from '@/api/endpoints/chat'
import { readAnalysisAttachment } from '@/api/endpoints/fileIntake'
import ChatPanel from '@/components/report/ChatPanel.vue'
import Report from '@/views/Report.vue'
import { useTaskStore } from '@/stores/task'

const INFO: TaskInfo = {
  product: '保温杯',
  selling_points: '12 小时保温、防漏',
  params: '500ml',
  category: '家居生活',
  platform: 'Amazon',
  market: '美国',
  languages: ['English'],
}

const DONE_SECTIONS: TaskSections = {
  product: '## 产品分析\n\n杯盖防漏，适合通勤。',
  insight: '## 市场机会\n\n北美保温杯需求稳定。',
  listing: '## 商品标题\n\n12 小时保温杯',
  compliance: '## 合规提示\n\n注意 FDA 声明。',
  quality: '## 质检结论\n\n整体通过。',
}

function makeTask(): Task {
  return {
    id: 'task-1',
    status: 'done',
    stage: '',
    progress: 100,
    error: '',
    created: 0,
    info: { ...INFO, languages: [...INFO.languages] },
    sections: { ...DONE_SECTIONS },
    compliance_rows: [],
    demo: false,
    demo_notice: '',
  }
}

const mockedChat = vi.mocked(chat)
const mockedGetTask = vi.mocked(getTask)
const mockedRevisions = vi.mocked(getRevisions)

let mounted: VueWrapper[] = []

function mountPanel(section: TaskSection = 'insight'): {
  wrapper: VueWrapper
  store: ReturnType<typeof useTaskStore>
} {
  const pinia = createPinia()
  const store = useTaskStore(pinia)
  store.current = makeTask()
  const wrapper = mount(ChatPanel, {
    props: { taskId: 'task-1', section },
    global: { plugins: [pinia] },
  })
  mounted.push(wrapper)
  return { wrapper, store }
}

function textareaValue(wrapper: VueWrapper): string {
  return (wrapper.find('#chat-input').element as HTMLTextAreaElement).value
}

beforeEach(() => {
  routeState.taskId = 'task-1'
  routeState.section = undefined
  document.body.classList.remove('chat-input-active')

  mockedChat.mockReset()
  mockedGetTask.mockReset()
  mockedRevisions.mockReset()

  mockedGetTask.mockResolvedValue({ task: makeTask() })
  mockedRevisions.mockResolvedValue({
    current: DONE_SECTIONS.insight,
    current_time: 0,
    current_version: 1,
    history: [],
    limit: 20,
  })
})

afterEach(() => {
  for (const wrapper of mounted) wrapper.unmount()
  mounted = []
  document.body.classList.remove('chat-input-active')
})

describe('ChatPanel 发送', () => {
  it('把拖入的资料随本段问题发送，切换段落后不外带附件', async () => {
    vi.mocked(readAnalysisAttachment).mockResolvedValue({ name: '规格表.csv', text: '容量,450 mL' })
    mockedChat.mockResolvedValue({ answer: '附件容量 450 mL。' })
    const { wrapper } = mountPanel()
    const zone = wrapper.get('.file-intake')
    const input = zone.get('input[type=file]')
    Object.defineProperty(input.element, 'files', { value: [new File(['容量,450 mL'], '规格表.csv')] })
    await input.trigger('change')
    await flushPromises()
    expect(wrapper.text()).toContain('规格表.csv')
    const question = textareaValue(wrapper)
    await wrapper.get('.cp-form').trigger('submit')
    await flushPromises()
    expect(mockedChat).toHaveBeenCalledWith('task-1', 'insight', question, '容量,450 mL')

    await wrapper.setProps({ section: 'listing' })
    expect(wrapper.text()).not.toContain('规格表.csv')
  })

  it('发送问题并在 assistant 气泡内以 Markdown 渲染回答', async () => {
    mockedChat.mockResolvedValue({ answer: '## 结论\n\n建议突出 12 小时保温。' })
    const { wrapper, store } = mountPanel()

    await wrapper.find('#chat-input').setValue('这款杯子的核心卖点是什么？')
    await wrapper.find('.cp-form').trigger('submit')
    await flushPromises()

    expect(mockedChat).toHaveBeenCalledWith('task-1', 'insight', '这款杯子的核心卖点是什么？')
    expect(store.chatMessages.insight).toHaveLength(2)
    expect(wrapper.find('.cp-bubble--user').text()).toContain('这款杯子的核心卖点是什么？')
    expect(wrapper.find('.cp-bubble--assistant .md-body').text()).toContain('建议突出 12 小时保温')
    expect(textareaValue(wrapper)).toBe('')
  })

  it('Enter 发送，Shift+Enter 不发送且保留草稿', async () => {
    mockedChat.mockResolvedValue({ answer: '收到' })
    const { wrapper, store } = mountPanel()
    const input = wrapper.find('#chat-input')

    await input.setValue('第一行')
    await input.trigger('keydown', { key: 'Enter', shiftKey: true })
    await flushPromises()
    expect(mockedChat).not.toHaveBeenCalled()
    expect(store.chatDrafts.insight).toBe('第一行')

    await input.setValue('回车发送')
    await input.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    expect(mockedChat).toHaveBeenCalledTimes(1)
    expect(mockedChat).toHaveBeenCalledWith('task-1', 'insight', '回车发送')
  })

  it('输入法选词的 Enter 不发送，结束组字后可正常提交', async () => {
    mockedChat.mockResolvedValue({ answer: '收到' })
    const { wrapper } = mountPanel()
    const input = wrapper.find('#chat-input')

    await input.setValue('这个产品')
    await input.trigger('keydown', { key: 'Enter', isComposing: true })
    expect(mockedChat).not.toHaveBeenCalled()
    expect(textareaValue(wrapper)).toBe('这个产品')

    await input.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    expect(mockedChat).toHaveBeenCalledOnce()
  })

  it('旧服务拒绝产品段时提示接口未接入，接入后在原段重试', async () => {
    mockedChat.mockRejectedValue(new ApiError('VALIDATION_ERROR', '未知的页面：product', undefined, 400))
    const { wrapper } = mountPanel('product')
    await wrapper.find('#chat-input').setValue('该强调什么？')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.get('.cp-error-text').text()).toContain('尚未接入产品分析追问')
    mockedChat.mockResolvedValue({ answer: '可强调杯盖防漏。', demo: true })
    await wrapper.get('.cp-retry').trigger('click')
    await flushPromises()
    expect(mockedChat).toHaveBeenLastCalledWith('task-1', 'product', '该强调什么？')
    expect(wrapper.find('.cp-demo').text()).toBe('演示回复')
    expect(wrapper.find('.cp-bubble--assistant .md-body').text()).toContain('杯盖防漏')
  })
})

describe('ChatPanel 切段保留', () => {
  it('切换段落保留各自草稿与消息', async () => {
    const { wrapper, store } = mountPanel('insight')
    await wrapper.find('#chat-input').setValue('洞察段草稿')

    await wrapper.setProps({ section: 'listing' })
    await flushPromises()
    expect(textareaValue(wrapper)).toBe('')

    await wrapper.find('#chat-input').setValue('上架段草稿')
    await wrapper.setProps({ section: 'insight' })
    await flushPromises()

    expect(textareaValue(wrapper)).toBe('洞察段草稿')
    expect(store.chatDrafts.listing).toBe('上架段草稿')
  })
})

describe('ChatPanel 失败重试', () => {
  it('失败气泡提供重试并用同一问题再次发送', async () => {
    mockedChat
      .mockRejectedValueOnce(new Error('网络异常，请稍后重试。'))
      .mockResolvedValue({ answer: '重试成功' })
    const { wrapper } = mountPanel()

    await wrapper.find('#chat-input').setValue('这款杯子适合什么人群？')
    await wrapper.find('.cp-form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('.cp-bubble--error').exists()).toBe(true)
    const retry = wrapper.find('.cp-retry')
    expect(retry.text()).toBe('重试')

    await retry.trigger('click')
    await flushPromises()

    expect(mockedChat).toHaveBeenCalledTimes(2)
    expect(mockedChat.mock.calls[1]).toEqual(['task-1', 'insight', '这款杯子适合什么人群？'])

    expect(wrapper.find('.cp-bubble--assistant .md-body').text()).toContain('重试成功')
  })
})

describe('ChatPanel 手机聚焦折叠导出区', () => {
  it('聚焦输入给 body 加 chat-input-active，失焦移除', async () => {
    const { wrapper } = mountPanel()
    const input = wrapper.find('#chat-input')

    await input.trigger('focus')
    expect(document.body.classList.contains('chat-input-active')).toBe(true)

    await input.trigger('blur')
    expect(document.body.classList.contains('chat-input-active')).toBe(false)
  })

  it('visualViewport resize 按键盘是否弹出同步标记', async () => {
    Object.defineProperty(window, 'innerHeight', { configurable: true, value: 800 })
    const listeners: Record<string, () => void> = {}
    const viewport = {
      height: 800,
      addEventListener: (type: string, handler: () => void) => {
        listeners[type] = handler
      },
      removeEventListener: vi.fn(),
    }
    Object.defineProperty(window, 'visualViewport', { configurable: true, value: viewport })

    const { wrapper } = mountPanel()
    await wrapper.find('#chat-input').trigger('focus')

    viewport.height = 420
    listeners.resize()
    expect(document.body.classList.contains('chat-input-active')).toBe(true)

    viewport.height = 800
    listeners.resize()
    expect(document.body.classList.contains('chat-input-active')).toBe(false)

    Reflect.deleteProperty(window, 'visualViewport')
  })

  it('Report 页尾按当前段挂载追问面板与导出区', async () => {
    const wrapper = mount(Report, { global: { plugins: [createPinia()] } })
    mounted.push(wrapper)
    await flushPromises()

    expect(wrapper.find('.chat-panel').exists()).toBe(true)
    expect(wrapper.find('.export-region').exists()).toBe(true)

    await wrapper.find('#chat-input').trigger('focus')
    expect(document.body.classList.contains('chat-input-active')).toBe(true)

    await wrapper.find('#chat-input').trigger('blur')
    expect(document.body.classList.contains('chat-input-active')).toBe(false)
  })
})
