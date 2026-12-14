import { computed, watch, type Ref } from 'vue'
import { getProjectFiles } from '@/api/endpoints/projects'
import { useSessionStore } from '@/stores/session'
import { useDashboardResource } from './useDashboardResource'

/** Load a project only when the user opened this tool from an authenticated project. */
export function useToolProject(reportId: Ref<string>, isProject: () => boolean) {
  const session = useSessionStore()
  const key = computed(() => isProject() && reportId.value && session.user?.id
    ? JSON.stringify([session.user.id, reportId.value]) : '')
  const resource = useDashboardResource(signal => key.value
    ? getProjectFiles(reportId.value, signal) : Promise.resolve(null))
  watch(key, resource.load, { immediate: true, flush: 'sync' })
  return { ...resource, key }
}
