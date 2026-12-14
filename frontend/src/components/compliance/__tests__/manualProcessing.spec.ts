import { describe, it, expect, beforeEach, afterEach, beforeAll, afterAll, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const mocks = vi.hoisted(() => ({
  getProcessing: vi.fn(),
  putProcessing: vi.fn(),
  processingHistory: vi.fn(),
  listAdmin: vi.fn(),
}))

vi.mock('@/api/endpoints/manualProcessing', () => ({
  getProcessing: mocks.getProcessing,
  putProcessing: mocks.putProcessing,
  processingHistory: mocks.processingHistory,
}))
vi.mock('@/api/endpoints/admin', () => ({ listAdmin: mocks.listAdmin }))
vi.mock('@/stores/session', () => ({
  useSessionStore: () => ({ user: { id: 'user-1', username: 'alice' } }),
}))

import ManualProcessing from '@/components/compliance/ManualProcessing.vue'
import { ApiError } from '@/api/client'

const PENDING = {
  current: null,
  server_time: '2026-12-14T23:48:00+08:00',
  can_edit: true,
  can_assign: false,
  can_backdate: false,
}

const VERSION = {
  revision: 1,
  handler_id: 'user-1',
  handler_name: 'alice',
  status: '已处理',
  previous_status: '待处理',
  processing_time: '2026-12-14T23:48:00+08:00',
  submitted_at: '2026-12-14T23:48:00+08:00',
  operator_id: 'user-1',
  operator_name: 'alice',
  conclusion: '已核实相关资料，未发现异常。',
  notes: '已检查商品相关认证资料，并记录核验依据。',
  change_reason: '',
}

const SAVED = {
  ...PENDING,
  current: VERSION,
}

const props = { taskId: 'task-1', rowKey: 'row-1', rowName: '保温性能宣称缺测试依据' }

function mountComponent(overrides = {}) {
  return mount(ManualProcessing, {
    props: { ...props, ...overrides },
    global: { stubs: { teleport: true, AppIcon: true } },
  })
}

let previousDialog: { showModal: unknown; close: unknown }

beforeAll(() => {
  previousDialog = {
    showModal: HTMLDialogElement.prototype.showModal,
    close: HTMLDialogElement.prototype.close,
  }
  Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) { this.open = true },
    close(this: HTMLDialogElement) { this.open = false },
  })
})
afterAll(() => {
  Object.assign(HTMLDialogElement.prototype, previousDialog)
})

beforeEach(() => {
  setActivePinia(createPinia())
  mocks.getProcessing.mockReset().mockResolvedValue(PENDING)
  mocks.putProcessing.mockReset().mockResolvedValue(SAVED)
  mocks.processingHistory.mockReset().mockResolvedValue({ versions: [VERSION], next_before: null })
  mocks.listAdmin.mockReset().mockResolvedValue({ items: [] })
})
afterEach(() => vi.clearAllMocks())

