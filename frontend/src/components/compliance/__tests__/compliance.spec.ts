import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { reactive, type Reactive } from 'vue'

vi.mock('@/api/endpoints/compliance', () => ({
  updateComplianceStatus: vi.fn(),
}))

vi.mock('@/api/endpoints/export', () => ({
  exportTask: vi.fn(),
}))

import { updateComplianceStatus } from '@/api/endpoints/compliance'
import { exportTask } from '@/api/endpoints/export'
import { ApiError } from '@/api/client'
import type { ComplianceRow, Task, TaskInfo, TaskSections } from '@/api/endpoints/tasks'
import { useTaskStore } from '@/stores/task'
import { useComplianceGate } from '@/composables/useComplianceGate'
import FieldSelect from '@/components/common/FieldSelect.vue'
import ComplianceTable from '@/components/compliance/ComplianceTable.vue'
import ComplianceCard from '@/components/compliance/ComplianceCard.vue'
import ComplianceStatusSelect from '@/components/compliance/ComplianceStatusSelect.vue'
import ExportDialog from '@/components/report/ExportDialog.vue'

const mockedUpdate = vi.mocked(updateComplianceStatus)
const mockedExport = vi.mocked(exportTask)

const INFO: TaskInfo = {
  product: '保温杯',
  selling_points: '12 小时保温',
  params: '500ml',
  category: '家居生活',
  platform: 'Amazon',
  market: '美国',
  languages: ['English'],
}

const SECTIONS: TaskSections = {
  insight: '## 市场机会',
  listing: '## 商品标题',
  compliance: '## 合规提示',
  quality: '## 质检结论',
}

function makeRow(overrides: Partial<ComplianceRow> = {}): ComplianceRow {
  return {
    item: '认证声明',
    risk_level: '红',
    basis: 'FDA 21 CFR 101',
    action: '补充标签声明',
    need_verify: '是',
    action_status: '待处理',
    row_key: 'rk-red',
    ...overrides,
  }
}

const RED_ROW = makeRow()
const YELLOW_ROW = makeRow({
  item: '广告用语',
  risk_level: '黄',
  basis: '',
  action: '删除极限词',
  need_verify: '否',
  row_key: 'rk-yellow',
})
const GREEN_ROW = makeRow({
  item: '包装标识',
  risk_level: '绿',
  basis: '',
  action: '',
  need_verify: '否',
  row_key: 'rk-green',
})

function makeTask(overrides: Partial<Task> = {}): Task {
  return {
    id: 'task-1',
    status: 'done',
    stage: '',
    progress: 100,
    error: '',
    created: 0,
    info: INFO,
    sections: SECTIONS,
    compliance_rows: [RED_ROW, YELLOW_ROW, GREEN_ROW],
    demo: false,
    demo_notice: '',
    ...overrides,
  }
}

