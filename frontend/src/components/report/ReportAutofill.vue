<template>
  <div v-if="available || message || importing" class="report-autofill" @keydown.esc="onEscape">
    <div v-if="available" class="autofill-actions">
      <button ref="trigger" type="button" class="action-button autofill-trigger"
        :aria-expanded="open" :aria-controls="open ? panelId : undefined"
        :aria-disabled="disabled || importing || undefined" @click="toggle">
        <AppIcon name="report" /> 从报告一键填写 <AppIcon name="chevron" class="autofill-chevron" />
      </button>
      <button v-if="preferredId" type="button" class="action-button"
        :disabled="disabled || importing" @click="importReport(preferredId)">带入来源报告</button>
    </div>
    <p v-if="importing" class="autofill-feedback" role="status">正在读取报告资料…</p>
    <p v-else-if="message" ref="feedback" class="autofill-feedback" role="status" tabindex="-1">
      {{ message }}
      <RouterLink v-if="source" :to="{ name: 'Report', params: { taskId: source.id } }">
        查看已填资料的来源{{ source.demo ? '（演示）' : '' }}
      </RouterLink>
    </p>

    <Transition name="autofill-panel">
      <section v-if="open && available" :id="panelId" class="autofill-panel bento-inset" :aria-labelledby="headingId">
        <header>
          <div>
            <h3 :id="headingId" ref="heading" tabindex="-1">选择已完成的出海报告</h3>
            <p>点击一份报告，即可补齐可用的空白资料。</p>
          </div>
          <button type="button" class="action-button close-picker" aria-label="关闭报告选择" @click="close">
            <AppIcon name="close" />
          </button>
        </header>
        <p v-if="loading" role="status">正在查找报告…</p>
        <div v-else-if="listError" class="autofill-actions" role="status">
          <span>暂时无法读取报告。</span>
          <button type="button" class="action-button" @click="load">重试</button>
        </div>
        <div v-else-if="!reports.length" class="autofill-actions">
          <span>近期暂无已完成的报告。</span>
          <RouterLink :to="{ name: 'Workbench' }" class="action-button">去生成报告 <AppIcon name="arrow" /></RouterLink>
        </div>
        <template v-else>
          <input v-if="reports.length > 6" v-model="query" type="search" class="field-control"
            aria-label="搜索报告" placeholder="搜索商品、市场或平台" />
          <p v-if="!visibleReports.length" role="status">没有符合搜索条件的报告。</p>
          <ul v-else class="autofill-reports">
            <li v-for="report in visibleReports" :key="report.id">
              <button type="button" class="report-option action-card bento-inset" :disabled="disabled || importing"
                @click="importReport(report.id)">
                <span>
                  <strong>{{ report.info.product }}</strong>
                  <small>{{ reportDetails(report) }}</small>
                </span>
                <AppIcon name="arrow" />
              </button>
            </li>
          </ul>
        </template>
      </section>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, useId, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getTask, listTasks, type Task, type TaskLite } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import type { ReportFillResult } from '@/data/reportAutofill'

const props = withDefaults(defineProps<{
  available?: boolean
  disabled?: boolean
  preferredId?: string
  apply: (task: Task) => ReportFillResult
}>(), { available: true })

const id = useId()
const panelId = id + '-report-picker'
const headingId = id + '-report-heading'
const trigger = ref<HTMLButtonElement>()
const heading = ref<HTMLElement>()
const feedback = ref<HTMLElement>()
const open = ref(false)
const loading = ref(false)
const listError = ref(false)
const reports = shallowRef<TaskLite[]>([])
const query = ref('')
const visibleReports = computed(() => {
  const term = query.value.trim().toLowerCase()
  if (!term) return reports.value
  return reports.value.filter(({ info }) => [info.product, info.market, info.platform]
    .some((value) => value?.toLowerCase().includes(term)))
})
const importing = ref(false)
const message = ref('')
const source = shallowRef<Pick<Task, 'id' | 'demo'>>()
const dateFormat = new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })
let listRequest: AbortController | undefined
let importRequest: AbortController | undefined

function reportDetails(report: TaskLite): string {
  const date = new Date(report.created < 1e12 ? report.created * 1000 : report.created)
  const created = Number.isFinite(date.getTime()) ? dateFormat.format(date) : ''
  return [report.info.market, report.info.platform, created, report.demo && '演示报告'].filter(Boolean).join(' · ')
}

