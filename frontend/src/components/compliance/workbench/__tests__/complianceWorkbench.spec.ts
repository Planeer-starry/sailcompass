import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'

vi.mock('@/stores/session', () => ({
  useSessionStore: () => ({ user: { id: 'user-1', username: 'alice', role: 'user' } }),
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
    enrichRiskRow: vi.fn(),
    listHandlerOptions: vi.fn(),
    getRisk: vi.fn(),
    listEvidence: vi.fn(),
    listRemediations: vi.fn(),
    listReviews: vi.fn(),
    listTimeline: vi.fn(),
    generateReport: vi.fn(),
    downloadReport: vi.fn(),
    addEvidence: vi.fn(),
    assignRisk: vi.fn(),
    createRemediation: vi.fn(),
    submitRemediation: vi.fn(),
    reviewRemediation: vi.fn(),
    suggestRemediation: vi.fn(),
  }
})

import {
  getRiskStatistics, getTaskAgents, getTaskAudit, listRisks, listReports, recheckComplianceTask,
  enrichRiskRow, generateReport, listEvidence, listRemediations, listReviews, listTimeline, getRisk,
  type AgentsResponse, type AuditResponse, type RiskItem, type RiskStatistics,
} from '@/api/endpoints/complianceWorkflow'
import ComplianceWorkbench from '@/components/compliance/workbench/ComplianceWorkbench.vue'
import type { Task } from '@/api/endpoints/tasks'

const TASK: Task = {
  id: 'task-abc123456789', status: 'done', stage: '', progress: 100, error: '', created: 1765700000,
  info: { product: '316 不锈钢保温杯', selling_points: '12 小时保温', params: '500ml / 316 钢', category: '家居生活', platform: 'Amazon', market: '美国', languages: ['English'] },
  sections: { insight: '# 洞察', listing: '# Listing', compliance: '# 合规', quality: '' },
  compliance_rows: [], demo: false, demo_notice: '', workflow_version: 2,
}

const STATS: RiskStatistics = {
  total: 2, high: 1, medium: 1, low: 0, pending: 1, processing: 1, awaiting_review: 0,
  verified: 0, rejected: 0, further_review: 0, no_action_required: 0,
  processing_rate: 0.5, review_pass_rate: 0.333, by_level: { 红: 1, 黄: 1, 绿: 0 },
  by_status: { pending: 1, processing: 1, awaiting_review: 0, verified: 0, rejected: 0, further_review: 0, no_action_required: 0 },
}

const AGENTS: AgentsResponse = {
  task_id: TASK.id, status: 'done', workflow_version: 2,
  sections: [
    { section: 'product', label: '产品分析', has_content: true, content_length: 587, version: 1 },
    { section: 'insight', label: '市场洞察', has_content: true, content_length: 1403, version: 1 },
    { section: 'listing', label: 'Listing 优化', has_content: true, content_length: 1826, version: 2 },
    { section: 'compliance', label: '合规核验', has_content: true, content_length: 3218, version: 1 },
  ],
  agent_audits: [],
  compliance_review: { state: 'current', checks: {} },
}

const AUDIT: AuditResponse = {
  task_id: TASK.id,
  compliance_review: {
    state: 'current',
    checks: {
      product: { status: 'pass', summary: '参数有依据', version: 1 },
      insight: { status: 'manual_review', summary: '市场数据待核验', version: 1 },
      listing: { status: 'risk', summary: '文案承诺需整改', version: 2 },
    },
  },
  agent_audits: [{
    audit_id: 'audit-1', audit_version: 1, overall_status: 'BLOCKED', summary: '本次核验记录 2 项发现',
    findings: [
      { finding_id: 'f1', severity: 'HIGH', problem: '保温性能宣称缺测试依据', recommended_fix: '补充测试报告', category: 'COMPLIANCE', source_agent: 'agent_4' },
    ],
    agent_results: { agent_1: 'PASS', agent_2: 'NEEDS_REVIEW', agent_3: 'NEEDS_REVIEW' },
    phase: 'initial', reviewed_at: 1765700000,
  }],
  needs_review: ['compliance'],
  recheck_history: [],
}

