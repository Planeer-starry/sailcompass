import { describe, it, expect, beforeEach, afterEach, beforeAll, afterAll, vi } from 'vitest'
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

import { ApiError } from '@/api/client'
import { getTask } from '@/api/endpoints/tasks'
import type { Task, TaskInfo, TaskSections } from '@/api/endpoints/tasks'
import {
  patchSection,
  getRevisions,
  restoreVersion,
  deleteRevisions,
  qualityRecheck,
} from '@/api/endpoints/sections'
import { exportTask } from '@/api/endpoints/export'
import SectionTabs from '@/components/report/SectionTabs.vue'
import RevisionHistory from '@/components/report/RevisionHistory.vue'
import ExportDialog from '@/components/report/ExportDialog.vue'
import Report from '@/views/Report.vue'
import { useTaskStore } from '@/stores/task'

const INFO: TaskInfo = {
  product: '保温杯',
  selling_points: '12 小时保温、防漏',
  params: '500ml',
  category: '家居生活',
  platform: 'Amazon',
  market: '美国',
  languages: ['English', 'Deutsch'],
}

const DONE_SECTIONS: TaskSections = {
  insight: '## 市场机会\n\n北美保温杯需求稳定。',
  listing: '## 商品标题\n\n12 小时保温杯',
  compliance: '## 合规提示\n\n注意 FDA 声明。',
  quality: '## 质检结论\n\n整体通过。',
}

/** 后端详情快照的可变替身：各 mock 改写后 getTask 能读到最新内容。 */
type ReviewTask = Task & { needs_review?: string[] }

let serverTask: ReviewTask

function makeTask(overrides: Partial<ReviewTask> = {}): ReviewTask {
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
    needs_review: ['quality'],
    ...overrides,
  }
}

const mockedGetTask = vi.mocked(getTask)
const mockedPatch = vi.mocked(patchSection)
const mockedRevisions = vi.mocked(getRevisions)
const mockedRestore = vi.mocked(restoreVersion)
const mockedDelete = vi.mocked(deleteRevisions)
const mockedQuality = vi.mocked(qualityRecheck)
const mockedExport = vi.mocked(exportTask)

let mounted: VueWrapper[] = []

function mountReport(): VueWrapper {
  const wrapper = mount(Report, { global: { plugins: [createPinia()] } })
  mounted.push(wrapper)
  return wrapper
}

function buttonNamed(scope: VueWrapper, text: string) {
  return scope.findAll('button').find((button) => button.text() === text)
}

function rowButtonNamed(item: ReturnType<VueWrapper['find']>, text: string) {
  return item.findAll('button').find((button) => button.text() === text)
}

beforeEach(() => {
  routeState.taskId = 'task-1'
  routeState.section = undefined
  serverTask = makeTask()

  mockedGetTask.mockReset()
  mockedPatch.mockReset()
  mockedRevisions.mockReset()
  mockedRestore.mockReset()
  mockedDelete.mockReset()
  mockedQuality.mockReset()
  mockedExport.mockReset()

  mockedGetTask.mockImplementation(async () => ({ task: serverTask }))
  mockedRevisions.mockImplementation(async (_id, section) => ({
    current: serverTask.sections[section] ?? '',
    current_time: 0,
    current_version: 1,
    history: [],
    limit: 20,
  }))

  Object.defineProperty(URL, 'createObjectURL', {
    configurable: true,
    value: vi.fn(() => 'blob:mock'),
  })
  Object.defineProperty(URL, 'revokeObjectURL', {
    configurable: true,
    value: vi.fn(),
  })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
})

afterEach(() => {
  for (const wrapper of mounted) wrapper.unmount()
  mounted = []
})

