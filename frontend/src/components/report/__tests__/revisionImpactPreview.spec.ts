import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { ApiError } from '@/api/client'
import { previewRevisionImpact, type RevisionImpact } from '@/api/endpoints/revisionImpact'
import RevisionImpactPreview from '@/components/report/RevisionImpactPreview.vue'

vi.mock('@/api/endpoints/revisionImpact', () => ({ previewRevisionImpact: vi.fn() }))

const request = vi.mocked(previewRevisionImpact)
const props = { taskId: 'one', section: 'listing' as const, original: '容量 500 mL', draft: '容量 750 mL' }
const impact: RevisionImpact = {
  section: 'listing', current_version: 1, kind: 'facts_changed',
  changes: [{ field: 'capacity', label: '容量', before: '500 mL', after: '750 mL', submitted: '500 mL', conflict: true }],
  reused: ['product', 'insight'], needs_review: ['compliance'], requires_recheck: true,
  reason: '检测到规格变化。', next_step: '重新核验前三步。',
}

describe('编辑正文：只读保存影响预览', () => {
  beforeEach(() => { vi.useFakeTimers(); request.mockReset() })
  afterEach(() => { vi.useRealTimers() })

  it('仅比对可提交的直接修改，短时间输入合并，并按现有表单去掉首尾空白', async () => {
    request.mockResolvedValue(impact)
    const wrapper = mount(RevisionImpactPreview, { props: { ...props, draft: props.original } })
    await vi.advanceTimersByTimeAsync(500)
    expect(request).not.toHaveBeenCalled()
    await wrapper.setProps({ draft: '容量 7' })
    await vi.advanceTimersByTimeAsync(100)
    await wrapper.setProps({ draft: '  容量 750 mL  ' })
    await vi.advanceTimersByTimeAsync(400)
    expect(request).toHaveBeenCalledTimes(1)
    expect(request).toHaveBeenCalledWith('one', 'listing', props.original, props.draft, expect.any(AbortSignal))
    expect(wrapper.get('del').text()).toBe('500 mL')
    expect(wrapper.get('ins').text()).toBe('750 mL')
    expect(wrapper.text()).toContain('与提交资料（500 mL）不一致')
    expect(wrapper.text()).toContain('产品分析、市场洞察')
    expect(wrapper.text()).toContain('合规检测')
    expect(wrapper.text()).toContain('重新核验前三步')
    expect(wrapper.emitted()).toEqual({})
    await wrapper.setProps({ draft: '' })
    expect(wrapper.find('section').exists()).toBe(false)
    wrapper.unmount()
  })

  it('新草稿、切任务与卸载均取消旧请求，不显示迟到的结果', async () => {
    let resolveFirst!: (value: RevisionImpact) => void
    request.mockImplementationOnce(() => new Promise((resolve) => { resolveFirst = resolve }))
    request.mockResolvedValueOnce({ ...impact, kind: 'uncertain', changes: [], reason: '含义待人工确认。' })
    const wrapper = mount(RevisionImpactPreview, { props })
    await vi.advanceTimersByTimeAsync(400)
    await wrapper.setProps({ taskId: 'two', draft: '防水' })
    expect(request.mock.calls[0][4].aborted).toBe(true)
    await vi.advanceTimersByTimeAsync(400)
    resolveFirst(impact)
    await nextTick()
    expect(wrapper.text()).toContain('含义待人工确认')
    expect(wrapper.text()).not.toContain('750 mL')
    wrapper.unmount()
    expect(request.mock.calls[1][4].aborted).toBe(true)
  })

  it('预览失败不误报为安全，重试仅重新比对，版本冲突提示先保存草稿副本', async () => {
    request.mockRejectedValueOnce(new Error('offline'))
      .mockRejectedValueOnce(new ApiError('REVISION_CONFLICT', 'old', {}, 409))
    const wrapper = mount(RevisionImpactPreview, { props })
    await vi.advanceTimersByTimeAsync(400)
    expect(wrapper.text()).toContain('保存后仍需重新核验')
    expect(wrapper.get('button').attributes('type')).toBe('button')
    await wrapper.get('button').trigger('click')
    await vi.advanceTimersByTimeAsync(400)
    expect(request).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('请先复制草稿')
    expect(wrapper.emitted('conflict')).toHaveLength(1)
    expect(wrapper.find('button').exists()).toBe(false)
    wrapper.unmount()
  })
})
