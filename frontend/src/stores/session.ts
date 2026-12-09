import { defineStore } from 'pinia'
import { ApiError } from '@/api/client'
import { getAccountSession, loginAccount, logoutAccount, registerAccount, type AccountAI, type AccountSession } from '@/api/endpoints/account'

type SessionState = 'idle' | 'checking' | 'ready' | 'unavailable' | 'error'

function checkedSession(session: AccountSession): AccountSession {
  if (!session?.ai || typeof session.ai.text !== 'boolean'
    || typeof session.ai.vision !== 'boolean' || typeof session.ai.image !== 'boolean'
    || (session.user !== null && (typeof session.user?.id !== 'string' || !session.user.id
      || typeof session.user.username !== 'string' || !session.user.username
      || !['admin', 'user'].includes(session.user.role)))) {
    throw new Error('Invalid account session')
  }
  return session
}

export const useSessionStore = defineStore('session', {
  state: () => ({
    status: 'idle' as SessionState,
    session: null as AccountSession | null,
    busy: false,
    notice: '',
  }),
  getters: {
    user: (state) => state.session?.user ?? null,
    canRegister: (state) => state.session?.registration_enabled === true,
    isAdmin: (state) => state.session?.user?.role === 'admin',
    hasLiveAI: (state) => Boolean(state.session?.user && Object.values(state.session.ai).some(Boolean)),
  },
  actions: {
    updatePersonalAI(owner: string, ai: AccountAI): void {
      if (this.session?.user?.id !== owner || this.session.user.role !== 'user') return
      this.session = checkedSession({ ...this.session, ai })
    },
    async restore(): Promise<void> {
      if (this.status === 'checking' || this.busy) return
      this.status = 'checking'
      try {
        this.session = checkedSession(await getAccountSession())
        this.status = 'ready'
      } catch (cause) {
        this.session = null
        this.status = cause instanceof ApiError && [404, 501].includes(cause.status) ? 'unavailable' : 'error'
      }
    },
    async login(username: string, password: string): Promise<void> {
      await this.establish(loginAccount, username, password)
    },
    async register(username: string, password: string): Promise<void> {
      if (!this.canRegister) return
      await this.establish(registerAccount, username, password)
      if (this.user) this.notice = '注册成功，已登录。'
    },
    async establish(api: typeof loginAccount, username: string, password: string): Promise<void> {
      if (this.busy || this.status !== 'ready' || this.user) return
      this.busy = true
      try {
        const session = checkedSession(await api(username, password))
        if (!session.user) throw new Error('Missing signed-in account')
        this.notice = ''
        this.session = session
      } finally {
        this.busy = false
      }
    },
    async logout(): Promise<void> {
      if (this.busy || !this.user) return
      this.busy = true
      try {
        await logoutAccount()
        this.clearSession()
      } finally {
        this.busy = false
      }
    },
    clearSession(expired = false): void {
      if (!this.user) return
      this.notice = expired ? '会话已过期，请重新登录。' : '已退出登录。'
      this.session = {
        user: null, ai: { text: false, vision: false, image: false },
        ...(this.canRegister ? { registration_enabled: true } : {}),
      }
    },
  },
})