const RISKS: RiskItem[] = [
  { risk_id: 'risk-red', task_id: TASK.id, item: '标题含绝对化用语', risk_level: '红', basis: '广告法第九条', action: '删除绝对化用语', need_verify: '是', processing_status: 'pending', source_ok: true },
  { risk_id: 'risk-yellow', task_id: TASK.id, item: '防漏宣称缺测试依据', risk_level: '黄', basis: '需测试说明', action: '补充测试条件', need_verify: '', processing_status: 'processing', source_ok: true },
]

const mockedStats = vi.mocked(getRiskStatistics)
const mockedAgents = vi.mocked(getTaskAgents)
const mockedAudit = vi.mocked(getTaskAudit)
const mockedRisks = vi.mocked(listRisks)
const mockedReports = vi.mocked(listReports)
const mockedRecheck = vi.mocked(recheckComplianceTask)
const mockedEnrich = vi.mocked(enrichRiskRow)
const mockedGenerate = vi.mocked(generateReport)
const mockedEvidence = vi.mocked(listEvidence)
const mockedRemediations = vi.mocked(listRemediations)
const mockedReviews = vi.mocked(listReviews)
const mockedTimeline = vi.mocked(listTimeline)
const mockedGetRisk = vi.mocked(getRisk)

beforeEach(() => {
  mockedStats.mockReset().mockResolvedValue(STATS)
  mockedAgents.mockReset().mockResolvedValue(AGENTS)
  mockedAudit.mockReset().mockResolvedValue(AUDIT)
  mockedRisks.mockReset().mockResolvedValue({ items: RISKS, page: 1, page_size: 100, total: 2 })
  mockedReports.mockReset().mockResolvedValue({ items: [], total: 0 })
  mockedRecheck.mockReset().mockResolvedValue({ rows: [], preserved: [] })
  mockedEnrich.mockReset().mockResolvedValue({ handler: 'alice', updated_at: '2026-12-14T23:48:00+08:00', source: 'remediation' })
  mockedGenerate.mockReset()
  mockedEvidence.mockReset().mockResolvedValue({ items: [], total: 0 })
  mockedRemediations.mockReset().mockResolvedValue({ items: [], total: 0 })
  mockedReviews.mockReset().mockResolvedValue({ items: [], total: 0 })
  mockedTimeline.mockReset().mockResolvedValue({ items: [], total: 0 })
  mockedGetRisk.mockReset().mockResolvedValue(RISKS[0])
})

function mountWorkbench() {
  return mount(ComplianceWorkbench, {
    props: { task: TASK },
    global: { stubs: { ManualProcessing: true } },
  })
}

describe('ComplianceWorkbench 概览与商品信息', () => {
  it('渲染合规检测页头与真实任务数据的商品信息', async () => {
    const wrapper = mountWorkbench()
    await flushPromises()
    const text = wrapper.text()
    expect(text).toContain('合规检测')
    expect(text).toContain('AI 智能审查 · 风险识别 · 人工整改 · 独立复核')
    expect(text).toContain('查看审查流程')
    expect(text).toContain('合规规则库')
    expect(text).toContain('导出报告')
    expect(text).toContain('316 不锈钢保温杯')
    expect(text).toContain('500ml / 316 钢')
    expect(text).toContain('Amazon')
    expect(text).toContain('美国')
    expect(text).toContain('执行完成')
    expect(mockedStats).toHaveBeenCalledWith({ task_id: TASK.id }, expect.any(AbortSignal))
  })

  it('风险总览使用后端返回的统计与比率（不自行计算）', async () => {
    const wrapper = mountWorkbench()
    await flushPromises()
    const overview = wrapper.find('.cw-overview')
    const text = overview.text()
    expect(text).toContain('风险总数')
    expect(text).toContain('高风险')
    expect(text).toContain('中风险')
    expect(text).toContain('低风险')
    expect(text).toContain('50.0%')
    expect(text).toContain('33.3%')
    // 七状态计数
    expect(text).toContain('待处理')
    expect(text).toContain('已整改待复核')
    expect(text).toContain('已复核通过')
    expect(text).toContain('复核不通过')
    expect(text).toContain('需进一步复核')
    expect(text).toContain('无需整改')
  })

  it('统计接口失败时展示错误与重试，而不是显示零风险', async () => {
    mockedStats.mockRejectedValue(new Error('统计服务不可用'))
    const wrapper = mountWorkbench()
    await flushPromises()
    const overview = wrapper.find('.cw-overview')
    expect(overview.text()).toContain('风险统计加载失败：统计服务不可用')
    expect(overview.text()).toContain('重试')
    expect(overview.text()).not.toContain('风险总数')
  })
})

