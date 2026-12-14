import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { getTaskUsage } from '@/api/endpoints/taskUsage'
import TaskUsagePanel from '@/components/report/TaskUsagePanel.vue'

vi.mock('@/api/endpoints/taskUsage', () => ({ getTaskUsage: vi.fn() }))

describe('报告用量分组', () => {
  it('区分产品分析、机会评分、旧版质检和未归类的调用', async () => {
    const entry = { calls: 1, input_tokens: null, output_tokens: null, unpriced_calls: 1, costs: [] }
    vi.mocked(getTaskUsage).mockResolvedValue({
      demo: false, totals: { ...entry, calls: 4, unpriced_calls: 4 },
      breakdown: [
        { ...entry, section: 'product' }, { ...entry, section: 'opportunity_score' },
        { ...entry, section: 'quality' }, { ...entry, section: null },
      ],
    })
    const wrapper = mount(TaskUsagePanel, { props: { taskId: 'sample', taskStatus: 'done', workflowVersion: 2 } })
    const details = wrapper.get('details')
    details.element.open = true
    await details.trigger('toggle')
    await flushPromises()
    expect(wrapper.findAll('.usage-breakdown strong').map(label => label.text()))
      .toEqual(['产品分析', '市场机会评分', '交叉质检', '其他调用'])
    expect(wrapper.text()).toContain('4 次调用缺少可核算费用')
    expect(wrapper.text()).not.toContain('无真实模型计费')
    wrapper.unmount()
  })
})