async function load(): Promise<void> {
  listRequest?.abort()
  const request = new AbortController()
  listRequest = request
  loading.value = true
  listError.value = false
  try {
    const { tasks } = await listTasks(100, request.signal)
    if (!request.signal.aborted) reports.value = tasks.filter((task) => task.status === 'done' && task.info?.product?.trim())
  } catch {
    if (!request.signal.aborted) listError.value = true
  } finally {
    if (listRequest === request) loading.value = false
  }
}

function close(): void {
  open.value = false
  listRequest?.abort()
  trigger.value?.focus({ preventScroll: true })
}

function onEscape(event: KeyboardEvent): void {
  if (!open.value) return
  event.stopPropagation()
  close()
}

function toggle(): void {
  if (props.disabled || importing.value) return
  if (open.value) {
    close()
    return
  }
  query.value = ''
  open.value = true
  void load()
  void nextTick(() => heading.value?.focus({ preventScroll: true }))
}

async function importReport(reportId: string): Promise<void> {
  if (props.disabled || importing.value || !props.available) return
  close()
  const request = new AbortController()
  importRequest = request
  importing.value = true
  try {
    const { task } = await getTask(reportId, request.signal)
    if (request.signal.aborted) return
    if (task.id !== reportId || task.status !== 'done' || !task.info?.product?.trim()) {
      message.value = '这份报告暂不可用，请另选一份已完成的报告。'
      return
    }
    if (props.disabled) {
      message.value = '当前表单正在处理，请完成后再导入。'
      return
    }
    const applied = props.apply(task)
    if (applied === 'different-product') {
      message.value = '报告中的商品与当前商品不同，请选择对应的报告。'
    } else if (!applied) {
      message.value = '这份报告没有可补入的空白资料。'
    } else {
      source.value = { id: task.id, demo: Boolean(task.demo) }
      message.value = '已补齐空白资料，请核对后继续。'
      const restoreFocus = document.activeElement === trigger.value
      if (restoreFocus) void nextTick(() => { if (!props.available) feedback.value?.focus({ preventScroll: true }) })
    }
  } catch {
    if (!request.signal.aborted) message.value = '暂时无法读取这份报告，请重试。'
  } finally {
    if (importRequest === request) importing.value = false
  }
}

watch(() => props.available, (available) => {
  if (!available && open.value) close()
})
watch(() => props.preferredId, () => {
  importRequest?.abort()
  importRequest = undefined
  importing.value = false
})
onBeforeUnmount(() => {
  listRequest?.abort()
  importRequest?.abort()
})
</script>

<style scoped>
.report-autofill { min-width: 0; display: grid; gap: var(--sp-2); }
.autofill-actions { display: flex; align-items: center; gap: var(--sp-2); flex-wrap: wrap; }
.autofill-trigger[aria-expanded="true"] { background: var(--c-selected); }
.autofill-trigger[aria-expanded="true"] .autofill-chevron { transform: rotate(90deg); }
.autofill-panel {
  --bento-surface: var(--bento-tint);
  display: grid;
  gap: var(--sp-2);
  padding: var(--sp-3);
  transform-origin: top center;
}
.autofill-panel header { display: flex; align-items: start; justify-content: space-between; gap: var(--sp-2); }
.autofill-panel :is(p, h3), .autofill-feedback { margin: 0; overflow-wrap: anywhere; }
.autofill-panel h3 { font-size: var(--fs-body); }
.autofill-panel p, .autofill-feedback, .report-option small { color: var(--c-ink-2); }
.autofill-feedback a { color: var(--c-primary); margin-inline-start: var(--sp-1); }
.close-picker { padding-inline: 0; width: var(--h-control); flex-shrink: 0; justify-content: center; }
.autofill-reports { display: grid; gap: var(--sp-1); list-style: none; margin: 0; padding: 3px; max-height: 256px; overflow: auto; }
.report-option {
  width: 100%;
  min-height: var(--h-control);
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--sp-2);
  padding: var(--sp-2) var(--sp-3);
  color: var(--c-ink);
  font: inherit;
  text-align: start;
  cursor: pointer;
}
.report-option span { display: grid; overflow-wrap: anywhere; }
.report-option .app-icon { color: var(--c-primary); }
.report-option:hover:not(:disabled) { background: var(--c-selected); }
.report-option:focus-visible { outline: 2px solid var(--c-primary); outline-offset: -2px; }
@media (prefers-reduced-motion: no-preference) {
  .autofill-chevron { transition: transform var(--motion-fast); }
  .autofill-panel-enter-active, .autofill-panel-leave-active { transition: opacity var(--motion-fast), transform var(--motion-fast); }
  .autofill-panel-enter-from, .autofill-panel-leave-to { opacity: 0; transform: translateY(-4px) scale(.99); }
  .autofill-panel-leave-active { pointer-events: none; }
}
</style>
