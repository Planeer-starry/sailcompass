import { getCurrentInstance, onUnmounted, watch, type Ref } from 'vue'
import { ApiError, get } from '@/api/client'
import { readSse } from '@/api/sse'
import { getTask, type Task, type TaskSection } from '@/api/endpoints/tasks'
import { isSerialWorkflow, reportSection, reportStages } from '@/data/reportWorkflow'

export type SectionState = 'waiting' | 'running' | 'done' | 'failed'

const POLL_INTERVAL_MS = 1500

/**
 * 段落状态推导：失败段 → 当前 stage=生成中 → 已有内容=已完成 → 其余等待。
 * task 为 null（尚未载入）时四段均为等待。
 */
export function deriveSectionStates(task: Task | null): Partial<Record<TaskSection, SectionState>> {
  const states: Partial<Record<TaskSection, SectionState>> = {}
  const stages = reportStages(task?.workflow_version)
  const activeIndex = stages.findIndex((stage) => stage === task?.stage)
  const serial = isSerialWorkflow(task?.workflow_version)
  for (const [index, section] of stages.entries()) {
    if (!task) {
      states[section] = 'waiting'
    } else if (task.status === 'failed' && task.stage === section) {
      states[section] = 'failed'
    } else if (task.status !== 'done' && task.stage === section) {
      states[section] = 'running'
    } else if (serial && task.status !== 'done' && activeIndex >= 0 && index > activeIndex) {
      states[section] = 'waiting'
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
  onPreview?: (section: TaskSection, offset: number, text: string) => void
  onFallback?: () => void
  onConnected?: () => void
}

export interface TaskStream {
  stop: () => void
  restart: () => void
}

/**
 * 任务实时进度：优先 SSE，连接中断后降级为 1.5s 轮询 getTask。
 * taskId 变化或组件卸载时关闭连接并中断在途请求；done/failed 后停止。
 */
export function useTaskStream(
  taskId: Ref<string | null>,
  options: TaskStreamOptions = {},
): TaskStream {
  let connection: AbortController | null = null
  let timer: ReturnType<typeof setInterval> | null = null
  let controller: AbortController | null = null
  let activeId: string | null = null
  let reconnect: ReturnType<typeof setTimeout> | undefined

  function teardown(): void {
    clearTimeout(reconnect)
    connection?.abort()
    connection = null
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
    controller?.abort()
    controller = null
    activeId = null
  }

  async function refresh(force = false): Promise<void> {
    const id = activeId
    if (!id || (controller && !force)) return
    controller?.abort()
    const current = new AbortController()
    controller = current
    let result: { task: Task }
    try {
      result = await getTask(id, current.signal)
    } catch (err) {
      // 任务已不可见时停止；其余网络错误留给 SSE 事件或下一次轮询重试。
      if (controller === current && err instanceof ApiError && [401, 403, 404].includes(err.status)) teardown()
      return
    } finally {
      if (controller === current) controller = null
    }
    if (activeId !== id || current.signal.aborted) return
    options.onUpdate?.(result.task)
    if (result.task.status === 'done' || result.task.status === 'failed') teardown()
  }

  function startPolling(): void {
    if (timer !== null || !activeId) return
    void refresh(true)
    timer = setInterval(() => {
      void refresh()
    }, POLL_INTERVAL_MS)
  }

  async function connect(id: string, attempt = 0): Promise<void> {
    const current = new AbortController()
    connection = current
    let terminal = false
    try {
      const body = await get<ReadableStream<Uint8Array>>(`/api/v1/tasks/${encodeURIComponent(id)}/stream`, {
        signal: current.signal, headers: { Accept: 'text/event-stream' },
      })
      if (connection !== current) return
      await readSse(body, (type, data) => {
        if (connection !== current) return false
        if (type === 'done') {
          terminal = true
          return false
        }
        if (type === 'status') {
          options.onConnected?.()
          if (timer !== null) clearInterval(timer)
          timer = null
        }
        if (type === 'status' || type === 'section') void refresh(true)
        if (type === 'section_delta' && data && typeof data === 'object') {
          const { section, offset, text } = data as Record<string, unknown>
          const key = reportSection(section)
          if (key && typeof offset === 'number'
            && Number.isSafeInteger(offset) && offset >= 0 && typeof text === 'string') {
            options.onPreview?.(key, offset, text)
          }
        }
      }, { numbered: true })
    } catch (err) {
      if (connection === current && err instanceof ApiError && [401, 403, 404].includes(err.status)) teardown()
      // A missing or interrupted stream still allows the task snapshot to be polled.
    } finally {
      if (connection === current) {
        connection = null
        if (!terminal) options.onFallback?.()
        startPolling()
        if (!terminal && attempt < 3 && activeId === id) {
          reconnect = setTimeout(() => {
            if (activeId === id && !connection) void connect(id, attempt + 1)
          }, 1000 * 2 ** attempt)
        }
      }
    }
  }

  function start(): void {
    teardown()
    const id = taskId.value
    if (!id) return
    activeId = id
    void connect(id)
  }

  watch(taskId, () => start(), { immediate: true })
  if (getCurrentInstance()) onUnmounted(() => teardown())

  return { stop: () => teardown(), restart: () => start() }
}
