<template>
  <details ref="disclosure" name="workspace-tools" class="notifications" @toggle="syncDisclosure" @keydown.esc.stop="close(true)">
    <summary ref="trigger" class="action-icon" :aria-label="unread ? `通知，${unread} 条未读` : '通知'"
      :aria-expanded="open" :aria-controls="shown ? 'notification-panel' : undefined" @click.prevent="toggle">
      <AppIcon name="bell" /><span v-if="unread" class="unread" aria-hidden="true">{{ unread > 99 ? '99+' : unread }}</span>
    </summary>
    <section v-if="shown" id="notification-panel" ref="popover" class="notification-popover" aria-label="通知" :inert="!open">
      <div class="notification-panel">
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
      </div>
    </section>
  </details>
</template>

<script setup lang="ts">
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, routeLocationKey } from 'vue-router'
import { getNotifications, readNotification } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { registerOverlayClose } from '@/composables/globalHotkeys'
import { displayTime } from '@/data/dashboard'

const disclosure = ref<HTMLDetailsElement>()
const trigger = ref<HTMLElement>()
const popover = ref<HTMLElement>()
const open = ref(false)
const shown = ref(false)
const route = inject(routeLocationKey, null)
let morph: Animation | undefined
const marking = ref(false)
const pendingReads = ref(new Set<string>())
const markError = ref(false)
const update = new AbortController()
const { data, loading, error, load } = useDashboardResource(
  (signal) => getNotifications(signal, open.value ? 50 : 8),
  { keepPreviousData: true },
)
const unread = computed(() => {
  if (!data.value) return 0
  const pending = data.value.items.filter(({ id, read }) => !read && pendingReads.value.has(id)).length
  return Math.max(0, data.value.unread_count - pending)
})
onMounted(() => {
  void load()
  window.addEventListener('resize', positionPanel)
  window.addEventListener('scroll', positionPanel, { passive: true })
  document.addEventListener('pointerdown', onOutsidePress, true)
})
const unregisterOverlay = registerOverlayClose(() => {
  if (!open.value) return false
  close(true)
  return true
})
onBeforeUnmount(() => {
  update.abort()
  morph?.cancel()
  unregisterOverlay()
  window.removeEventListener('resize', positionPanel)
  window.removeEventListener('scroll', positionPanel)
  document.removeEventListener('pointerdown', onOutsidePress, true)
})
watch(() => route?.fullPath, () => close())

function resetDisclosure(): void {
  morph?.cancel()
  morph = undefined
  shown.value = false
  open.value = false
  if (disclosure.value) disclosure.value.open = false
}

function syncDisclosure(): void {
  if (!disclosure.value?.open) resetDisclosure()
}

function close(refocus = false): void {
  if (!open.value) return
  open.value = false
  if (refocus || popover.value?.contains(document.activeElement)) trigger.value?.focus({ preventScroll: true })
  if (!animatePanel(false)) resetDisclosure()
}

function onOutsidePress(event: PointerEvent): void {
  if (event.target instanceof Node && !disclosure.value?.contains(event.target)) close()
}

async function toggle(): Promise<void> {
  if (open.value) {
    close(true)
    return
  }
  if (!disclosure.value) return
  disclosure.value.open = true
  open.value = true
  shown.value = true
  await nextTick()
  if (!open.value) return
  positionPanel()
  animatePanel(true)
  void refresh()
}

const inset = 12
const gap = 10

function positionPanel(): void {
  const node = popover.value
  const button = trigger.value
  if (!node || !button) return
  const bounds = button.getBoundingClientRect()
  const width = node.offsetWidth
  const viewportWidth = document.documentElement.clientWidth
  const left = Math.max(inset, Math.min(bounds.right - width, viewportWidth - inset - width))
  node.style.left = `${left - bounds.left}px`
  node.style.setProperty('--notice-point', `${bounds.left + bounds.width / 2 - left}px`)
  node.style.setProperty('--notice-room', `${Math.max(0, window.innerHeight - bounds.bottom - gap - inset)}px`)
}

function animatePanel(expanding: boolean): Animation | undefined {
  const node = popover.value
  const button = trigger.value
  if (!node?.animate || !button || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const { offsetWidth: width, offsetHeight: height } = node
  if (!width || !height) return
  const style = getComputedStyle(node)
  const current = morph && { transform: style.transform, opacity: style.opacity, clipPath: style.clipPath }
  morph?.cancel()
  const diameter = Math.min(button.offsetWidth, button.offsetHeight) * .72
  const x = button.offsetWidth / 2 - node.offsetLeft - diameter / 2
  const y = button.offsetHeight / 2 - node.offsetTop - diameter / 2
  const circle = { opacity: .2, transform: `translate(${x}px, ${y}px) scale(${diameter / width}, ${diameter / height})`, clipPath: 'inset(0 round 50%)' }
  const surface = { opacity: 1, transform: 'none', clipPath: 'inset(-14px round 18px)' }
  const animation = node.animate(expanding ? [current || circle, surface] : [current || surface, circle], {
    duration: expanding ? 360 : 210,
    easing: expanding ? 'cubic-bezier(.16, 1, .3, 1)' : 'cubic-bezier(.48, .04, .66, .26)',
    fill: 'both',
  })
  morph = animation
  animation.onfinish = () => {
    if (morph !== animation) return
    if (expanding) {
      animation.cancel()
      morph = undefined
    } else resetDisclosure()
  }
  return animation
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
.notifications { position: relative; flex: none; }
summary { position: relative; display: grid; place-items: center; min-width: var(--h-control); min-height: var(--h-control); border-radius: 50%; color: var(--c-primary); list-style: none; cursor: pointer; }
summary:hover, summary[aria-expanded="true"] { background: var(--c-selected); }
summary::-webkit-details-marker { display: none; }
.unread { position: absolute; top: 1px; inset-inline-end: 1px; padding: 0 4px; border-radius: 12px; font-size: 10px; line-height: 16px; font-weight: 700; color: var(--c-card); background: var(--c-red); }
.notification-popover { position: absolute; z-index: 2; top: calc(100% + 10px); width: min(350px, calc(100vw - 40px)); transform-origin: top left; }
.notification-popover::before { content: ''; position: absolute; z-index: 1; top: -5px; left: calc(var(--notice-point, 50%) - 5px); width: 10px; height: 10px; rotate: 45deg; border: solid var(--c-line); border-width: 1px 0 0 1px; background: var(--c-card); pointer-events: none; }
.notification-panel { max-height: min(425px, var(--notice-room, 65dvh)); overflow: auto; overscroll-behavior: contain; display: grid; gap: var(--sp-2); padding: var(--sp-3); background: var(--c-card); border: 1px solid var(--c-line); border-radius: var(--r-card); box-shadow: var(--shadow-panel); }
h2, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); }
ul { padding: 0; list-style: none; }
li { padding: var(--sp-2) 0; border-top: 1px solid var(--c-line); }
small, p { color: var(--c-ink-2); }
.problem { color: var(--c-red); }
.notification-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
summary:focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