describe('ComplianceWorkbench 四 Agent 流程', () => {
  it('展示四阶段执行状态、内容长度、版本与审查结果', async () => {
    const wrapper = mountWorkbench()
    await flushPromises()
    const agents = wrapper.find('#cw-agents')
    expect(agents.text()).toContain('产品分析')
    expect(agents.text()).toContain('市场调研')
    expect(agents.text()).toContain('Listing 优化')
    expect(agents.text()).toContain('独立质量与合规审查')
    expect(agents.text()).toContain('587 字')
    expect(agents.text()).toContain('v2')
    expect(agents.text()).toContain('核验通过')
    expect(agents.text()).toContain('发现风险')
    expect(agents.text()).toContain('需人工核验')
    expect(agents.text()).toContain('禁止发布')
  })

  it('无审查记录时展示「暂无审查记录」而不编造', async () => {
    mockedAgents.mockResolvedValue({ ...AGENTS, sections: [], compliance_review: {} })
    mockedAudit.mockResolvedValue({ task_id: TASK.id, compliance_review: {}, agent_audits: [], needs_review: [], recheck_history: [] })
    const wrapper = mountWorkbench()
    await flushPromises()
    const agents = wrapper.find('#cw-agents')
    expect(agents.text()).toContain('暂无审查记录')
  })

  it('打开 Agent 4 详情抽屉展示检查项与问题记录', async () => {
    const wrapper = mountWorkbench()
    await flushPromises()
    const detailButton = wrapper.findAll('#cw-agents button').find((button) => button.text().includes('Agent 4 详情'))
    await detailButton!.trigger('click')
    const drawer = wrapper.find('.cw-agent-drawer')
    expect(drawer.exists()).toBe(true)
    expect(drawer.text()).toContain('Agent 4 · 独立质量与合规审查')
    expect(drawer.text()).toContain('检查项')
    expect(drawer.text()).toContain('文案承诺需整改')
    expect(drawer.text()).toContain('问题记录')
    expect(drawer.text()).toContain('保温性能宣称缺测试依据')
    expect(drawer.text()).toContain('修正历史')
    expect(drawer.text()).toContain('复核状态')
  })

  it('重新审查调用新 recheck 接口并刷新', async () => {
    const wrapper = mountWorkbench()
    await flushPromises()
    const recheck = wrapper.findAll('#cw-agents .cw-btn--primary')[0]
    await recheck.trigger('click')
    await flushPromises()
    expect(mockedRecheck).toHaveBeenCalledWith(TASK.id)
    expect(wrapper.find('#cw-agents').text()).toContain('已重新完成合规审查')
  })
})

