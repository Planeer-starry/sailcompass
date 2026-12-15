import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import ProjectPlanner from '../ProjectPlanner.vue'
import { get, post } from '@/api/client'

vi.mock('@/api/client', () => ({ get: vi.fn(), post: vi.fn(), ApiError: class extends Error {} }))
const props = { projectId: 'a', intent: '生成完整报告', open: true, disabled: false }
const ready = {
  project_id: 'a', plan_id: 'plan', intent: props.intent, mode: 'report', status: 'ready',
  steps: [{ tool: 'compliance', label: '独立审查' }], missing: [], confirmation: 'proof',
  results: [{ tool: 'product', text: '保温杯 · 德国' }],
}
const mountPanel = () => mount(ProjectPlanner, { props, global: { stubs: { RouterLink: true } } })

afterEach(() => { vi.clearAllMocks(); vi.useRealTimers() })

it('只预览不执行，输入变化后需要再次预览', async () => {
  vi.mocked(post).mockResolvedValueOnce(ready)
  const panel = mountPanel()
  panel.vm.preview()
  await flushPromises()
  expect(post).toHaveBeenCalledTimes(1)
  expect(panel.text()).toContain('保温杯 · 德国')
  expect(panel.text()).toContain('独立审查')
  await panel.setProps({ intent: '查看市场' })
  expect(panel.find('button').exists()).toBe(false)
  panel.unmount()
})

it('确认只发送签名，按服务端进度轮询到结束，不执行返回的 HTML', async () => {
  vi.useFakeTimers()
  vi.mocked(post).mockResolvedValueOnce(ready).mockResolvedValueOnce({ ...ready, status: 'running', progress: 2 })
  vi.mocked(get).mockResolvedValueOnce({ ...ready, status: 'done', results: [{ tool: 'x', text: '<img src=x>' }] })
  const panel = mountPanel()
  panel.vm.preview()
  await flushPromises()
  await panel.get('button').trigger('click')
  await flushPromises()
  expect(post).toHaveBeenLastCalledWith('/api/v1/planner/plan/execute', { confirmation: 'proof' }, expect.anything())
  expect(panel.text()).toContain('2 / 4')
  await vi.advanceTimersByTimeAsync(6000)
  expect(get).toHaveBeenCalledTimes(1)
  expect(panel.text()).toContain('<img src=x>')
  expect(panel.find('img').exists()).toBe(false)
  panel.unmount()
})

it('执行响应丢失后只允许查状态，不重复提交', async () => {
  vi.mocked(post).mockResolvedValueOnce(ready).mockRejectedValueOnce(new Error('network'))
  vi.mocked(get).mockResolvedValueOnce({ ...ready, status: 'failed', error: '任务超时' })
  const panel = mountPanel()
  panel.vm.preview()
  await flushPromises()
  await panel.get('button').trigger('click')
  await flushPromises()
  expect(panel.get('button').text()).toContain('同步')
  await panel.get('button').trigger('click')
  await flushPromises()
  expect(panel.text()).toContain('任务超时')
  expect(post).toHaveBeenCalledTimes(2)
  panel.unmount()
})
