import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia, type Pinia } from 'pinia'

const { pushMock } = vi.hoisted(() => ({ pushMock: vi.fn() }))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: pushMock }),
}))

vi.mock('@/api/endpoints/ask', () => ({
  ask: vi.fn(),
}))

vi.mock('@/api/endpoints/intent', () => ({
  parseIntent: vi.fn(),
}))

vi.mock('@/api/endpoints/tasks', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/endpoints/tasks')>()
  return { ...actual, createTask: vi.fn() }
})

import { ApiError } from '@/api/client'
import { ask, type AskMessage } from '@/api/endpoints/ask'
import { parseIntent, type IntentResult } from '@/api/endpoints/intent'
import { createTask, type Task, type TaskInfo } from '@/api/endpoints/tasks'
import { usePrefillStore } from '@/stores/prefill'
import Ask from '@/views/Ask.vue'
import Workbench from '@/views/Workbench.vue'

const QUESTION = 'CE 认证一定要做吗？'

const CONSULT: IntentResult = {
  intent: 'consult',
  product: '',
  category: '',
  platform: '',
  market: '',
  languages: [],
  selling_points: '',
  params: '',
  note: '',
  inferred: [],
}

const GENERATE: IntentResult = {
  intent: 'generate',
  product: '保温杯',
  category: '家居生活',
  platform: 'Amazon',
  market: '美国',
  languages: ['English'],
  selling_points: '12 小时保温',
  params: '500ml',
  note: '',
  inferred: [],
}

const PREFILL_INFO: TaskInfo = {
  product: '保温杯',
  selling_points: '12 小时保温',
  params: '500ml',
  category: '家居生活',
  platform: 'Amazon',
  market: '美国',
  languages: ['English'],
}

const TASK: Task = {
  id: 'task-9',
  status: 'running',
  stage: 'insight',
  progress: 0,
  error: '',
  created: 0,
  info: PREFILL_INFO,
  sections: { insight: '', listing: '', compliance: '', quality: '' },
  compliance_rows: [],
  demo: false,
  demo_notice: '',
}

let pinia: Pinia

function mountAsk(): VueWrapper {
  return mount(Ask, { global: { plugins: [pinia] } })
}

async function askQuestion(wrapper: VueWrapper, text = QUESTION): Promise<void> {
  await wrapper.find('input.input').setValue(text)
  await wrapper.find('form.input-row').trigger('submit')
  await flushPromises()
}

beforeEach(() => {
  vi.clearAllMocks()
  pushMock.mockResolvedValue(undefined)
  pinia = createPinia()
  setActivePinia(pinia)
})

