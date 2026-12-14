import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { getTask, type ComplianceRow, type Task } from '@/api/endpoints/tasks'
import { getRevisions, type RevisionsResult } from '@/api/endpoints/sections'
import { recheckCompliance, updateComplianceStatus } from '@/api/endpoints/compliance'
import { useTaskStore } from '@/stores/task'
import { recheckMessage, reportRelease } from '../reportRelease'
import SectionTabs from '../SectionTabs.vue'

vi.mock('@/api/endpoints/tasks', () => ({ getTask: vi.fn() }))
vi.mock('@/api/endpoints/sections', () => ({ getRevisions: vi.fn() }))
vi.mock('@/api/endpoints/compliance', () => ({ updateComplianceStatus: vi.fn(), recheckCompliance: vi.fn() }))

function risk(key: string): ComplianceRow {
  return { item: key, row_key: key, basis: '供应商文件', risk_level: '黄', action_status: '待处理', need_verify: '是', action: '核对' }
}
function task(id = 'a'): Task {
  const check = { status: 'pass' as const, version: 1, summary: '已核对' }
  return {
    id, status: 'done', workflow_version: 2, stage: '', progress: 4, error: '', created: 0,
    info: { product: '保温杯', market: '美国', platform: 'Amazon', selling_points: '', params: '', languages: [], category: '' },
    sections: { product: '产品', insight: '洞察', listing: '文案', compliance: '检测' },
    compliance_review: { state: 'current', checks: { product: check, insight: check, listing: check } },
    compliance_rows: [], demo: true, demo_notice: '',
  }
}
const review = {
  overall_status: 'WARNING' as const, pending_count: 0, evidence: [], findings: [], demo: true, rules_version: 1,
}

describe('当前版本的导出判断', () => {
  it('演示数据可导出也不把结果称作平台通过', () => {
    expect(reportRelease({ task: task(), pending: 0, review })).toEqual({ state: 'ready', label: '可导出演示稿', reason: '' })
  })

  it('有合规快照也必须读取独立的发布判断，且后台处理数要和页面一致', () => {
    expect(reportRelease({ task: task(), pending: 0 }).state).toBe('unavailable')
    expect(reportRelease({ task: task(), pending: 0, loading: true }).state).toBe('waiting')
    expect(reportRelease({ task: task(), pending: 0, review, error: true }).state).toBe('unavailable')
    expect(reportRelease({ task: task(), pending: 0, review, busy: true }).state).toBe('waiting')
    expect(reportRelease({ task: task(), pending: 0, review: { ...review, pending_count: 1 } }).state).toBe('unavailable')
    expect(reportRelease({ task: task(), pending: 1, review: { ...review, pending_count: 1 } }).state).toBe('blocked')
  })

  it.each(['BLOCKED', 'NEEDS_REVIEW'] as const)('零待处理也不能绕过 %s', (status) => {
    const result = reportRelease({ task: task(), pending: 0, review: { ...review, overall_status: status } })
    expect(result.reason).not.toBe('')
    expect(result.state).not.toBe('ready')
  })

  it('正文失效、缺少受审段落、无效版本都拦截，旧版任务按旧规则导出', () => {
    const current = task()
    current.compliance_review!.checks.listing!.version = 0
    expect(reportRelease({ task: current, pending: 0, review }).state).toBe('review')
    current.compliance_review = { state: 'current', checks: {} }
    expect(reportRelease({ task: current, pending: 0, review }).state).toBe('review')
    current.compliance_review = { state: 'stale', checks: {} }
    expect(reportRelease({ task: current, pending: 0, review }).reason).toContain('请重新核验')
    current.workflow_version = 1
    expect(reportRelease({ task: current, pending: 0 }).state).toBe('ready')
  })

  it('A、B → B、C 时正确提示 1 个新增项，缺失或重复标识不声称无新增', () => {
    const begin = [risk('A'), risk('B')]
    const counts = { before: 2, after: 2 }
    expect(recheckMessage(begin, [risk('B'), risk('C')], counts, true)).toContain('新增 1 项')
    expect(recheckMessage(begin, [risk('B'), risk('')], counts, true)).toContain('当前有 2 项')
    expect(recheckMessage(begin, [risk('B'), risk('B')], counts, true)).toContain('当前有 2 项')
  })
})

