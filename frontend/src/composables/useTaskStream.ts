import { getCurrentInstance, onUnmounted, watch, type Ref } from 'vue'
import { ApiError } from '@/api/client'
import { getTask, type Task, type TaskSection } from '@/api/endpoints/tasks'

/** 四段固定顺序：进度展示与段落切换共用这一份。 */
export const SECTION_ORDER: TaskSection[] = ['insight', 'listing', 'compliance', 'quality']

export const SECTION_LABELS: Record<TaskSection, string> = {
  insight: '市场洞察',
  listing: '上架文案',
  compliance: '合规体检',
  quality: '交叉质检',
}

export type SectionState = 'waiting' | 'running' | 'done' | 'failed'

const POLL_INTERVAL_MS = 1500

/**
 * 段落状态推导：失败段 → 当前 stage=生成中 → 已有内容=已完成 → 其余等待。
 * task 为 null（尚未载入）时四段均为等待。
 */
export function deriveSectionStates(task: Task | null): Record<TaskSection, SectionState> {
  const states = {} as Record<TaskSection, SectionState>
  for (const section of SECTION_ORDER) {
    if (!task) {
      states[section] = 'waiting'
    } else if (task.status === 'failed' && task.stage === section) {
      states[section] = 'failed'
    } else if (task.stage === section) {
      states[section] = 'running'
    } else if (task.sections[section] || task.status === 'done') {
      states[section] = 'done'
    } else {
      states[section] = 'waiting'
    }
  }
  return states
}

export interface TaskStreamOptions {
  onUpdate?: (task: Task) => void
}

export interface TaskStream {
  stop: () => void
  restart: () => void
}

/**
 * 任务实时进度：优先 SSE（status/section/done 事件），连接失败降级为 1.5s 轮询 getTask。
 * taskId 变化或组件卸载时关闭连接并中断在途请求；done/failed 后停止。
 */
export function useTaskStream(
  taskId: Ref<string | null>,
  options: TaskStreamOptions = {},
): TaskStream {
  let source: EventSource | null = null
  let timer: ReturnType<typeof setInterval> | null = null
  let controller: AbortController | null = null
  let activeId: string | null = null

  function teardown(): void {
    source?.close()
    source = null
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
    controller?.abort()
    controller = null
    activeId = null
  }

  async function refresh(): Promise<void> {
    const id = activeId
    if (!id) return
    controller?.abort()
    const current = new AbortController()
    controller = current
    let result: { task: Task }
    try {
      result = await getTask(id, current.signal)
    } catch (err) {
      // 任务已不可见时停止；其余网络错误留给 SSE 事件或下一次轮询重试。
      if (err instanceof ApiError && err.status === 404) teardown()
      return
    }
    if (activeId !== id) return
    options.onUpdate?.(result.task)
    if (result.task.status === 'done' || result.task.status === 'failed') teardown()
  }

  function startPolling(): void {
    if (timer !== null) return
    void refresh()
    timer = setInterval(() => {
      void refresh()
    }, POLL_INTERVAL_MS)
  }

  function connect(id: string): void {
    if (typeof EventSource === 'undefined') {
      startPolling()
      return
    }
    try {
      source = new EventSource(`/api/v1/tasks/${encodeURIComponent(id)}/stream`)
    } catch {
      startPolling()
      return
    }
    const onEvent = (): void => {
      void refresh()
    }
    source.addEventListener('status', onEvent)
    source.addEventListener('section', onEvent)
    source.addEventListener('done', onEvent)
    source.onerror = (): void => {
      source?.close()
      source = null
      startPolling()
    }
  }

  function start(): void {
    teardown()
    const id = taskId.value
    if (!id) return
    activeId = id
    connect(id)
  }

  watch(taskId, () => start(), { immediate: true })
  if (getCurrentInstance()) onUnmounted(() => teardown())

  return { stop: () => teardown(), restart: () => start() }
}