describe('Report 改写流程', () => {
  const previous = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close }
  beforeAll(() => { Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) { this.open = true },
    close(this: HTMLDialogElement) { this.open = false },
  }) })
  afterAll(() => { Object.assign(HTMLDialogElement.prototype, previous) })

  it('正文保存携带打开时的原稿，写入冲突时保留草稿并禁止覆盖，放弃前需要再次确认', async () => {
    routeState.section = 'listing'
    serverTask = makeTask({ workflow_version: 2, sections: { ...DONE_SECTIONS, product: '保温杯' } })
    mockedPatch.mockRejectedValueOnce(new ApiError('REVISION_VERSION_CONFLICT', '版本冲突', {}, 409))
    const wrapper = mountReport()
    await flushPromises()
    await wrapper.get('.document-tools button').trigger('click')
    await flushPromises()

    const form = wrapper.get('.section-editor form')
    const input = form.get<HTMLTextAreaElement>('textarea')
    const submit = form.get<HTMLButtonElement>('button[type=submit]')
    expect(input.element.value).toBe(serverTask.sections.listing)
    expect(submit.element.disabled).toBe(true)
    await input.setValue('750 mL 保温杯')
    await form.trigger('submit')
    await flushPromises()

    expect(mockedPatch).toHaveBeenCalledWith('task-1', 'listing', {
      content: '750 mL 保温杯', original: DONE_SECTIONS.listing,
    })
    expect(form.get('[role=alert]').text()).toContain('请先复制草稿')
    expect(input.element.value).toBe('750 mL 保温杯')
    expect(submit.element.disabled).toBe(true)
    await input.setValue('750 mL 保温杯，保留草稿')
    await form.trigger('submit')
    expect(mockedPatch).toHaveBeenCalledTimes(1)
    await wrapper.get('.section-editor').trigger('cancel')
    expect(form.get('.discard').text()).toContain('放弃修改')
    await form.get('.discard button').trigger('click')
    expect(input.element.value).toBe('750 mL 保温杯，保留草稿')
    await wrapper.get('.section-editor').trigger('cancel')
    await form.get('.discard-confirm').trigger('click')
    expect(wrapper.find('.section-editor').exists()).toBe(false)
  }, 30_000)

  it('在追问面板内改写本段并保留追问草稿', async () => {
    mockedPatch.mockImplementation(async (_id, section, body) => {
      const content = `## 市场机会\n\n${body.instruction ?? ''}改写后的内容`
      serverTask = { ...serverTask, sections: { ...serverTask.sections, [section]: content } }
      return { section, content, revision: 2, previous: 1 }
    })

    const wrapper = mountReport()
    await flushPromises()

    const panel = wrapper.get('.chat-panel')
    const chatInput = panel.get<HTMLTextAreaElement>('#chat-input')
    await chatInput.setValue('市场机会如何判断？')
    const openButton = panel.findAll('button').find((button) => button.text() === '改写本段')
    expect(openButton).toBeTruthy()
    await openButton!.trigger('click')

    const input = panel.find('#rewrite-instruction')
    expect(input.exists()).toBe(true)
    await input.setValue('更简洁，突出 12 小时保温')
    await wrapper.find('.rewrite-form').trigger('submit')
    await flushPromises()

    expect(mockedPatch).toHaveBeenCalledWith('task-1', 'insight', {
      instruction: '更简洁，突出 12 小时保温',
    })
    expect(wrapper.find('.md-body').text()).toContain('改写后的内容')
    expect(wrapper.find('.rewrite-form').exists()).toBe(false)
    expect(panel.get<HTMLTextAreaElement>('#chat-input').element.value).toBe('市场机会如何判断？')
  })
})

describe('SectionTabs 待复核徽标', () => {
  it('needsReview 命中的段落显示待复核', () => {
    const wrapper = mount(SectionTabs, {
      props: { sections: DONE_SECTIONS, activeSection: 'insight', needsReview: ['listing', 'quality'] },
    })
    mounted.push(wrapper)

    const tabs = wrapper.findAll('.tabs-desktop .tab')
    expect(tabs.find((tab) => tab.text().includes('市场洞察'))!.text()).not.toContain('待复核')
    expect(tabs.find((tab) => tab.text().includes('上架文案'))!.text()).toContain('待复核')
    expect(tabs.find((tab) => tab.text().includes('合规体检'))!.text()).not.toContain('待复核')
    expect(tabs.find((tab) => tab.text().includes('交叉质检'))!.text()).toContain('待复核')
    expect(tabs[0].find('.tab-review').exists()).toBe(false)
  })
})

describe('重新质检', () => {
  it('替换质检段并清除待复核徽标', async () => {
    mockedQuality.mockImplementation(async () => {
      const quality = '## 质检结论\n\n复检通过'
      serverTask = {
        ...serverTask,
        sections: { ...serverTask.sections, quality },
        needs_review: [],
      }
      return { quality }
    })

    const wrapper = mountReport()
    await flushPromises()
    expect(wrapper.findAll('.tab-review')).toHaveLength(1)

    await wrapper.findAll('.tabs-desktop .tab')[3].trigger('click')
    await flushPromises()

    const recheck = buttonNamed(wrapper, '重新质检')
    expect(recheck).toBeTruthy()
    await recheck!.trigger('click')
    await flushPromises()

    expect(mockedQuality).toHaveBeenCalledWith('task-1')
    expect(wrapper.find('.md-body').text()).toContain('复检通过')
    expect(wrapper.findAll('.tab-review')).toHaveLength(0)
  })
})

