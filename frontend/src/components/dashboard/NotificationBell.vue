<template>
  <details ref="disclosure" name="workspace-tools" class="notifications" @toggle="toggle" @keydown.esc.stop="close(true)">
    <summary ref="trigger" class="action-icon" :aria-label="unread ? `通知，${unread} 条未读` : '通知'">
      <AppIcon name="bell" /><span v-if="unread" class="unread">{{ unread > 99 ? '99+' : unread }}</span>
    </summary>
    <section class="notification-panel" aria-label="通知">
      <h2>通知</h2>
      <p v-if="loading" role="status">正在读取通知…</p>
      <div v-else-if="!data && error" class="notification-actions">
        <p role="status">暂时无法读取通知。</p>
        <button class="action-button" type="button" @click="load"><AppIcon name="refresh" /> 重试</button>
      </div>
      <p v-else-if="!data?.items?.length">暂无通知。</p>
      <ul v-else>
        <li v-for="item in data.items" :key="item.id">
          <strong>{{ item.title }}</strong><p>{{ item.message }}</p><small>{{ displayTime(item.created_at) }}</small>
          <div class="notification-actions">
            <RouterLink v-if="item.task_id" class="action-button" :to="`/report/${encodeURIComponent(item.task_id)}`" @click="close()">
              <AppIcon name="report" /> 查看报告
            </RouterLink>
            <button v-if="!item.read" class="action-button" type="button" :disabled="Boolean(marking)" @click="mark(item.id)">
              <AppIcon name="check" /> {{ marking === item.id ? '正在标记…' : '标记已读' }}
            </button>
          </div>
        </li>
      </ul>
      <p v-if="markError" class="problem" role="alert">标记失败，请重试。</p>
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
const marking = ref('')
const markError = ref(false)
const update = new AbortController()
const { data, loading, error, load } = useDashboardResource(getNotifications)
const unread = computed(() => data.value?.unread_count ?? 0)
onMounted(load)
onBeforeUnmount(() => update.abort())

function close(refocus = false): void {
  if (disclosure.value) disclosure.value.open = false
  if (refocus) trigger.value?.focus()
}

function toggle(event: Event): void {
  if ((event.currentTarget as HTMLDetailsElement).open && !marking.value && !loading.value) void load()
}

async function mark(id: string): Promise<void> {
  if (marking.value || !data.value) return
  marking.value = id
  markError.value = false
  try {
    const response = await readNotification(id, update.signal)
    if (!update.signal.aborted && data.value) data.value = {
      unread_count: response.unread_count,
      items: data.value.items.map((item) => item.id === id ? { ...item, read: true } : item),
    }
  } catch {
    if (!update.signal.aborted) markError.value = true
  } finally {
    marking.value = ''
  }
}
</script>

<style scoped>
summary { position: relative; display: grid; place-items: center; min-width: var(--h-control); min-height: var(--h-control); border-radius: 50%; color: var(--c-primary); list-style: none; cursor: pointer; }
summary:hover { background: var(--c-selected); }
summary::-webkit-details-marker { display: none; }
.unread { position: absolute; top: 1px; inset-inline-end: 1px; padding: 0 4px; border-radius: 12px; font-size: 10px; line-height: 16px; font-weight: 700; color: var(--c-card); background: var(--c-red); }
.notification-panel { position: absolute; top: calc(100% + 6px); inset-inline-end: max(12px, 2vw); width: min(350px, calc(100vw - 32px)); max-height: min(70vh, 425px); overflow: auto; display: grid; gap: var(--sp-2); padding: var(--sp-3); background: var(--c-card); border: 1px solid var(--c-line); border-radius: var(--r-card); box-shadow: var(--shadow-panel); }
details[open] .notification-panel { transform-origin: top right; animation: panel-arrival var(--motion-enter); }
h2, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); }
ul { padding: 0; list-style: none; }
li { padding: var(--sp-2) 0; border-top: 1px solid var(--c-line); }
small, p { color: var(--c-ink-2); }
.problem { color: var(--c-red); }
.notification-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
summary:focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
