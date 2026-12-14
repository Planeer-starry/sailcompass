import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AdminPanel from '../AdminPanel.vue'

const { listAdmin, changeAdminMembership, getAdminOverview, getAdminPlans } = vi.hoisted(() => ({
  listAdmin: vi.fn(),
  getAdminOverview: vi.fn(),
  getAdminPlans: vi.fn(),
  changeAdminMembership: vi.fn(),
}))

vi.mock('@/api/endpoints/admin', () => ({ listAdmin, changeAdminMembership, getAdminOverview, getAdminPlans }))

it('说明原因长度的限制，并允许提交符合要求的开通请求', async () => {
  const membership = {
    user_id: 'test-user',
    username: 'judge3',
    account_status: 'active',
    status: 'none',
    expires_at: null,
    version: 0,
  }
  const granted = { ...membership, status: 'active', version: 1 }
  listAdmin
    .mockResolvedValueOnce({ items: [membership], next_cursor: null })
    .mockResolvedValueOnce({ items: [granted], next_cursor: null })
  changeAdminMembership.mockResolvedValue({ membership: granted })
  const wrapper = mount(AdminPanel, { props: { section: 'memberships' }, global: { stubs: { Teleport: true } } })

  try {
    await flushPromises()
    await wrapper.get('button[aria-label="开通 judge3"]').trigger('click')
    const reason = wrapper.get('#admin-reason')
    const hint = wrapper.get('#admin-reason-hint')
    const submit = wrapper.get('.action-form button[type="submit"]')

    expect(hint.text()).toContain('2–300')
    await reason.setValue('答')
    expect(hint.text()).toContain('还差 1 个字')
    expect(submit.attributes()).toHaveProperty('disabled')

    await reason.setValue('测'.repeat(301))
    expect(hint.text()).toContain('请删去 1 个字')
    expect(submit.attributes()).toHaveProperty('disabled')
    expect(changeAdminMembership).not.toHaveBeenCalled()

    await reason.setValue('  答辩  ')
    expect(submit.attributes('disabled')).toBeUndefined()
    await wrapper.get('.action-form').trigger('submit')
    await flushPromises()

    expect(changeAdminMembership).toHaveBeenCalledWith(
      'test-user',
      { action: 'grant', duration_days: 30, reason: '答辩', expected_version: 0 },
      expect.any(AbortSignal),
    )
    expect(wrapper.text()).toContain('生效中')
  } finally {
    wrapper.unmount()
  }
})

it('专业版摘要区分缺失与真实零；刷新连同套餐与统计一起重读', async () => {
  listAdmin.mockResolvedValue({ items: [], next_cursor: null })
  getAdminPlans.mockResolvedValue({ plans: [] })
  getAdminOverview.mockResolvedValueOnce({ active_pro: null }).mockResolvedValueOnce({ active_pro: 0 })
  const wrapper = mount(AdminPanel, { props: { section: 'memberships' }, global: { stubs: { Teleport: true } } })
  try {
    await flushPromises()
    expect(wrapper.get('.membership-summary').text()).toContain('暂不可用')
    expect(wrapper.find('.summary-number').exists()).toBe(false)
    await wrapper.get('.panel-heading button').trigger('click')
    await flushPromises()
    expect(wrapper.get('.summary-number').text()).toBe('0')
  } finally {
    wrapper.unmount()
  }
})
