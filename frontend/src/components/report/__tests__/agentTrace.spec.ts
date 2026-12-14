import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { ReportExecution } from '@/api/endpoints/reportExecution'
import type { Task } from '@/api/endpoints/tasks'
import { agentTrace } from '../agentTrace'
import AgentTracePanel from '../AgentTracePanel.vue'
import { reportRelease } from '../reportRelease'

const task: Task = {
  id: 't', status: 'done', workflow_version: 2, stage: '', progress: 4, error: '', created: 0,
  info: { product: '保温杯', market: '美国', platform: 'Amazon', selling_points: '', params: '500 mL', languages: [], category: '' },
  sections: { product: '产品', insight: '洞察', listing: '文案', compliance: '检测' },
  compliance_review: { state: 'current', checks: {
    product: { version: 2, status: 'pass', summary: '符合资料' },
    insight: { version: 1, status: 'manual_review', summary: '待核实' },
    listing: { version: 3, status: 'risk', summary: '需修订' },
  } },
  compliance_rows: [{ item: '认证', row_key: 'row', basis: '证书', action: '查验证书',
    need_verify: '是', risk_level: '红', action_status: '待处理' }],
  demo: true, demo_notice: '',
}
const run = {
  run_id: 'r', section: 'product', task_id: 't', agent_id: 'agent_1', state: 'completed', started_at: 5, finished_at: 6,
  demo: true, output_version: 1, phase: 'generate',
}
const data: ReportExecution = {
  runs: [run, { ...run, section: 'compliance', input_versions: { listing: 3, product: 2, insight: 1 } }],
  calls: [], word_check: null, review: { demo: true, overall_status: 'WARNING', pending_count: 1,
    evidence: [], findings: [], rules_version: 4 },
}
const props = { task, data, release: reportRelease({ task, pending: 1, review: data.review }), pending: 1, loading: false, error: '' }

describe('执行证据的数据边界', () => {
  it('按依赖顺序还原实际输入，区分流程输出和后续受审版本', () => {
    const stages = agentTrace(task, data)
    expect(stages).toHaveLength(4)
    expect(stages[0]).toMatchObject({ id: 'agent_1', input: '产品资料', output: 'v1', reviewed: 'v2 · 通过' })
    expect(stages[3].input).toBe('产品 v2 · 市场 v1 · 文案 v3')
    expect(stages[1]).toMatchObject({ id: undefined, status: '未记录', output: '', reviewed: 'v1 · 需人工复核' })
  })

  it('同一时刻以后追加的失败重试为准，忽略其他报告或非法版本', () => {
    const records = [run, { ...run, state: 'failed', phase: 'repair', input_versions: { product: -2 } },
      { ...run, task_id: 'other', started_at: 9, output_version: 8 }]
    expect(agentTrace(task, { ...data, runs: records })[0]).toMatchObject({
      phase: '定向修订', status: '失败', input: '未记录', output: '',
    })
  })

  it('正文已修改时，不把旧版核验套在当前正文上', () => {
    const stale = { ...task, compliance_review: { ...task.compliance_review!, state: 'stale' as const } }
    expect(agentTrace(stale, data).every(node => !node.reviewed)).toBe(true)
  })
})

describe('智能体证据只读入口', () => {
  // jsdom 没有原生模态行为；实际键盘焦点归还和 Escape 在 Chromium 内验证。
  const previous = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close }
  beforeAll(() => { Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) { this.open = true },
    close(this: HTMLDialogElement) { this.open = false },
  }) })
  afterAll(() => { Object.assign(HTMLDialogElement.prototype, previous) })

  it('不把演示写成真实调用；可以定位风险、查看原始记录、判断依据与对应正文', async () => {
    const wrapper = mount(AgentTracePanel, { props })
    expect(wrapper.text()).toContain('演示数据 · 非模型生成')
    expect(wrapper.text()).toContain('1 项红黄风险待处理')
    expect(wrapper.text()).toContain('查验证书')
    expect(wrapper.text()).toContain('规则快照 v4')
    await wrapper.get('[data-stage="listing"] button').trigger('click')
    await wrapper.get('.decisions section:first-child button').trigger('click')
    await wrapper.get('.section-line button').trigger('click')
    await wrapper.get('.decisions section:last-child button').trigger('click')
    expect(wrapper.emitted('inspect')).toEqual([['listing']])
    expect(wrapper.emitted('locate')).toHaveLength(1)
    expect(wrapper.emitted('records')).toEqual([[], [true]])
    wrapper.unmount()
  })

  it('无明细时不猜测调用成功，来源缺失和风险不一致分别提示', async () => {
    const wrapper = mount(AgentTracePanel, { props: { ...props, task: { ...task, demo: false }, data: undefined,
      error: '读取失败', release: reportRelease({ task, pending: 1, error: true }) } })
    expect(wrapper.text()).toContain('模型调用未记录')
    expect(wrapper.text()).toContain('判断未就绪')
    expect(wrapper.text()).not.toContain('已完成')
    await wrapper.setProps({ data, error: '', pending: 0, release: reportRelease({ task, pending: 0, review: data.review }) })
    expect(wrapper.text()).toContain('风险状态需刷新')
    expect(wrapper.text()).not.toContain('定位待处理风险')
    wrapper.unmount()
  })
})
