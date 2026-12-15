import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import ToolInquiry from '../ToolInquiry.vue'
import { post } from '@/api/client'

vi.mock('@/api/client', () => ({ post: vi.fn() }))
const props = { projectId: 'a', product: '水杯', intent: '查看风险' }
afterEach(() => { vi.restoreAllMocks(); vi.clearAllMocks() })

it('取消确认不发请求，允许查询时不附带写入凭据，未审查不等于零风险', async () => {
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
  const panel = mount(ToolInquiry, { props })
  await panel.vm.query()
  expect(post).not.toHaveBeenCalled()
  confirm.mockReturnValue(true)
  vi.mocked(post).mockResolvedValueOnce({
    project_id: 'a', available:true, mode:'native_tool_calling', final_text:'已通过',
    tool_calls: [{ tool_name:'compliance_risk_query', tool_call_id:'call', status:'completed',
      arguments: { secret:'unexpected-value' }, result:{ findings_count:0, audit_status:null } }],
  })
  await panel.vm.query()
  await flushPromises()
  expect(post).toHaveBeenCalledWith('/api/v1/agent/function-calling', {
    project_id:'a', message:props.intent, idempotency_key:expect.any(String),
  }, expect.anything())
  expect(panel.text()).toContain('尚无有效审查记录')
  expect(panel.text()).not.toContain('已通过')
  expect(panel.text()).not.toContain('unexpected-value')
  panel.unmount()
})

it('拒绝显示其他项目返回内容', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  vi.mocked(post).mockResolvedValueOnce({ project_id:'b', final_text:'other project', available:true, tool_calls:[] })
  const panel = mount(ToolInquiry, { props })
  await panel.vm.query()
  await flushPromises()
  expect(panel.text()).not.toContain('other project')
  expect(panel.get('[role=alert]').text()).toContain('未能确认')
  panel.unmount()
})