describe('RevisionHistory 版本操作', () => {
  function mountHistory(): { wrapper: VueWrapper<InstanceType<typeof RevisionHistory>>; store: ReturnType<typeof useTaskStore> } {
    const pinia = createPinia()
    const store = useTaskStore(pinia)
    store.current = serverTask
    mockedRevisions.mockResolvedValue({
      current: '第三版内容',
      current_time: 1700000300,
      current_version: 3,
      history: [
        { version: 1, content: '第一版内容', instruction: '初稿', time: 1700000100 },
        { version: 2, content: '第二版内容', instruction: '精简', time: 1700000200 },
      ],
      limit: 20,
    })
    const wrapper = mount(RevisionHistory, {
      props: { taskId: 'task-1', section: 'insight' },
      global: { plugins: [pinia] },
    }) as VueWrapper<InstanceType<typeof RevisionHistory>>
    mounted.push(wrapper)
    return { wrapper, store }
  }

  it('倒序展示并标注当前版，支持预览与导出本版', async () => {
    const { wrapper, store } = mountHistory()
    await flushPromises()

    const items = wrapper.findAll('.rh-item')
    expect(items.map((item) => item.find('.rh-version').text())).toEqual([
      '第 3 版',
      '第 2 版',
      '第 1 版',
    ])
    expect(items[0].find('.rh-current').text()).toBe('当前')

    await rowButtonNamed(items[1] as ReturnType<VueWrapper['find']>, '预览')!.trigger('click')
    expect(store.previewVersion).toEqual({ section: 'insight', version: 2, content: '第二版内容' })

    await rowButtonNamed(items[1] as ReturnType<VueWrapper['find']>, '导出本版')!.trigger('click')
    expect(wrapper.emitted('export-version')?.[0]).toEqual(['第二版内容', 2])
  })

  it('回退历史版本并替换当前内容', async () => {
    const { wrapper, store } = mountHistory()
    await flushPromises()

    mockedRestore.mockImplementation(async (_id, section, version) => {
      const content = version === 2 ? '第二版内容' : '第一版内容'
      serverTask = { ...serverTask, sections: { ...serverTask.sections, [section]: content } }
      return { section, content }
    })

    const item = wrapper.findAll('.rh-item')[1]
    await rowButtonNamed(item as ReturnType<VueWrapper['find']>, '回退')!.trigger('click')
    await flushPromises()

    expect(mockedRestore).toHaveBeenCalledWith('task-1', 'insight', 2)
    expect(store.sections.insight).toBe('第二版内容')
    expect(store.previewVersion).toBeNull()
  })

  it('删除历史版本需 Modal 确认', async () => {
    const { wrapper } = mountHistory()
    await flushPromises()

    mockedDelete.mockResolvedValue({
      removed: 1,
      history: [{ version: 2, content: '第二版内容', instruction: '精简', time: 1700000200 }],
    })

    const item = wrapper.findAll('.rh-item')[2]
    await rowButtonNamed(item as ReturnType<VueWrapper['find']>, '删除')!.trigger('click')
    expect(wrapper.find('.rh-modal').exists()).toBe(true)

    await wrapper.find('.rh-modal .rh-btn--danger').trigger('click')
    await flushPromises()

    expect(mockedDelete).toHaveBeenCalledWith('task-1', 'insight', [1])
    expect(wrapper.find('.rh-modal').exists()).toBe(false)
  })
})

describe('版本上限', () => {
  it('达上限时禁用改写并提示删除历史', async () => {
    mockedRevisions.mockResolvedValue({
      current: '当前内容',
      current_time: 1700000400,
      current_version: 21,
      history: Array.from({ length: 20 }, (_, index) => ({
        version: index + 1,
        content: `第 ${index + 1} 版内容`,
        instruction: '',
        time: 1700000000 + index,
      })),
      limit: 20,
    })

    const wrapper = mountReport()
    await flushPromises()

    expect(wrapper.find('.limit-hint').text()).toContain('已达 20 版上限，请先删除历史')
    const rewrite = buttonNamed(wrapper, '改写本段')
    expect(rewrite).toBeTruthy()
    expect(rewrite!.attributes('disabled')).toBeDefined()
  })
})

describe('导出本版', () => {
  it('以预选版本内容作为导出内容', async () => {
    mockedExport.mockResolvedValue({ blob: new Blob(['demo']), filename: 'report.docx' })

    const wrapper = mount(ExportDialog, {
      props: { taskId: 'task-1', sections: DONE_SECTIONS },
      global: { plugins: [createPinia()] },
    })
    mounted.push(wrapper)

    const exposed = wrapper.vm as unknown as {
      openWithPreset: (section: string, content: string) => void
    }
    exposed.openWithPreset('insight', '版本一内容')
    await flushPromises()

    expect(wrapper.find('.dialog').exists()).toBe(true)
    await wrapper.find('.btn-primary').trigger('click')
    await flushPromises()

    expect(mockedExport).toHaveBeenCalledWith(
      'task-1',
      expect.objectContaining({ contents: expect.objectContaining({ insight: '版本一内容' }) }),
    )
  })
})