describe('ComplianceWorkbench 风险列表', () => {
  it('展示风险行且处理人/更新时间来自富化数据', async () => {
    const wrapper = mountWorkbench()
    await flushPromises()
    const rows = wrapper.findAll('.cw-table tbody tr')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('标题含绝对化用语')
    expect(rows[0].text()).toContain('高风险')
    expect(rows[0].text()).toContain('待处理')
    expect(rows[1].text()).toContain('防漏宣称缺测试依据')
    expect(rows[1].text()).toContain('处理中')
    expect(rows[1].text()).toContain('alice')
    expect(rows[1].text()).toContain('2026-12-14 23:48')
    expect(mockedEnrich).toHaveBeenCalledWith(TASK.id, 'risk-yellow', expect.any(AbortSignal))
  })

  it('支持按名称搜索与按等级筛选', async () => {
    const wrapper = mountWorkbench()
    await flushPromises()
    const search = wrapper.find('.cw-search input')
    await search.setValue('防漏')
    await flushPromises()
    expect(wrapper.findAll('.cw-table tbody tr')).toHaveLength(1)
    expect(wrapper.find('.cw-table tbody').text()).toContain('防漏宣称缺测试依据')
    await search.setValue('')
    await flushPromises()
    const levelSelect = wrapper.findAll('.cw-toolbar select')[0]
    await levelSelect.setValue('红')
    await flushPromises()
    expect(wrapper.findAll('.cw-table tbody tr')).toHaveLength(1)
    expect(wrapper.find('.cw-table tbody').text()).toContain('标题含绝对化用语')
  })

  it('点击风险名称打开详情抽屉（五个 Tab）并加载证据链', async () => {
    mockedEvidence.mockResolvedValue({
      items: [{
        evidence_id: 'ev-1', project_id: TASK.id, task_id: TASK.id, risk_id: 'risk-red', evidence_type: 'official_rule',
        evidence_name: '广告法第九条', evidence_content: '绝对化用语禁止', source_url: 'https://www.gov.cn/',
        source_type: 'external', source_agent: '', source_file_id: '', captured_at: '2026-12-14T10:00:00+08:00',
        source_version: 'v1', verification_status: 'verified', created_at: '2026-12-14T10:00:00+08:00',
      }],
      total: 1,
    })
    const wrapper = mountWorkbench()
    await flushPromises()
    await wrapper.find('.cw-risk-name').trigger('click')
    await flushPromises()
    const drawer = wrapper.find('.cw-risk-drawer')
    expect(drawer.exists()).toBe(true)
    expect(drawer.findAll('.cw-tab').map((tab) => tab.text().replace(/\d+/g, '').trim())).toEqual([
      '风险详情', '证据依据', '整改记录', '人工复核', '操作历史',
    ])
    expect(drawer.text()).toContain('风险名称')
    expect(drawer.text()).toContain('广告法第九条')
    await drawer.findAll('.cw-tab')[1].trigger('click')
    await flushPromises()
    expect(drawer.text()).toContain('官方规则')
    expect(drawer.text()).toContain('广告法第九条')
    expect(drawer.text()).toContain('www.gov.cn')
    expect(drawer.text()).toContain('已核验')
  })
})

describe('ComplianceWorkbench 报告导出中心', () => {
  it('生成 blocked 报告时明确显示未通过与阻止原因', async () => {
    mockedGenerate.mockResolvedValue({
      report_id: 'rpt-1', report_type: 'review', project_id: TASK.id, task_id: TASK.id,
      generated_by: 'user-1', generated_at: '2026-12-14T23:50:00+08:00', report_status: 'blocked',
      blocked_reasons: ['存在 2 项风险尚未完成复核'], file_path: '/tmp/rpt-1.pdf', report_version: 1,
    })
    const wrapper = mountWorkbench()
    await flushPromises()
    const cards = wrapper.findAll('.cw-report-card')
    expect(cards).toHaveLength(3)
    expect(cards[0].text()).toContain('完整合规审查报告')
    expect(cards[1].text()).toContain('风险整改报告')
    expect(cards[2].text()).toContain('合规复核报告')
    await cards[2].find('button.cw-btn--primary').trigger('click')
    await flushPromises()
    expect(mockedGenerate).toHaveBeenCalledWith(TASK.id, 'review', 'pdf')
    const result = wrapper.find('.cw-report-result')
    expect(result.text()).toContain('未通过（blocked）')
    expect(result.text()).toContain('存在 2 项风险尚未完成复核')
    expect(result.text()).not.toContain('审查通过')
  })

  it('展示报告历史与 blocked 阻止原因', async () => {
    mockedReports.mockResolvedValue({
      items: [{
        report_id: 'rpt-old', report_type: 'full', project_id: TASK.id, task_id: TASK.id, generated_by: 'user-1',
        generated_at: '2026-12-14T22:00:00+08:00', report_status: 'blocked', blocked_reasons: ['仍有待处理风险'],
        file_path: '/tmp/old.pdf', report_version: 2,
      }, {
        report_id: 'rpt-old2', report_type: 'full', project_id: TASK.id, task_id: TASK.id, generated_by: 'user-1',
        generated_at: '2026-12-14T21:00:00+08:00', report_status: 'passed', blocked_reasons: [],
        file_path: '/tmp/old2.pdf', report_version: 1,
      }],
      total: 2,
    })
    const wrapper = mountWorkbench()
    await flushPromises()
    const list = wrapper.find('.cw-report-list')
    expect(list.findAll('li')).toHaveLength(2)
    expect(list.text()).toContain('完整合规审查报告')
    expect(list.text()).toContain('未通过（blocked）')
    expect(list.text()).toContain('审查通过')
    expect(list.text()).toContain('仍有待处理风险')
    expect(list.text()).toContain('第 2 版')
  })
})
