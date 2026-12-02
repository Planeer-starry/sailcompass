import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { getAccountSession, loginAccount, logoutAccount, type AccountSession } from '@/api/endpoints/account'
import { useSessionStore } from '@/stores/session'

vi.mock('@/api/endpoints/account', () => ({
  getAccountSession: vi.fn(), loginAccount: vi.fn(), logoutAccount: vi.fn(),
}))

const admin: AccountSession = {
  user: { id: 'fixture-1', username: 'admin', role: 'admin' },
  ai: { text: true, vision: false, image: false },
}
const guest: AccountSession = { user: null, ai: { text: false, vision: false, image: false } }

beforeEach(() => vi.resetAllMocks())

describe('账号会话', () => {
  it('按账号本身的配置显示模型能力，退出或失效后清除身份', async () => {
    const state = useSessionStore(createPinia())
    vi.mocked(getAccountSession).mockResolvedValue(guest)
    vi.mocked(loginAccount).mockResolvedValue({
      ...guest, user: { id: 'user-01', username: 'member', role: 'user' },
    })
    await state.restore()
    await state.login('member', 'fixture')
    expect(state.hasLiveAI).toBe(false)
    state.updatePersonalAI('other-user', admin.ai)
    expect(state.hasLiveAI).toBe(false)
    state.updatePersonalAI('user-01', admin.ai)
    expect(state.hasLiveAI).toBe(true)
    state.clearSession(true)
    expect(state.user).toBeNull()
    expect(state.notice).toContain('会话已过期')
    vi.mocked(loginAccount).mockResolvedValue(admin)
    await state.login('admin', 'fixture')
    expect(state.hasLiveAI).toBe(true)
    expect(state.notice).toBe('')
    await state.logout()
    expect(logoutAccount).toHaveBeenCalledOnce()
    expect(state.user).toBeNull()
  })

  it('区分旧服务和网络故障，避免将故障当作旧版设置', async () => {
    const state = useSessionStore(createPinia())
    vi.mocked(getAccountSession)
      .mockRejectedValueOnce(new ApiError('NETWORK_ERROR', '断开', undefined, 0))
      .mockRejectedValueOnce(new ApiError('HTTP_404', '不存在', undefined, 404))
    await state.restore()
    expect(state.status).toBe('error')
    await state.restore()
    expect(state.status).toBe('unavailable')
  })
})
