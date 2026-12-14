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

vi.mock('@/api/endpoints/complianceWorkflow', async () => {
  const actual = await vi.importActual<typeof import('@/api/endpoints/complianceWorkflow')>('@/api/endpoints/complianceWorkflow')
  return {
    ...actual,
    getRiskStatistics: vi.fn(),
    getTaskAgents: vi.fn(),
    getTaskAudit: vi.fn(),
    listRisks: vi.fn(),
    listReports: vi.fn(),
    recheckComplianceTask: vi.fn(),
    listenHandlerOptions: vi.fn(),
    listHandlerOptions: vi.fn(),
  }
})

vi.mock('@/api/endpoints/chat', () => ({
  chat: vi.fn(),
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

import { getTask, type ComplianceRow, type Task, type TaskInfo, type TaskSections } from '@/api/endpoints/tasks'
import { getRevisions } from '@/api/endpoints/sections'
import { ApiError } from '@/api/client'
import {
  getRiskStatistics, getTaskAgents, getTaskAudit, listRisks, listReports, recheckComplianceTask,
} from '@/api/endpoints/complianceWorkflow'
import { GLOSSARY, REPORT_KEY_TERMS } from '@/data/glossary'
import GlossaryPanel from '@/components/report/GlossaryPanel.vue'
import Help from '@/views/Help.vue'
import Report from '@/views/Report.vue'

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
  insight: '## 市场机会\n\n北美保温杯需求稳定。',
  listing: '## 商品标题\n\n12 小时保温杯',
  compliance: '## 合规提示\n\n注意 FDA 声明。',
  quality: '## 质检结论\n\n整体通过。',
}

function row(key: string, level: string, status = '待处理'): ComplianceRow {
  return {
    item: `风险项 ${key}`,
    risk_level: level,
    basis: '平台规则',
    action: '按要求整改',
    need_verify: '否',
    action_status: status,
    row_key: key,
  }
}

function makeTask(rows: ComplianceRow[]): Task {
  return {
    id: 'task-1',
    status: 'done',
    stage: '',
    progress: 100,
    error: '',
    created: 0,
    info: { ...INFO, languages: [...INFO.languages] },
    sections: { ...DONE_SECTIONS },
    compliance_rows: rows,
    demo: false,
    demo_notice: '',
  }
}

const mockedGetTask = vi.mocked(getTask)
const mockedRecheckTask = vi.mocked(recheckComplianceTask)
const mockedRevisions = vi.mocked(getRevisions)
const mockedStats = vi.mocked(getRiskStatistics)
const mockedAgents = vi.mocked(getTaskAgents)
const mockedAudit = vi.mocked(getTaskAudit)
const mockedRisks = vi.mocked(listRisks)
const mockedReports = vi.mocked(listReports)

let mounted: VueWrapper[] = []

afterEach(() => {
  for (const wrapper of mounted) wrapper.unmount()
  mounted = []
})

beforeEach(() => {
  routeState.taskId = 'task-1'
  routeState.section = undefined
  mockedGetTask.mockReset()
  mockedRecheckTask.mockReset()
  mockedRevisions.mockReset()
  mockedStats.mockReset().mockResolvedValue({
    total: 2, high: 1, medium: 1, low: 0, pending: 2, processing: 0, awaiting_review: 0,
    verified: 0, rejected: 0, further_review: 0, no_action_required: 0, processing_rate: 0, review_pass_rate: 0,
    by_level: { 红: 1, 黄: 1, 绿: 0 },
    by_status: { pending: 2, processing: 0, awaiting_review: 0, verified: 0, rejected: 0, further_review: 0, no_action_required: 0 },
  })
  mockedAgents.mockReset().mockResolvedValue({
    task_id: 'task-1', status: 'done', workflow_version: 1,
    sections: [
      { section: 'product', label: '产品分析', has_content: true, content_length: 12, version: 1 },
      { section: 'insight', label: '市场洞察', has_content: true, content_length: 12, version: 1 },
      { section: 'listing', label: 'Listing 优化', has_content: true, content_length: 12, version: 1 },
      { section: 'compliance', label: '合规核验', has_content: true, content_length: 12, version: 1 },
    ],
    agent_audits: [], compliance_review: { state: 'current', checks: {} },
  })
  mockedAudit.mockReset().mockResolvedValue({
    task_id: 'task-1', compliance_review: { state: 'current', checks: {} },
    agent_audits: [], needs_review: [], recheck_history: [],
  })
  mockedRisks.mockReset().mockResolvedValue({ items: [], page: 1, page_size: 100, total: 0 })
  mockedReports.mockReset().mockResolvedValue({ items: [], total: 0 })
  mockedRevisions.mockResolvedValue({
    current: DONE_SECTIONS.insight,
    current_time: 0,
    current_version: 1,
    history: [],
    limit: 20,
  })
})

describe('glossary 数据', () => {
  it('逐字迁移 legacy 的 25 条术语且无重复', () => {
    expect(GLOSSARY).toHaveLength(25)
    expect(new Set(GLOSSARY.map((entry) => entry.term)).size).toBe(25)

    expect(GLOSSARY[0]).toEqual({
      term: 'Listing',
      tip: '商品详情页，包括标题、五点描述、详情和关键词',
    })
    expect(GLOSSARY.find((entry) => entry.term === '风险等级（红黄绿）')?.tip).toBe(
      '红=必须处理，黄=建议处理，绿=放心',
    )
    expect(GLOSSARY[GLOSSARY.length - 1]).toEqual({
      term: '处理状态',
      tip: '已整改 / 不适用 / 已确认，红项必须逐条表态',
    })
  })

  it('报告关键术语全部收录于 glossary', () => {
    const terms = new Set(GLOSSARY.map((entry) => entry.term))
    for (const term of REPORT_KEY_TERMS) expect(terms.has(term)).toBe(true)
  })
})

describe('GlossaryPanel 术语卡片', () => {
  it('默认收起，点击展开 tip，再点收起', async () => {
    const wrapper = mount(GlossaryPanel, { props: { title: '术语表', entries: GLOSSARY.slice(0, 2) } })
    mounted.push(wrapper)

    expect(wrapper.find('.glossary-tip-text').exists()).toBe(false)
    expect(wrapper.find('.glossary-term').attributes('aria-expanded')).toBe('false')

    await wrapper.find('.glossary-term').trigger('click')
    expect(wrapper.find('.glossary-term').attributes('aria-expanded')).toBe('true')
    expect(wrapper.find('.glossary-tip-text').text()).toBe(
      '商品详情页，包括标题、五点描述、详情和关键词',
    )

    const definition = wrapper.get('.glossary-definition').element
    const terms = wrapper.findAll('.glossary-term')
    await terms[1].trigger('click')
    expect(terms[0].attributes('aria-expanded')).toBe('false')
    expect(wrapper.get('.glossary-definition').element).toBe(definition)
    expect(wrapper.get('.glossary-tip-text').text()).toBe(GLOSSARY[1].tip)

    await terms[1].trigger('click')
    expect(wrapper.get('.report-disclosure').attributes('aria-hidden')).toBe('true')
  })
})

describe('Help 术语表', () => {
  it('复用 glossary 渲染全部术语并支持展开', async () => {
    const wrapper = mount(Help)
    mounted.push(wrapper)

    const terms = wrapper.findAll('.glossary-list .glossary-term')
    expect(terms).toHaveLength(25)
    expect(wrapper.text()).toContain('三步拿到出海四项报告')

    await terms[2].trigger('click')
    expect(wrapper.find('.glossary-tip-text').text()).toBe(
      '买家在平台搜索时输入的字，决定商品能不能被搜到',
    )
  })
})

describe('Report 关键术语行', () => {
  it('展示 7 个关键术语，点击站点展开释义', async () => {
    mockedGetTask.mockResolvedValue({ task: makeTask([]) })
    const wrapper = mount(Report, { global: { plugins: [createPinia()] } })
    mounted.push(wrapper)
    await flushPromises()

    const terms = wrapper.findAll('.glossary-strip .glossary-term')
    expect(terms).toHaveLength(REPORT_KEY_TERMS.length)

    await terms[2].trigger('click')
    expect(wrapper.find('.glossary-strip .glossary-tip-text').text()).toBe(
      '卖给哪个国家或地区，例如美国站、德国站、日本站',
    )
  })
})

describe('Report 合规重新审查（工作台 · 新 recheck 接口）', () => {
  it('点击重新审查调用合规复核接口，成功后展示刷新提示', async () => {
    mockedGetTask.mockResolvedValue({ task: makeTask([row('k1', '红'), row('k2', '黄')]) })
    mockedRecheckTask.mockResolvedValue({ rows: [], preserved: [] })

    const wrapper = mount(Report, { global: { plugins: [createPinia()] } })
    mounted.push(wrapper)
    await flushPromises()

    const button = wrapper.find('#cw-agents .cw-btn--primary')
    expect(button.exists()).toBe(true)
    await button.trigger('click')
    await flushPromises()

    expect(mockedRecheckTask).toHaveBeenCalledWith('task-1')
    expect(wrapper.find('#cw-agents').text()).toContain('已重新完成合规审查')
  })

  it('任务执行中返回 409 冲突时展示冲突提示，不伪造成功', async () => {
    mockedGetTask.mockResolvedValue({ task: makeTask([row('k1', '红')]) })
    mockedRecheckTask.mockRejectedValue(new ApiError('COMPLIANCE_RECHECK_CONFLICT', '任务正在执行中', undefined, 409))

    const wrapper = mount(Report, { global: { plugins: [createPinia()] } })
    mounted.push(wrapper)
    await flushPromises()

    await wrapper.find('#cw-agents .cw-btn--primary').trigger('click')
    await flushPromises()

    expect(wrapper.find('#cw-agents').text()).toContain('任务正在执行中（409 冲突）')
    expect(wrapper.find('#cw-agents').text()).not.toContain('已重新完成合规审查')
  })
})
