import { computed } from 'vue'
import { useSessionStore } from '@/stores/session'

export function useReportDraftScope() {
  const session = useSessionStore()
  const checking = computed(() => session.status === 'idle' || session.status === 'checking')
  return {
    scope: computed(() => {
      if (checking.value) return null
      return session.user ? `user:${encodeURIComponent(session.user.id)}` : 'guest'
    }),
    checking,
  }
}