describe('报告切换和异步回填', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    setActivePinia(createPinia())
  })

  it('切换报告后旧版正文预览、历史记录与迟到的接口响应不外带', async () => {
    const store = useTaskStore()
    const history: RevisionsResult = { current: '旧文案', current_time: 0, current_version: 2, history: [], limit: 20 }
    store.setTask(task('a'))
    store.setPreview('listing', 1, '旧文案')
    store.revisions.listing = history
    vi.mocked(getRevisions).mockResolvedValue(history)
    vi.mocked(getTask).mockResolvedValue({ task: task('a') })
    vi.mocked(updateComplianceStatus).mockResolvedValue({ row: risk('old'), pending_count: 9 })
    vi.mocked(recheckCompliance).mockResolvedValue({ rows: [risk('old')], preserved: [] })
    const pending = [store.loadRevisions('listing'), store.loadTask('a'),
      store.setComplianceStatus('old', '已确认'), store.recheckCompliance()]
    store.setTask(task('b'))
    await Promise.all(pending)
    expect(store.current?.id).toBe('b')
    expect(store.current?.compliance_rows).toEqual([])
    expect(store.pendingCount).toBe(0)
    expect(store.previewVersion).toBeNull()
    expect(store.revisions.listing).toBeNull()
    expect(store.loading).toBe(false)
    expect(getTask).toHaveBeenCalledTimes(1)
  })

  it('重新核验完成但回读失败时不能把旧判断套在新风险行上', async () => {
    const store = useTaskStore()
    store.setTask(task())
    vi.mocked(recheckCompliance).mockResolvedValue({ rows: [risk('new')], preserved: [] })
    vi.mocked(getTask).mockRejectedValue(new Error('断网'))
    expect(await store.recheckCompliance()).toBeNull()
    expect(store.pendingCount).toBe(1)
    expect(store.current?.compliance_review?.state).toBe('pending')
    expect(reportRelease({ task: store.current, pending: 1, review }).state).not.toBe('ready')
  })

  it('同一段并发读取时只使用最后发起的请求', async () => {
    const store = useTaskStore()
    store.setTask(task())
    const history: RevisionsResult = { current: '新版', current_time: 0, current_version: 2, history: [], limit: 20 }
    vi.mocked(getRevisions).mockResolvedValueOnce({ ...history, current: '旧版' }).mockResolvedValueOnce(history)
    await Promise.all([store.loadRevisions('listing'), store.loadRevisions('listing')])
    expect(store.revisions.listing?.current).toBe('新版')
  })
})

describe('四段键盘导航', () => {
  it('左右循环并支持 Home/End，Tab 仅停在选中项，指向正文面板', async () => {
    const wrapper = mount(SectionTabs, {
      props: { sections: task().sections, activeSection: 'product', workflowVersion: 2, panelId: 'body' },
      attachTo: document.body,
    })
    try {
      const tabs = wrapper.findAll('[role="tab"]')
      expect(tabs.map((item) => item.attributes('tabindex'))).toEqual(['0', '-1', '-1', '-1'])
      expect(tabs[0].attributes('aria-controls')).toBe('body')
      await tabs[0].trigger('keydown', { key: 'ArrowLeft' })
      expect(document.activeElement).toBe(tabs[3].element)
      await wrapper.setProps({ activeSection: 'compliance' })
      await tabs[3].trigger('keydown', { key: 'ArrowRight' })
      await tabs[3].trigger('keydown', { key: 'Home' })
      await wrapper.setProps({ activeSection: 'product' })
      await tabs[0].trigger('keydown', { key: 'End' })
      expect(wrapper.emitted('change')).toEqual([['compliance'], ['product'], ['product'], ['compliance']])
    } finally {
      wrapper.unmount()
    }
  })
})