describe('ManualProcessing', () => {
  it('未处理时显示待处理、未分配与填写按钮；不显示详情/编辑/历史', async () => {
    const wrapper = mountComponent()
    await flushPromises()
    expect(mocks.getProcessing).toHaveBeenCalledWith('task-1', 'row-1', expect.any(AbortSignal))
    const text = wrapper.text()
    expect(text).toContain('人工处理记录')
    expect(text).toContain('待处理')
    expect(text).toContain('未分配')
    expect(text).toContain('未处理')
    const buttons = wrapper.findAll('.record-actions button').map(b => b.text())
    expect(buttons).toEqual(['填写处理记录'])
  })

  it('已有记录时展示处理人、时间、结论、说明并出现三个操作按钮', async () => {
    mocks.getProcessing.mockResolvedValue(SAVED)
    const wrapper = mountComponent()
    await flushPromises()
    const text = wrapper.text()
    expect(text).toContain('已处理')
    expect(text).toContain('alice')
    expect(text).toContain('2026-12-14 23:48')
    expect(text).toContain('已核实相关资料，未发现异常。')
    expect(text).toContain('已检查商品相关认证资料，并记录核验依据。')
    const buttons = wrapper.findAll('.record-actions button').map(b => b.text())
    expect(buttons).toEqual(['查看详情', '编辑记录', '查看历史记录'])
  })

  it('点击填写处理记录打开弹窗，处理人默认当前用户、处理时间默认服务器时间', async () => {
    const wrapper = mountComponent()
    await flushPromises()
    await wrapper.findAll('.record-actions button')[0].trigger('click')
    await flushPromises()
    expect(mocks.getProcessing).toHaveBeenCalledTimes(2) // 初次加载 + 打开编辑时刷新
    const dialog = wrapper.find('dialog')
    expect(dialog.exists()).toBe(true)
    expect(dialog.text()).toContain('填写处理记录')
    expect(dialog.text()).toContain('保温性能宣称缺测试依据')
    const inputs = dialog.findAll('input')
    const handlerInput = inputs.find(i => (i.element as HTMLInputElement).value === 'alice')
    expect(handlerInput).toBeTruthy()
    const timeInput = inputs.find(i => i.attributes('type') === 'datetime-local')
    expect((timeInput!.element as HTMLInputElement).value).toBe('2026-12-14T23:48')
    const statusSelect = dialog.find('select')
    expect((statusSelect.element as HTMLSelectElement).value).toBe('')
    // 状态选项齐全
    expect(statusSelect.findAll('option').map(o => o.text())).toEqual(
      expect.arrayContaining(['待处理', '处理中', '已处理', '需进一步复核']),
    )
  })

  it('填写并提交后调用保存接口，payload 正确，成功后显示已保存并触发 saved', async () => {
    const wrapper = mountComponent()
    await flushPromises()
    await wrapper.findAll('.record-actions button')[0].trigger('click')
    await flushPromises()
    const dialog = wrapper.find('dialog')
    const statusSelect = dialog.find('select')
    await statusSelect.setValue('已处理')
    const textareas = dialog.findAll('textarea')
    await textareas[0].setValue('已核实相关资料，未发现异常。')
    await textareas[1].setValue('已检查商品相关认证资料，并记录核验依据。')
    await dialog.find('form').trigger('submit')
    await flushPromises()
    expect(mocks.putProcessing).toHaveBeenCalledTimes(1)
    const [task, row, payload, signal] = mocks.putProcessing.mock.calls[0]
    expect(task).toBe('task-1')
    expect(row).toBe('row-1')
    expect(signal).toBeInstanceOf(AbortSignal)
    expect(payload).toMatchObject({
      expected_revision: 0,
      handler_id: null,
      handler_name: 'alice',
      status: '已处理',
      conclusion: '已核实相关资料，未发现异常。',
      notes: '已检查商品相关认证资料，并记录核验依据。',
      change_reason: '',
      processing_time: null,
    })
    expect(typeof payload.operation_id).toBe('string')
    expect(payload.operation_id.length).toBeGreaterThan(8)
    expect(wrapper.text()).toContain('人工处理记录已保存。')
    expect(wrapper.find('.state').text()).toBe('已处理')
    expect(wrapper.emitted('saved')?.[0]?.[0]).toMatchObject({ status: '已处理', revision: 1 })
  })

  it('未选择处理状态时提交不会调用保存接口', async () => {
    const wrapper = mountComponent()
    await flushPromises()
    await wrapper.findAll('.record-actions button')[0].trigger('click')
    await flushPromises()
    await wrapper.find('dialog form').trigger('submit')
    await flushPromises()
    expect(mocks.putProcessing).not.toHaveBeenCalled()
  })

  it('编辑已有记录：带 expected_revision=1，且出现必填的修改说明', async () => {
    mocks.getProcessing.mockResolvedValue(SAVED)
    const wrapper = mountComponent()
    await flushPromises()
    const buttons = wrapper.findAll('.record-actions button')
    await buttons[1].trigger('click') // 编辑记录
    await flushPromises()
    const dialog = wrapper.find('dialog')
    expect(dialog.text()).toContain('编辑人工处理记录')
    const textareas = dialog.findAll('textarea')
    expect(textareas.length).toBe(3) // 结论 / 说明 / 修改说明
    expect(dialog.text()).toContain('修改说明')
    expect((dialog.find('select').element as HTMLSelectElement).value).toBe('已处理')
    await textareas[0].setValue('核实后需进一步复核')
    await dialog.find('select').setValue('需进一步复核')
    await textareas[2].setValue('补充核验结论')
    await dialog.find('form').trigger('submit')
    await flushPromises()
    expect(mocks.putProcessing).toHaveBeenCalledTimes(1)
    const payload = mocks.putProcessing.mock.calls[0][2]
    expect(payload).toMatchObject({
      expected_revision: 1,
      status: '需进一步复核',
      conclusion: '核实后需进一步复核',
      change_reason: '补充核验结论',
      handler_name: 'alice',
    })
  })

  it('保存遇到 409 冲突时显示错误且禁用保存按钮', async () => {
    mocks.putProcessing.mockRejectedValue(new ApiError('VERSION_CONFLICT', '已有更新的处理记录，请查看最新版本后再编辑', undefined, 409))
    const wrapper = mountComponent()
    await flushPromises()
    await wrapper.findAll('.record-actions button')[0].trigger('click')
    await flushPromises()
    const dialog = wrapper.find('dialog')
    await dialog.find('select').setValue('处理中')
    await dialog.find('form').trigger('submit')
    await flushPromises()
    // 保存失败后组件重渲染，需重新查询 dialog
    const after = wrapper.find('dialog')
    expect(after.text()).toContain('已有更新的处理记录，请查看最新版本后再编辑')
    const saveButton = after.findAll('button').find(b => b.text().includes('保存处理记录'))
    expect((saveButton!.element as HTMLButtonElement).disabled).toBe(true)
    expect(after.text()).toContain('放弃本次修改并载入最新版本')
  })

  it('查看历史记录：按版本展示前后状态、处理人、结论与修改说明', async () => {
    mocks.getProcessing.mockResolvedValue(SAVED)
    mocks.processingHistory.mockResolvedValue({
      versions: [
        { ...VERSION, revision: 2, previous_status: '已处理', status: '需进一步复核', change_reason: '补充核验结论' },
        VERSION,
      ],
      next_before: null,
    })
    const wrapper = mountComponent()
    await flushPromises()
    const buttons = wrapper.findAll('.record-actions button')
    await buttons[2].trigger('click') // 查看历史记录
    await flushPromises()
    expect(mocks.processingHistory).toHaveBeenCalledWith('task-1', 'row-1', null, expect.any(AbortSignal))
    const dialog = wrapper.find('dialog')
    expect(dialog.text()).toContain('人工处理历史')
    const items = dialog.findAll('.timeline li')
    expect(items.length).toBe(2)
    expect(items[0].text()).toContain('第 2 版 · alice')
    expect(items[0].text()).toContain('已处理 → 需进一步复核')
    expect(items[0].text()).toContain('修改说明 · 补充核验结论')
    expect(items[1].text()).toContain('第 1 版 · alice')
    expect(items[1].text()).toContain('待处理 → 已处理')
  })

  it('查看详情：展示状态、处理人、处理时间、提交时间、操作人与版本', async () => {
    mocks.getProcessing.mockResolvedValue(SAVED)
    const wrapper = mountComponent()
    await flushPromises()
    await wrapper.findAll('.record-actions button')[0].trigger('click')
    await flushPromises()
    const dialog = wrapper.find('dialog')
    expect(dialog.text()).toContain('处理记录详情')
    expect(dialog.text()).toContain('第 1 版')
    expect(dialog.text()).toContain('提交时间')
    expect(dialog.text()).toContain('操作人')
    expect(dialog.text()).toContain('alice')
  })

  it('已归档或无权编辑时不显示填写按钮', async () => {
    mocks.getProcessing.mockResolvedValue({ ...PENDING, can_edit: false })
    const wrapper = mountComponent()
    await flushPromises()
    expect(wrapper.findAll('.record-actions button').map(b => b.text())).toEqual([])
  })

  it('管理员可分配处理人：出现查找账号与分配下拉', async () => {
    mocks.getProcessing.mockResolvedValue({ ...PENDING, can_assign: true, can_backdate: true })
    const wrapper = mountComponent()
    await flushPromises()
    await wrapper.findAll('.record-actions button')[0].trigger('click')
    await flushPromises()
    const dialog = wrapper.find('dialog')
    expect(dialog.text()).toContain('查找处理人账号')
    expect(dialog.text()).toContain('分配处理人')
    expect(dialog.text()).toContain('可补录历史处理时间。')
    expect(dialog.findAll('select').length).toBe(2)
  })
})
