import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AdminPanel from '../AdminPanel.vue'

const { listAdmin, changeAdminMembership } = vi.hoisted(() => ({
  listAdmin: vi.fn(),
  changeAdminMembership: vi.fn(),
}))

vi.mock('@/api/endpoints/admin', () => ({ listAdmin, changeAdminMembership }))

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

    expect(hint.text()).toContain('5–300')
    await reason.setValue('答辩')
    expect(hint.text()).toContain('还差 3 个字')
    expect(submit.attributes()).toHaveProperty('disabled')

    await reason.setValue('测'.repeat(301))
    expect(hint.text()).toContain('请删去 1 个字')
    expect(submit.attributes()).toHaveProperty('disabled')
    expect(changeAdminMembership).not.toHaveBeenCalled()

    await reason.setValue('  决赛答辩临时开通  ')
    expect(submit.attributes('disabled')).toBeUndefined()
    await wrapper.get('.action-form').trigger('submit')
    await flushPromises()

    expect(changeAdminMembership).toHaveBeenCalledWith(
      'test-user',
      { action: 'grant', duration_days: 30, reason: '决赛答辩临时开通', expected_version: 0 },
      expect.any(AbortSignal),
    )
    expect(wrapper.text()).toContain('生效中')
  } finally {
    wrapper.unmount()
  }
})
