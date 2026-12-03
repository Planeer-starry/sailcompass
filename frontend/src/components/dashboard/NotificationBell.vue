<template>
  <details ref="disclosure" name="workspace-tools" class="notifications" @toggle="toggle" @keydown.esc.stop="close(true)">
    <summary ref="trigger" class="action-icon" :aria-label="unread ? `通知，${unread} 条未读` : '通知'">
      <AppIcon name="bell" /><span v-if="unread" class="unread">{{ unread > 99 ? '99+' : unread }}</span>
    </summary>
    <section ref="panel" class="notification-panel" aria-label="通知">
      <h2>通知</h2>
      <p v-if="loading && !data" role="status">正在读取通知…</p>
      <div v-if="error" class="notification-actions">
        <p role="status">暂时无法读取通知。</p>
        <button class="action-button" type="button" :disabled="marking" @click="refresh"><AppIcon name="refresh" /> 重试</button>
      </div>
      <p v-if="!loading && !error && !data?.items.length">暂无通知。</p>
      <ul v-if="data?.items.length">
        <li v-for="item in data.items" :key="item.id">
          <strong>{{ item.title }}</strong><p>{{ item.message }}</p><small>{{ displayTime(item.created_at) }}</small>
          <div v-if="item.task_id" class="notification-actions">
            <RouterLink class="action-button" :to="`/report/${encodeURIComponent(item.task_id)}`" @click="close()">
              <AppIcon name="report" /> 查看报告
            </RouterLink>
          </div>
        </li>
      </ul>
      <div v-if="markError" class="notification-actions">
        <p class="problem" role="alert">部分通知未能标为已读。</p>
        <button class="action-button" type="button" :disabled="marking || loading" @click="markVisible">重试</button>
      </div>
    </section>
  </details>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { getNotifications, readNotification } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { displayTime } from '@/data/dashboard'

const disclosure = ref<HTMLDetailsElement>()
const trigger = ref<HTMLElement>()
const panel = ref<HTMLElement>()
let morph: Animation | undefined
const marking = ref(false)
const pendingReads = ref(new Set<string>())
const markError = ref(false)
const update = new AbortController()
const { data, loading, error, load } = useDashboardResource(
  (signal) => getNotifications(signal, disclosure.value?.open ? 50 : 8),
  { keepPreviousData: true },
)
const unread = computed(() => {
  if (!data.value) return 0
  const pending = data.value.items.filter(({ id, read }) => !read && pendingReads.value.has(id)).length
  return Math.max(0, data.value.unread_count - pending)
})
onMounted(load)
onBeforeUnmount(() => {
  update.abort()
  morph?.cancel()
})

function close(refocus = false): void {
  if (disclosure.value) disclosure.value.open = false
  if (refocus) trigger.value?.focus()
}

function toggle(event: Event): void {
  morph?.cancel()
  if (!(event.currentTarget as HTMLDetailsElement).open) return
  animatePanel()
  void refresh()
}

function animatePanel(): void {
  const node = panel.value
  const button = trigger.value
  if (!node?.animate || !button || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const bounds = node.getBoundingClientRect()
  const origin = button.getBoundingClientRect()
  if (!bounds.width || !bounds.height) return
  const diameter = 24
  const x = origin.left + origin.width / 2 - bounds.left - diameter / 2
  const y = origin.top + origin.height / 2 - bounds.top - diameter / 2
  morph = node.animate(
    [
      { opacity: 0, transform: `translate(${x}px, ${y}px) scale(${diameter / bounds.width}, ${diameter / bounds.height})`, borderRadius: '50%' },
      { opacity: 1, transform: 'none', borderRadius: getComputedStyle(node).borderRadius },
    ],
    { duration: 300, easing: 'cubic-bezier(.16, 1, .3, 1)' },
  )
}

async function refresh(): Promise<void> {
  if (marking.value) return
  await load()
  if (!loading.value) await markVisible()
}

async function markVisible(): Promise<void> {
  if (marking.value || !data.value || update.signal.aborted) return
  const ids = [...new Set(data.value.items.filter(({ read }) => !read).map(({ id }) => id))]
  markError.value = false
  if (!ids.length) return
  marking.value = true
  pendingReads.value = new Set(ids)
  try {
    for (const id of ids) {
      try {
        const { unread_count } = await readNotification(id, update.signal)
        if (update.signal.aborted) return
        data.value = {
          unread_count,
          items: data.value.items.map((item) => item.id === id ? { ...item, read: true } : item),
        }
      } catch {
        if (update.signal.aborted) return
        markError.value = true
      } finally {
        pendingReads.value.delete(id)
      }
    }
  } finally {
    pendingReads.value.clear()
    marking.value = false
  }
}
</script>

<style scoped>
summary { position: relative; display: grid; place-items: center; min-width: var(--h-control); min-height: var(--h-control); border-radius: 50%; color: var(--c-primary); list-style: none; cursor: pointer; }
summary:hover { background: var(--c-selected); }
summary::-webkit-details-marker { display: none; }
.unread { position: absolute; top: 1px; inset-inline-end: 1px; padding: 0 4px; border-radius: 12px; font-size: 10px; line-height: 16px; font-weight: 700; color: var(--c-card); background: var(--c-red); }
.notification-panel { position: absolute; top: calc(100% + 6px); inset-inline-end: max(12px, 2vw); width: min(350px, calc(100vw - 32px)); max-height: min(70vh, 425px); overflow: auto; display: grid; gap: var(--sp-2); padding: var(--sp-3); background: var(--c-card); border: 1px solid var(--c-line); border-radius: var(--r-card); box-shadow: var(--shadow-panel); }
.notification-panel { transform-origin: top left; }
h2, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); }
ul { padding: 0; list-style: none; }
li { padding: var(--sp-2) 0; border-top: 1px solid var(--c-line); }
small, p { color: var(--c-ink-2); }
.problem { color: var(--c-red); }
.notification-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
summary:focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
