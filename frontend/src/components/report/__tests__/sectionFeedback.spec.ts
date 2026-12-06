import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import SectionFeedback from '@/components/report/SectionFeedback.vue'
import { submitSectionFeedback } from '@/api/endpoints/sections'

vi.mock('@/api/endpoints/sections', () => ({ submitSectionFeedback: vi.fn() }))

describe('报告段落反馈', () => {
  it('提交失败保留内容，重试复用原提交标识并显示成功', async () => {
    const submit = vi.mocked(submitSectionFeedback)
    submit.mockRejectedValueOnce(new Error('网络暂不可用')).mockResolvedValueOnce({ id: 'accepted' })
    const wrapper = mount(SectionFeedback, { props: { taskId: 'task-1', section: 'listing' } })
    await wrapper.get('button').trigger('click')
    const form = wrapper.get('form')
    expect(form.get('button').element.disabled).toBe(true)
    await form.get('input[value="needs_improvement"]').setValue(true)
    await form.get('textarea').setValue('  请核对规格。  ')
    await form.trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toBe('网络暂不可用')
    expect(form.get('textarea').element.value).toBe('  请核对规格。  ')
    await form.trigger('submit')
    await flushPromises()
    expect(submit.mock.calls[0].slice(0, 3)).toEqual(submit.mock.calls[1].slice(0, 3))
    expect(submit).toHaveBeenCalledWith('task-1', 'listing', {
      submission_id: expect.any(String), rating: 'needs_improvement', comment: '请核对规格。',
    }, expect.any(AbortSignal))
    expect(wrapper.get('[role="status"]').text()).toContain('反馈已提交')
    wrapper.unmount()
  })
})