beforeEach(() => {
  setActivePinia(createPinia())
  mockedUpdate.mockReset()
  mockedExport.mockReset()
  Element.prototype.scrollIntoView = vi.fn() as unknown as Element['scrollIntoView']
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('pendingCount 计算', () => {
  it('只统计红黄且待处理的行', () => {
    const store = useTaskStore()
    store.setTask(makeTask())

    expect(store.pendingCount).toBe(2)
  })

  it('非红黄或已处理的行不计入', () => {
    const store = useTaskStore()
    store.setTask(
      makeTask({
        compliance_rows: [
          { ...RED_ROW, action_status: '已确认' },
          { ...YELLOW_ROW, action_status: '不适用' },
          GREEN_ROW,
        ],
      }),
    )

    expect(store.pendingCount).toBe(0)
  })

  it('状态变更即落库并回填 pending', async () => {
    const store = useTaskStore()
    store.setTask(makeTask())
    mockedUpdate.mockResolvedValue({
      row: { ...RED_ROW, action_status: '已整改' },
      pending_count: 1,
    })

    await store.setComplianceStatus(RED_ROW.row_key, '已整改')

    expect(mockedUpdate).toHaveBeenCalledWith('task-1', RED_ROW.row_key, '已整改')
    expect(store.pendingCount).toBe(1)
    expect(
      store.current?.compliance_rows.find((row) => row.row_key === RED_ROW.row_key)?.action_status,
    ).toBe('已整改')
  })
})

describe('useComplianceGate', () => {
  it('pending>0 禁止导出并给原因，归零后放行', () => {
    const source: Reactive<{ pendingCount: number }> = reactive({ pendingCount: 2 })
    const gate = useComplianceGate(source)

    expect(gate.pending.value).toBe(2)
    expect(gate.canExport.value).toBe(false)
    expect(gate.reason.value).toBe('还有 2 项红黄风险待处理')

    source.pendingCount = 0

    expect(gate.canExport.value).toBe(true)
    expect(gate.reason.value).toBe('')
  })
})

describe('ComplianceTable', () => {
  it('顶部显示待处理数，点击定位首项滚动并聚焦首条未处理行', async () => {
    const wrapper = mount(ComplianceTable, {
      props: { rows: [GREEN_ROW, RED_ROW, YELLOW_ROW], pending: 2 },
      attachTo: document.body,
    })

    expect(wrapper.find('.pending-bar').text()).toContain('还有 2 项红黄风险待处理')

    await wrapper.find('.locate-btn').trigger('click')

    const tableSelect = wrapper.find(`button[data-row-key="${RED_ROW.row_key}"]`)
    expect(tableSelect.element).toBe(document.activeElement)
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled()

    wrapper.unmount()
  })

  it('全部处理完不显示定位条', () => {
    const wrapper = mount(ComplianceTable, { props: { rows: [GREEN_ROW], pending: 0 } })

    expect(wrapper.find('.pending-bar').exists()).toBe(false)
  })

  it('空依据展开显示「尚无可核实依据」，状态变更 emit change-status', async () => {
    const wrapper = mount(ComplianceTable, { props: { rows: [YELLOW_ROW], pending: 1 } })

    expect(wrapper.find('.basis-text').text()).toBe('尚无可核实依据')

    wrapper.getComponent(ComplianceStatusSelect).getComponent(FieldSelect).vm.$emit('update:modelValue', '已整改')

    expect(wrapper.emitted('change-status')?.[0]).toEqual([YELLOW_ROW.row_key, '已整改'])
  })
})

describe('ComplianceCard', () => {
  it('依次展示风险项、等级、依据与六项字段', () => {
    const wrapper = mount(ComplianceCard, { props: { row: GREEN_ROW } })

    expect(wrapper.find('.risk-item').text()).toBe(GREEN_ROW.item)
    expect(wrapper.find('.level-badge').text()).toBe(GREEN_ROW.risk_level)
    expect(wrapper.find('.basis-text').text()).toBe('尚无可核实依据')
    expect(wrapper.text()).toContain('整改建议')
    expect(wrapper.text()).toContain('需人工核实')
  })
})

describe('ExportDialog', () => {
  function mountDialog(task: Task) {
    const pinia = createPinia()
    setActivePinia(pinia)
    useTaskStore().setTask(task)
    return mount(ExportDialog, {
      props: { taskId: task.id, sections: SECTIONS },
      global: { plugins: [pinia] },
    })
  }

  it('pending>0 时导出按钮 disabled 且同屏显示原因', async () => {
    const wrapper = mountDialog(makeTask({ compliance_rows: [RED_ROW] }))

    await wrapper.find('.export-open').trigger('click')

    expect(wrapper.find('.btn-primary').attributes('disabled')).toBeDefined()
    expect(wrapper.find('.gate-reason').text()).toBe('还有 1 项红黄风险待处理')
  })

  it('422 时保留对话框并 toast 后端 message', async () => {
    const wrapper = mountDialog(makeTask({ compliance_rows: [GREEN_ROW] }))
    mockedExport.mockRejectedValue(
      new ApiError('COMPLIANCE_PENDING', '还有 2 项红黄风险待处理', undefined, 422),
    )

    await wrapper.find('.export-open').trigger('click')
    expect(wrapper.find('.btn-primary').attributes('disabled')).toBeUndefined()

    await wrapper.find('.btn-primary').trigger('click')
    await flushPromises()

    expect(wrapper.find('.toast').text()).toBe('还有 2 项红黄风险待处理')
    expect(wrapper.find('.dialog').exists()).toBe(true)
    expect(mockedExport).toHaveBeenCalledWith('task-1', {
      format: 'docx',
      sections: ['insight', 'listing', 'compliance', 'quality'],
      contents: SECTIONS,
    })
  })
})
