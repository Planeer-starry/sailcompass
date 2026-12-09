<template>
  <section class="activity bento-card">
    <header v-if="!full">
      <h2><AppIcon name="report" /> 近期运营动态</h2>
      <RouterLink class="action-button" to="/activity">查看全部 <AppIcon name="arrow" /></RouterLink>
    </header>
    <p v-if="loading && !items.length" role="status">正在读取动态…</p>
    <div v-else-if="!items.length && error" class="activity-error">
      <p role="status">暂时无法读取动态。</p>
      <button class="action-button" type="button" @click="load(false)"><AppIcon name="refresh" /> 重试</button>
    </div>
    <GenerationPrompt v-else-if="!items.length" message="生成报告后，这里会显示进度。" action="去生成报告" :to="{ name: 'Workbench' }" />
    <ul v-else>
      <li v-for="item in items" :key="item.id">
        <span class="activity-emblem"><AppIcon :name="item.status === 'done' ? 'report' : 'bars'" /></span>
        <div>
          <RouterLink v-if="item.task_id" class="activity-item-link action-card" :to="`/report/${encodeURIComponent(item.task_id)}`"
            :data-route-report="item.task_id" :data-route-report-title="item.title">
            <span data-route-title-source>{{ item.title }}</span> <AppIcon name="arrow" />
          </RouterLink>
          <strong v-else>{{ item.title }}</strong>
          <span>{{ displayTime(item.created_at) }}</span>
        </div>
        <span class="activity-status" :data-status="item.status">{{ statusLabels[item.status] || '更新' }}</span>
      </li>
    </ul>
    <p v-if="fallback && items.length">当前显示最近报告。</p>
    <p v-if="error && items.length" role="alert">加载更多动态失败，请重试。</p>
    <button v-if="full && cursor" class="action-button" type="button" :disabled="loading" @click="load(true)">
      {{ loading ? '正在加载…' : '加载更多' }} <AppIcon name="chevron" class="more-icon" />
    </button>
  </section>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { getActivity, type Activity } from '@/api/endpoints/dashboard'
import { listTasks } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import GenerationPrompt from '@/components/common/GenerationPrompt.vue'
import { readWithDashboardDeadline } from '@/composables/useDashboardResource'
import { displayTime } from '@/data/dashboard'

const props = defineProps<{ full?: boolean; limit?: number }>()
const items = ref<Activity[]>([])
const cursor = ref<string | null>(null)
const loading = ref(false)
const error = ref(false)
const fallback = ref(false)
const controller = new AbortController()
const statusLabels: Record<Activity['status'], string> = { done: '报告已完成', running: '进行中', failed: '失败', info: '更新' }

async function load(more: boolean): Promise<void> {
  if (loading.value) return
  loading.value = true
  error.value = false
  const limit = props.full ? 20 : (props.limit ?? 4)
  try {
    const response = await readActivity(limit, more)
    if (controller.signal.aborted) return
    const snapshot = more ? [...items.value, ...response.items] : response.items
    items.value = [...new Map(snapshot.map((item) => [item.id, item])).values()]
    cursor.value = response.next_cursor
    fallback.value = response.fallback
  } catch {
    if (!controller.signal.aborted) error.value = true
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}

function readActivity(limit: number, more: boolean) {
  return readWithDashboardDeadline(async (signal) => {
    try {
      const response = await getActivity(limit, more ? cursor.value : null, signal)
      if (!Array.isArray(response?.items)) throw new Error('Invalid activity')
      return { ...response, fallback: false }
    } catch (cause) {
      if (more || signal.aborted) throw cause
      const { tasks } = await listTasks(limit, signal)
      const recent: Activity[] = tasks.map((task) => {
        const date = new Date(task.created < 1e12 ? task.created * 1000 : task.created)
        return {
          id: task.id, task_id: task.id, title: task.info.product || '未命名报告',
          status: task.status === 'done' || task.status === 'failed' ? task.status : 'running',
          created_at: Number.isFinite(date.getTime()) ? date.toISOString() : '',
        }
      })
      return { items: recent, next_cursor: null, fallback: true }
    }
  }, controller.signal)
}

onMounted(() => { void load(false) })
onBeforeUnmount(() => controller.abort())
</script>

<style scoped>
.activity { display: grid; gap: var(--sp-2); min-width: 0; padding: var(--sp-4); --bento-surface: var(--surface-glass); }
header, li { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-2); }
h2, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { display: flex; align-items: center; gap: var(--sp-2); color: var(--c-ink); font-size: var(--fs-section); }
h2 .app-icon { color: var(--c-primary); }
p, li > div span { color: var(--c-ink-2); }
.activity-error { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
ul { display: grid; padding: 0; list-style: none; }
li { padding: var(--sp-2) 0; border-top: 1px solid var(--c-line); }
li div { display: grid; min-width: min(160px,100%); flex: 1; }
.activity-item-link { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-2); min-height: var(--h-control); padding: var(--sp-1) var(--sp-2); border: 1px solid var(--c-line); border-radius: var(--r-control); background-color: var(--c-card); color: var(--c-primary); font-weight: 650; text-decoration: none; }
.activity-item-link span { min-width: 0; overflow-wrap: anywhere; }
.activity-item-link:is(:hover, :active) { background-color: var(--c-selected); }
.activity-item-link:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.activity-emblem { display: grid; place-items: center; flex: none; width: 42px; height: 42px; border: 1px solid #f9fcff; border-radius: var(--r-control); background: linear-gradient(140deg, #e0f1ff, #c6e3ff); color: var(--c-primary); }
.activity-status { border-radius: var(--r-control); padding-inline: var(--sp-2); background: var(--c-bg); color: var(--c-ink-2); }
.activity-status[data-status="done"] { background: var(--c-green-bg); color: var(--c-green); }
.activity-status[data-status="failed"] { background: var(--c-red-bg); color: var(--c-red); }
.activity > .action-button { justify-self: start; }
.more-icon { rotate: 90deg; }
</style>