describe('Ask 视图', () => {
  it('四类示例点击后只填入输入框，不发送', async () => {
    const wrapper = mountAsk()

    const cards = wrapper.findAll('.example-card')
    expect(cards).toHaveLength(4)
    expect(cards.map((card) => card.find('.example-tag').text())).toEqual([
      '认证',
      '平台',
      '物流',
      '选品',
    ])

    await cards[0].trigger('click')

    expect((wrapper.find('input.input').element as HTMLInputElement).value).toBe('CE 认证一定要做吗？')
    expect(parseIntent).not.toHaveBeenCalled()
    expect(ask).not.toHaveBeenCalled()
  })

  it('generate 意图写入 prefill 并跳转工作台，不调用旧问答', async () => {
    vi.mocked(parseIntent).mockResolvedValue(GENERATE)
    const wrapper = mountAsk()

    await askQuestion(wrapper)

    expect(wrapper.find('.bubble--user').text()).toBe(QUESTION)
    expect(parseIntent).toHaveBeenCalledWith(QUESTION)
    const prefill = usePrefillStore()
    expect(prefill.active).toBe(true)
    expect(prefill.get()).toEqual(PREFILL_INFO)
    expect(pushMock).toHaveBeenCalledWith('/report')
    expect(ask).not.toHaveBeenCalled()
  })

  it('consult 意图调用旧 /api/ask 并用 MarkdownView 渲染回答', async () => {
    vi.mocked(parseIntent).mockResolvedValue(CONSULT)
    vi.mocked(ask).mockResolvedValue({ answer: '## 结论\n\nCE 认证按品类判定。' })
    const wrapper = mountAsk()

    await askQuestion(wrapper)

    expect(vi.mocked(parseIntent).mock.invocationCallOrder[0]).toBeLessThan(
      vi.mocked(ask).mock.invocationCallOrder[0],
    )
    expect(ask).toHaveBeenCalledWith(QUESTION, [], undefined, expect.objectContaining({ onPreview: expect.any(Function) }))
    expect(wrapper.find('.bubble--user').text()).toBe(QUESTION)
    expect(wrapper.find('.bubble--assistant .md-body h2').text()).toBe('结论')
    expect(pushMock).not.toHaveBeenCalled()
  })

  it('意图接口失败时退回 /api/ask', async () => {
    vi.mocked(parseIntent).mockRejectedValue(new ApiError('HTTP_500', '意图服务异常', undefined, 500))
    vi.mocked(ask).mockResolvedValue({ answer: '可先看平台规则。' })
    const wrapper = mountAsk()

    await askQuestion(wrapper)

    expect(ask).toHaveBeenCalledWith(QUESTION, [], undefined, expect.objectContaining({ onPreview: expect.any(Function) }))
    expect(wrapper.find('.bubble--assistant').text()).toContain('可先看平台规则')
  })

  it('回答失败显示错误气泡，重试后成功且不重复问题气泡', async () => {
    vi.mocked(parseIntent).mockResolvedValue(CONSULT)
    vi.mocked(ask).mockRejectedValueOnce(new ApiError('LLM_ERROR', '模型不可用', undefined, 503))
    const wrapper = mountAsk()

    await askQuestion(wrapper)

    expect(wrapper.find('.bubble--error').text()).toContain('模型不可用')
    expect(wrapper.findAll('.bubble--user')).toHaveLength(1)

    vi.mocked(ask).mockResolvedValueOnce({ answer: '重试后的回答' })
    await wrapper.find('.state-retry').trigger('click')
    await flushPromises()

    expect(ask).toHaveBeenCalledTimes(2)
    expect(wrapper.find('.bubble--error').exists()).toBe(false)
    expect(wrapper.findAll('.bubble--user')).toHaveLength(1)
    expect(wrapper.find('.bubble--assistant').text()).toContain('重试后的回答')
  })

  it('离开视图时清空对话与历史', async () => {
    vi.mocked(parseIntent).mockResolvedValue(CONSULT)
    vi.mocked(ask).mockResolvedValue({ answer: '回答内容' })
    const wrapper = mountAsk()

    await askQuestion(wrapper)

    const vm = wrapper.vm as unknown as { history: AskMessage[]; messages: unknown[] }
    const history = vm.history
    const messages = vm.messages
    expect(history).toHaveLength(2)
    expect(messages.length).toBeGreaterThan(0)

    wrapper.unmount()

    expect(history).toHaveLength(0)
    expect(messages).toHaveLength(0)
  })
})

describe('Workbench 消费 prefill', () => {
  it('把预填资料合并进表单并自动生成，随后清空', async () => {
    const prefill = usePrefillStore()
    prefill.set(PREFILL_INFO)
    vi.mocked(createTask).mockResolvedValue({ task: TASK })

    mount(Workbench, {
      global: {
        plugins: [pinia],
        stubs: { ProductForm: true, IntentFill: true, PhotoFill: true },
      },
    })
    await flushPromises()

    expect(createTask).toHaveBeenCalledWith(PREFILL_INFO, expect.stringMatching(/^[0-9a-f-]{36}$/))
    expect(prefill.active).toBe(false)
    expect(pushMock).toHaveBeenCalledWith('/report/task-9')
  })
})
