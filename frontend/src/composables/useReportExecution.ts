import { computed, ref, shallowRef, watch, type Ref } from 'vue'
import { ApiError } from '@/api/client'
import { getReportExecution, type ReportExecution } from '@/api/endpoints/reportExecution'
import type { Task } from '@/api/endpoints/tasks'
import { isSerialWorkflow } from '@/data/reportWorkflow'

export function useReportExecution(task: Ref<Task | null>) {
  const result = shallowRef<{ taskId: string; value: ReportExecution }>()
  const error = ref('')
  const loading = ref(false)
  const refresh = ref(0)
  const data = computed(() => result.value?.taskId === task.value?.id ? result.value?.value : undefined)

  watch([
    () => task.value?.id, () => task.value?.stage, () => task.value?.status,
    () => task.value?.compliance_review, () => task.value?.compliance_rows,
    () => task.value?.sections.compliance, refresh,
  ], async ([id], _previous, onCleanup) => {
    result.value = undefined
    error.value = ''
    const track = id && isSerialWorkflow(task.value?.workflow_version)
    loading.value = Boolean(track)
    if (!track) return
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    try {
      const value = await getReportExecution(id, controller.signal)
      if (!controller.signal.aborted) result.value = { taskId: id, value }
    } catch (cause) {
      if (!controller.signal.aborted) error.value = cause instanceof ApiError && [404, 501].includes(cause.status)
        ? '当前服务尚未提供这份报告的执行记录。' : '暂时无法读取执行记录。'
    } finally {
      if (!controller.signal.aborted) loading.value = false
    }
  }, { immediate: true })

  return { data, error, loading, reload: () => { refresh.value++ } }
}

