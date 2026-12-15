<template>
  <div ref="dockArea" class="assistant-area" :class="{ 'assistant-area--workspace': workspace }">
    <div
      ref="dock"
      class="assistant-dock"
      :style="dockStyle"
      :data-dragging="dragging || undefined"
      :data-shortcuts-below="shortcutsBelow || undefined"
      :data-dock-side="dockSide"
      @pointerenter="onDockEnter"
      @pointerleave="onDockLeave"
      @focusout="onDockFocusOut"
    >
      <button
        v-show="!isOpen"
        ref="shortcutsButton"
        type="button"
        class="shortcuts-toggle"
        aria-label="快捷入口"
        :aria-expanded="showShortcuts"
        aria-controls="compass-shortcuts"
        @click="toggleShortcuts"
      >
        <AppIcon name="more" />
      </button>

      <Transition name="shortcuts">
        <nav
          v-show="showShortcuts"
          id="compass-shortcuts"
          ref="shortcutsNav"
          class="assistant-shortcuts"
          aria-label="小罗盘快捷入口"
          :inert="!showShortcuts"
          :style="shortcutRoom ? { '--shortcut-room': shortcutRoom + 'px' } : undefined"
        >
          <ul>
            <li v-for="link in shortcuts" :key="link.to">
              <button type="button" class="shortcut-link" aria-haspopup="dialog" @click="openPanel(link.to)">
                <span>{{ link.label }}</span>
                <span class="shortcut-icon"><AppIcon :name="link.icon" /></span>
              </button>
            </li>
            <li>
              <RouterLink class="shortcut-link" to="/translate" @click="dismissShortcuts">
                <span>多语翻译</span><span class="shortcut-icon"><AppIcon :name="workspaceIcons.translate" /></span>
              </RouterLink>
            </li>
            <li>
              <ProductSuggestion @close="shortcutsButton?.focus()">
                <template #trigger="{ show }">
                  <button type="button" class="shortcut-link" aria-haspopup="dialog" @click="dismissShortcuts(); show()">
                    <span>提建议</span><span class="shortcut-icon"><AppIcon name="chat" /></span>
                  </button>
                </template>
              </ProductSuggestion>
            </li>
            <li>
              <button type="button" class="shortcut-link" aria-haspopup="dialog" @click="openKeyboardHelp">
                <span>键盘快捷键</span><span class="shortcut-icon"><AppIcon :name="workspaceIcons.help" /></span>
              </button>
            </li>
          </ul>
        </nav>
      </Transition>

      <button
        type="button"
        class="assistant-launcher"
        :aria-label="isOpen ? '收起小罗盘' : '打开小罗盘'"
        aria-haspopup="dialog"
        :aria-expanded="isOpen"
        aria-controls="compass-assistant"
        aria-keyshortcuts="ArrowUp ArrowDown ArrowLeft ArrowRight"
        @pointerdown="startDrag"
        @pointermove="moveDrag"
        @pointerup="finishDrag"
        @pointercancel="finishDrag"
        @lostpointercapture="finishDrag"
        @touchend.prevent="openTouchTap"
        @keydown="moveWithKeyboard"
        @click="onLauncherClick"
      >
        <span ref="launcherOrb" class="launcher-orb"><AppIcon name="compass" /></span>
        <span class="launcher-label">小罗盘</span>
      </button>
    </div>
  </div>

  <dialog
    id="compass-assistant"
    ref="dialog"
    class="assistant-dialog"
    :class="{ 'assistant-dialog--compact': currentShortcut }"
    :data-closing="closing || undefined"
    aria-labelledby="assistant-title"
    @close="onClose"
  >
    <div class="assistant-panel">
      <header class="assistant-head">
        <span class="assistant-avatar"><AppIcon :name="currentShortcut?.icon || 'compass'" /></span>
        <div class="assistant-identity">
          <h2 id="assistant-title">{{ currentShortcut?.label || '小罗盘' }}</h2>
          <p v-if="!currentShortcut">出海 AI 助手</p>
        </div>
        <button type="button" class="assistant-close" :aria-label="`关闭${currentShortcut?.label || '小罗盘'}`" autofocus @click="close">
          <AppIcon name="close" />
        </button>
      </header>

      <section v-if="currentShortcut" class="shortcut-detail" aria-labelledby="assistant-title">
        <ol v-if="currentShortcut.to === '/help'">
          <li>选手动填写、一句话填表或拍照填表，补齐产品资料。</li>
          <li>生成报告后，检查四个段落和合规风险。</li>
          <li>处理红黄风险后，选择需要的段落与格式导出。</li>
        </ol>
        <p v-else>出海罗盘帮跨境卖家分析市场、起草上架文案、检查合规与内容一致性。</p>
        <RouterLink :to="currentShortcut.to" class="action-button shortcut-detail-link" @click="close">
          {{ currentShortcut.to === '/help' ? '查看完整帮助' : '查看完整介绍' }}
          <AppIcon name="arrow" />
        </RouterLink>
      </section>

      <template v-else>
        <div ref="transcript" class="assistant-scroll" role="region" aria-label="小罗盘对话" tabindex="0">
          <section v-if="!messages.length" class="assistant-welcome" aria-labelledby="assistant-welcome-title">
            <h3 id="assistant-welcome-title">{{ context?.info.product || '你想了解什么？' }}</h3>
            <p>从选品、平台规则到认证和物流，都可以问我。</p>
          </section>

          <div v-else class="assistant-conversation" role="log" aria-label="对话记录" aria-relevant="additions">
            <template v-for="message in messages" :key="message.id">
              <p v-if="message.role === 'user'" class="assistant-user-message">{{ message.content }}</p>
              <div v-else-if="message.role === 'assistant'" class="assistant-response">
                <ModeIndicator v-if="message.demo" class="assistant-demo" demo compact>演示回复</ModeIndicator>
                <MarkdownView :content="message.content" compact />
              </div>
              <div v-else class="assistant-error" role="alert">
                <p>{{ message.content }}</p>
                <button v-if="message.id === messages[messages.length - 1]?.id" class="action-button" type="button" @click="retry">
                  <AppIcon name="refresh" /> 重试
                </button>
              </div>
            </template>
          </div>
          <RouterLink v-if="draft" class="action-button" :to="draft" @click="close">核对生图草稿 →</RouterLink>
          <div v-if="preview" class="assistant-response" aria-live="off">
            <ModeIndicator v-if="preview.demo" class="assistant-demo" demo compact>演示回复</ModeIndicator>
            <p class="assistant-stream">{{ preview.text }}</p>
          </div>
          <p v-else-if="pending" class="assistant-pending" role="status">
            <span class="pending-dot" aria-hidden="true"></span>
            小罗盘正在回复…
          </p>
          <ProjectPlanner v-if="contextId" :key="contextId" ref="planner" :project-id="contextId"
            :owner="session.user?.id" :product="context?.info.product"
            :intent="question.trim()" :open="isOpen" :disabled="pending || !!attachment || !!inquiry?.busy" @close="close" />
          <ToolInquiry v-if="contextId" :key="'ask-' + contextId" ref="inquiry" :project-id="contextId"
            :product="context?.info.product || ''" :intent="question.trim()" />
        </div>

        <div class="assistant-composer">
          <select v-if="session.user && !routeProject" v-model="selected" aria-label="选择最近商品项目"
            :disabled="pending || !!attachment || inquiry?.busy || planner?.locked" class="project-choice">
            <option value="">{{ selectionLabel }}</option>
            <option v-for="task in choices" :key="task.id" :value="task.id">
              {{ task.info.product }} · {{ task.info.market }} · {{ task.id.slice(-6) }}
            </option>
          </select>
          <div class="assistant-controls">
          <button type="button" class="assistant-tools-toggle" :aria-expanded="toolsOpen" aria-controls="compass-tools"
            @click="toolsOpen = !toolsOpen">
            <AppIcon name="upload" />
            附件与示例问题
            <AppIcon class="assistant-tools-chevron" name="chevron" />
          </button>
          <button v-if="contextId" type="button" class="assistant-tools-toggle plan-trigger"
            :disabled="pending || !!attachment || planner?.locked || inquiry?.busy"
            @click="toolsOpen = false; inquiry?.clear(); planner?.preview()">预览任务计划</button>
          <button v-if="context && session.user" type="button" class="assistant-tools-toggle plan-trigger"
            :disabled="pending || !!attachment || planner?.locked || inquiry?.busy || !question.trim()"
            @click="toolsOpen = false; inquiry?.query()">模型查询</button>
          </div>
          <div id="compass-tools" class="assistant-tools" :data-expanded="toolsOpen || undefined"
            :aria-hidden="!toolsOpen" :inert="!toolsOpen">
            <div class="assistant-tools-content">
              <button v-if="context" class="action-button" type="button" :disabled="pending || !!attachment" @click="includeReport">
                附上{{ context.demo ? '演示' : '' }}报告摘录 · {{ context.info.product }}
              </button>
              <FileDrop :accept="documentFileTypes" title="拖入附件提问" :disabled="pending" :read="attachFile" />
              <section class="assistant-examples" aria-labelledby="assistant-examples-title">
                <h3 id="assistant-examples-title">示例问题</h3>
                <div class="assistant-example-grid">
                  <button
                    v-for="example in ASK_EXAMPLES"
                    :key="example.key"
                    type="button"
                    class="assistant-example action-card"
                    @click="chooseExample(example.question)"
                  >{{ example.question }}</button>
                </div>
              </section>
            </div>
          </div>
          <div v-if="attachment" class="assistant-attachment" role="group" aria-label="已添加的附件">
            <span :title="attachment.name">{{ attachment.name }}</span>
            <button type="button" class="assistant-remove-file" :disabled="pending" @click="removeAttachment">移除附件</button>
          </div>
          <form class="assistant-form" @submit.prevent="submit">
            <textarea
              ref="input"
              v-model="question"
              rows="2"
              :maxlength="ASK_QUESTION_LIMIT"
              aria-label="给小罗盘的问题"
              placeholder="输入你的出海问题…"
              @keydown.enter="sendOnEnter"
            ></textarea>
            <button type="submit" class="assistant-send" :disabled="pending || !question.trim()">
              <AppIcon name="arrow" />
              发送
            </button>
          </form>
          <p>回答仅供参考，平台规则和法规请核实。</p>
        </div>
      </template>
    </div>
  </dialog>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { inject } from 'vue'
import { RouterLink, routeLocationKey, type RouteLocationRaw } from 'vue-router'
import { getTask, listTasks, type Task, type TaskLite } from '@/api/endpoints/tasks'
import { useSessionStore } from '@/stores/session'
import ToolInquiry from './ToolInquiry.vue'
import AppIcon from '@/components/common/AppIcon.vue'
import ProductSuggestion from '@/components/report/ProductSuggestion.vue'
import ProjectPlanner from './ProjectPlanner.vue'
import { hotkeyHelpOpen } from '@/composables/globalHotkeys'
import { workspaceIcons } from '@/data/workspaceIcons'
import FileDrop from '@/components/common/FileDrop.vue'
import { documentFileTypes } from '@/api/endpoints/fileIntake'
import ModeIndicator from '@/components/common/ModeIndicator.vue'
import { ASK_EXAMPLES, ASK_QUESTION_LIMIT, useAskConversation } from '@/composables/useAskConversation'
import { navGroups } from './navLinks'

const MarkdownView = defineAsyncComponent(() => import('@/components/report/MarkdownView.vue'))
const props = defineProps<{ workspace?: boolean }>()
const shortcuts = navGroups[2].links.filter((link) => link.to === '/help' || link.to === '/about')
type ShortcutRoute = (typeof shortcuts)[number]['to']
type DockPosition = { x: number; y: number }
const DOCK_POSITION_KEY = 'sailcompass:assistant-position'
const DRAG_THRESHOLD = 6
const EDGE_SNAP_DISTANCE = 32
const KEYBOARD_STEP = 24
const PANEL_GAP = 12
const VIEWPORT_GUTTER = 12
const MIN_STACKED_HEIGHT = 220
const dockArea = ref<HTMLElement | null>(null)
const dock = ref<HTMLElement | null>(null)
const launcherOrb = ref<HTMLElement | null>(null)
const room = ref({ width: 0, height: 0 })
const position = ref<DockPosition | null>(null)
const dragging = ref(false)
let drag: { id: number; x: number; y: number; origin: DockPosition } | undefined
let suppressPointerClick = false
let touchTap = false
let dockResize: ResizeObserver | undefined
let snapMotion: Animation | undefined
const dockOffset = computed(() => ({
  x: (position.value?.x ?? 1) * room.value.width,
  y: (position.value?.y ?? 1) * room.value.height,
}))
const dockStyle = computed(() => position.value ? {
  left: `${dockOffset.value.x}px`, top: `${dockOffset.value.y}px`, right: 'auto', bottom: 'auto',
} : undefined)
const shortcutsBelow = computed(() => dockOffset.value.y < 266 && dockOffset.value.y < room.value.height / 2)
const shortcutRoom = computed(() => Math.max(0, (shortcutsBelow.value ? room.value.height - dockOffset.value.y : dockOffset.value.y) - (props.workspace ? 62 : 12)))
const dockSide = computed(() => (position.value?.x ?? 1) < .5 ? 'left' : 'right')
const shortcutsNav = ref<HTMLElement | null>(null)
const shortcutsButton = ref<HTMLButtonElement | null>(null)
const shortcutMode = ref<'closed' | 'hover' | 'manual'>('closed')
const activePanel = ref<'chat' | ShortcutRoute>('chat')
const currentShortcut = computed(() => shortcuts.find((link) => link.to === activePanel.value))
const dialog = ref<HTMLDialogElement | null>(null)
const input = ref<HTMLTextAreaElement | null>(null)
const transcript = ref<HTMLElement | null>(null)
const planner = ref<InstanceType<typeof ProjectPlanner> | null>(null)
const isOpen = ref(false)
const toolsOpen = ref(false)
const closing = ref(false)
const showShortcuts = computed(() => !isOpen.value && shortcutMode.value !== 'closed')
const route = inject(routeLocationKey, null)
const session = useSessionStore()
const inquiry = ref<InstanceType<typeof ToolInquiry>>()
const choices = ref<TaskLite[]>([])
const selected = ref('')
const selectionLabel = ref('选择商品后可预览任务计划')
const routeProject = computed(() => {
  const id = route?.params.taskId || route?.query.report
  return typeof id === 'string' ? id : ''
})
const contextId = computed(() => routeProject.value || selected.value)
const context = ref<Task>()
watch(isOpen, async (open, _, cleanup) => {
  if (!open || routeProject.value || !session.user) return
  const request = new AbortController()
  cleanup(() => request.abort())
  try {
    const { tasks } = await listTasks(30, request.signal)
    if (request.signal.aborted) return
    choices.value = tasks
    selectionLabel.value = tasks.length ? '选择最近商品 · 预览任务计划' : '暂无商品项目，可直接提问'
  } catch {
    if (!request.signal.aborted) selectionLabel.value = '项目加载失败，重新打开可重试'
  }
})
const draft = ref<RouteLocationRaw>()
let localReply = 0
const { question, messages, history, pending, preview, attachment, attachFile, removeAttachment, submit, retry } = useAskConversation(prepareDraft)


async function prepareDraft(content: string) {
  draft.value = undefined
  const id = contextId.value
  if (!id || !/(生图|(?:生成|制作|创建|设计|做).{0,60}(图片|主图|商品图|场景图|宣传图))/.test(content)) return
  const targetMarket = content.match(/美国|英国|德国|日本|加拿大|法国|澳大利亚/)?.[0]
  return async () => {
    if (id !== contextId.value) return
    draft.value = { name: 'ImageStudio', query: { report: id, project: '1', assistant: 'visual', targetMarket,
      mode: content.includes('场景图') ? 'scene' : undefined } }
    messages.value.push({ id: --localReply, role: 'assistant',
      content: '可用当前商品的卖点和同市场分析准备草稿。请在智能生图页核对参数，点击生成后才会调用图片模型。' })
  }
}

function includeReport() {
  const task = context.value
  if (!task || attachment.value) return
  const text = [task.demo ? '演示报告' : '商品报告', task.info.product, task.info.market, task.info.selling_points,
    task.sections?.insight?.slice(0, 3000), task.sections?.listing?.slice(0, 3000)].filter(Boolean).join('\n')
  attachment.value = { name: '报告摘录 · ' + task.info.product, text: text.slice(0, 8000) }
}

watch(contextId, () => {
  context.value = draft.value = undefined
  history.value.length = 0
  messages.value.length = 0
  if (attachment.value?.name.startsWith('报告摘录 · ')) removeAttachment()
})
watch([isOpen, contextId], async ([open, id], _, cleanup) => {
  if (!open || !id) return
  const request = new AbortController()
  cleanup(() => request.abort())
  try {
    const { task } = await getTask(id, request.signal)
    if (!request.signal.aborted && task.id === id) context.value = task
  } catch {
    if (!request.signal.aborted) context.value = undefined
  }
})

let opener: HTMLElement | null = null
let panelMotion: Animation | undefined
let panelFrame = 0

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(value, max))
}

function canAnimate(element: HTMLElement): boolean {
  return typeof element.animate === 'function' && !window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

function restorePosition(): void {
  try {
    const saved = JSON.parse(localStorage.getItem(DOCK_POSITION_KEY) ?? 'null')
    if (saved && [saved.x, saved.y].every((value) => typeof value === 'number' && value >= 0 && value <= 1)) {
      position.value = { x: saved.x, y: saved.y }
    }
  } catch {
    // 存储不可用时仍可在当前页面移动悬浮球。
  }
}

function savePosition(): void {
  try {
    localStorage.setItem(DOCK_POSITION_KEY, JSON.stringify(position.value))
  } catch {
    // 位置已保留在当前页面。
  }
}

function measureDock(): void {
  if (!dockArea.value || !dock.value) return
  room.value = {
    width: Math.max(0, dockArea.value.clientWidth - dock.value.offsetWidth),
    height: Math.max(0, dockArea.value.clientHeight - dock.value.offsetHeight),
  }
  schedulePanelPosition()
}

function moveDock(x: number, y: number): void {
  const { width, height } = room.value
  position.value = {
    x: width ? clamp(x / width, 0, 1) : position.value?.x ?? 1,
    y: height ? clamp(y / height, 0, 1) : position.value?.y ?? 1,
  }
  schedulePanelPosition()
}

async function settleDock(): Promise<void> {
  const element = dock.value
  if (!element) return
  const from = dockOffset.value.x
  const toRight = room.value.width - from
  if (Math.min(from, toRight) > EDGE_SNAP_DISTANCE) {
    savePosition()
    return
  }

  const side = from <= toRight ? 0 : 1
  snapMotion?.cancel()
  position.value = { x: side, y: position.value?.y ?? 1 }
  savePosition()
  await nextTick()
  const distance = from - dockOffset.value.x
  if (dock.value === element && !dragging.value && Math.abs(distance) > 1 && canAnimate(element)) {
    snapMotion = element.animate([{ translate: `${distance}px 0` }, { translate: '0 0' }], {
      duration: 340,
      easing: 'cubic-bezier(.16, 1, .3, 1)',
    })
  }
  schedulePanelPosition()
}

function startDrag(event: PointerEvent): void {
  if (!event.isPrimary || event.button !== 0 || drag) return
  suppressPointerClick = false
  touchTap = false
  measureDock()
  const bounds = dock.value?.getBoundingClientRect()
  const area = dockArea.value?.getBoundingClientRect()
  const origin = bounds && area ? { x: bounds.left - area.left, y: bounds.top - area.top } : dockOffset.value
  drag = { id: event.pointerId, x: event.clientX, y: event.clientY, origin }
  if (event.pointerType !== 'touch' && event.target instanceof Element) {
    event.target.setPointerCapture(event.pointerId)
  }
}

function moveDrag(event: PointerEvent): void {
  if (!drag || drag.id !== event.pointerId) return
  const dx = event.clientX - drag.x
  const dy = event.clientY - drag.y
  if (!dragging.value) {
    if (Math.hypot(dx, dy) < DRAG_THRESHOLD) return
    snapMotion?.cancel()
    dragging.value = true
    dismissShortcuts()
  }
  moveDock(drag.origin.x + dx, drag.origin.y + dy)
}

function finishDrag(event: PointerEvent): void {
  const current = drag
  if (current?.id !== event.pointerId) return
  drag = undefined
  const released = event.type === 'pointerup'
  touchTap = !dragging.value && event.pointerType === 'touch' && released
  if (!dragging.value) return

  suppressPointerClick = true
  dragging.value = false
  if (released) {
    moveDock(current.origin.x + event.clientX - current.x, current.origin.y + event.clientY - current.y)
    void settleDock()
  } else {
    savePosition()
  }
}

function openTouchTap(event: TouchEvent): void {
  if (!touchTap) return
  touchTap = false
  // 触屏手势自行区分拖动与轻点，避免依赖浏览器补发点击。
  const launcher = event.currentTarget as HTMLButtonElement
  launcher.focus({ preventScroll: true })
  launcher.click()
}

function onLauncherClick(event: MouseEvent): void {
  if (suppressPointerClick && event.detail !== 0) {
    suppressPointerClick = false
    event.preventDefault()
    return
  }
  if (isOpen.value) close()
  else open()
}

function moveWithKeyboard(event: KeyboardEvent): void {
  const key = event.key
  if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(key)
      || drag || event.ctrlKey || event.altKey || event.metaKey) return
  event.preventDefault()
  snapMotion?.cancel()
  measureDock()
  dismissShortcuts()
  const { x, y } = dockOffset.value
  if (key === 'ArrowLeft' || key === 'ArrowRight') {
    moveDock(x + (key === 'ArrowLeft' ? -KEYBOARD_STEP : KEYBOARD_STEP), y)
  } else {
    moveDock(x, y + (key === 'ArrowUp' ? -KEYBOARD_STEP : KEYBOARD_STEP))
  }
  savePosition()
}

function onDockEnter(event: PointerEvent): void {
  if (event.pointerType === 'mouse' && !dragging.value && !isOpen.value && shortcutMode.value === 'closed') {
    shortcutMode.value = 'hover'
  }
}

function onDockLeave(event: PointerEvent): void {
  if (event.pointerType === 'mouse' && shortcutMode.value === 'hover'
      && !shortcutsNav.value?.contains(document.activeElement)) dismissShortcuts()
}

function onDockFocusOut(event: FocusEvent): void {
  if (!(event.relatedTarget instanceof Node) || !dock.value?.contains(event.relatedTarget)) {
    dismissShortcuts()
  }
}

function toggleShortcuts(): void {
  shortcutMode.value = showShortcuts.value ? 'closed' : 'manual'
}

function dismissShortcuts(): void {
  shortcutMode.value = 'closed'
}

function openKeyboardHelp(): void {
  shortcutsButton.value?.focus()
  dismissShortcuts()
  hotkeyHelpOpen.value = true
}

function onOutsidePointer(event: PointerEvent): void {
  const target = event.target
  if (!(target instanceof Node) || dock.value?.contains(target) || dialog.value?.contains(target)) return
  if (isOpen.value) close()
  if (showShortcuts.value) dismissShortcuts()
}

function onEscape(event: KeyboardEvent): void {
  if (event.key !== 'Escape' || event.defaultPrevented || (!isOpen.value && !showShortcuts.value)) return
  event.preventDefault()
  if (isOpen.value) {
    close()
    return
  }
  if (shortcutsNav.value?.contains(document.activeElement)) shortcutsButton.value?.focus()
  dismissShortcuts()
}

function placePanel(element: HTMLDialogElement, orb: DOMRect): void {
  const viewport = window.visualViewport
  const left = (viewport?.offsetLeft ?? 0) + VIEWPORT_GUTTER
  const top = (viewport?.offsetTop ?? 0) + VIEWPORT_GUTTER
  const right = left + (viewport?.width ?? document.documentElement.clientWidth) - 2 * VIEWPORT_GUTTER
  const bottom = top + (viewport?.height ?? document.documentElement.clientHeight) - 2 * VIEWPORT_GUTTER
  element.style.setProperty('--assistant-max-width', `${Math.max(1, right - left)}px`)

  const width = element.offsetWidth
  const centerX = orb.left + orb.width / 2
  const centerY = orb.top + orb.height / 2
  const leftOfOrb = orb.left - PANEL_GAP
  const rightOfOrb = orb.right + PANEL_GAP
  const fitsLeft = leftOfOrb - left >= width
  const fitsRight = right - rightOfOrb >= width
  const preferRight = centerX < (left + right) / 2
  let x = centerX - width / 2
  let maxHeight = bottom - top
  let fixedY: number | undefined
  let bottomAligned = false

  if (fitsLeft || fitsRight) {
    x = fitsRight && (preferRight || !fitsLeft) ? rightOfOrb : leftOfOrb - width
  } else {
    const above = orb.top - PANEL_GAP - top
    const below = bottom - orb.bottom - PANEL_GAP
    const stackAbove = above >= below
    const space = stackAbove ? above : below
    if (space >= MIN_STACKED_HEIGHT) {
      maxHeight = Math.min(maxHeight, space)
      fixedY = stackAbove ? orb.top - PANEL_GAP : orb.bottom + PANEL_GAP
      bottomAligned = stackAbove
    }
  }

  element.style.setProperty('--assistant-max-height', `${Math.max(1, maxHeight)}px`)
  const height = element.offsetHeight
  const y = fixedY === undefined ? centerY - height / 2 : fixedY - (bottomAligned ? height : 0)
  element.style.left = `${clamp(x, left, right - width)}px`
  element.style.top = `${clamp(y, top, bottom - height)}px`
}

function panelAnchor(): DOMRect | undefined {
  const launcher = launcherOrb.value?.getBoundingClientRect()
  if (launcher?.width) return launcher
  return document.querySelector('[data-assistant-entry]')?.getBoundingClientRect()
}

function schedulePanelPosition(): void {
  if (!dialog.value?.open || panelFrame) return
  panelFrame = requestAnimationFrame(() => {
    panelFrame = 0
    const element = dialog.value
    const orb = panelAnchor()
    if (!element?.open || !orb) return
    placePanel(element, orb)
    if (snapMotion?.playState === 'running') schedulePanelPosition()
  })
}

function orbFrame(element: HTMLDialogElement, orb: DOMRect): Keyframe {
  return {
    transform: `translate(${orb.left - element.offsetLeft}px, ${orb.top - element.offsetTop}px) scale(${orb.width / element.offsetWidth}, ${orb.height / element.offsetHeight})`,
    borderRadius: '50%',
    opacity: .18,
  }
}

function open(): void {
  void openPanel('chat')
}

async function openPanel(panel: 'chat' | ShortcutRoute): Promise<void> {
  const element = dialog.value
  if (!element || element.open) return
  activePanel.value = panel
  const activeElement = document.activeElement
  opener = panel === 'chat' && activeElement instanceof HTMLElement ? activeElement : shortcutsButton.value
  dismissShortcuts()
  await nextTick()
  if (dialog.value !== element || element.open) return
  element.show()
  const orb = panelAnchor()
  if (orb) {
    placePanel(element, orb)
    if (canAnimate(element)) {
      panelMotion = element.animate([
        orbFrame(element, orb),
        { transform: 'none', borderRadius: getComputedStyle(element).borderRadius, opacity: 1 },
      ], { duration: 440, easing: 'cubic-bezier(.22, 1, .36, 1)' })
    }
  }
  isOpen.value = true
  schedulePanelPosition()
  window.visualViewport?.addEventListener('resize', schedulePanelPosition)
  window.visualViewport?.addEventListener('scroll', schedulePanelPosition)
}

function close(): void {
  const element = dialog.value
  if (!element?.open || closing.value) return
  const orb = panelAnchor()
  if (!orb || !canAnimate(element)) {
    element.close()
    return
  }
  const style = getComputedStyle(element)
  const current = { transform: style.transform, borderRadius: style.borderRadius, opacity: style.opacity }
  panelMotion?.cancel()
  closing.value = true
  panelMotion = element.animate([current, orbFrame(element, orb)], {
    duration: 220,
    easing: 'cubic-bezier(.4, 0, .6, 1)',
    fill: 'forwards',
  })
  panelMotion.onfinish = () => element.close()
}

function stopViewportSync(): void {
  cancelAnimationFrame(panelFrame)
  panelFrame = 0
  window.visualViewport?.removeEventListener('resize', schedulePanelPosition)
  window.visualViewport?.removeEventListener('scroll', schedulePanelPosition)
}

function onClose(): void {
  if (dialog.value?.open) return
  panelMotion?.cancel()
  panelMotion = undefined
  closing.value = false
  isOpen.value = false
  toolsOpen.value = false
  stopViewportSync()
  const previousFocus = opener
  void nextTick(() => {
    if (document.activeElement === document.body && previousFocus?.isConnected) {
      previousFocus.focus({ preventScroll: true })
    }
  })
  opener = null
}

function chooseExample(example: string): void {
  question.value = example
  input.value?.focus({ preventScroll: true })
  toolsOpen.value = false
}

function sendOnEnter(event: KeyboardEvent): void {
  if (event.shiftKey || event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  submit()
}

watch([isOpen, () => messages.value.length, pending, () => preview.value?.text], (state, previous) => {
  const scroll = transcript.value
  if (!isOpen.value) return
  if (state[2] && !previous[2]) toolsOpen.value = false
  const started = !previous[0] || (state[2] && !previous[2])
  if (!started && scroll && scroll.scrollHeight - scroll.clientHeight - scroll.scrollTop > 72) return
  void nextTick(() => { if (transcript.value) transcript.value.scrollTop = transcript.value.scrollHeight })
})

onMounted(() => {
  measureDock()
  restorePosition()
  if (dockArea.value && dock.value && typeof ResizeObserver !== 'undefined') {
    dockResize = new ResizeObserver(measureDock)
    dockResize.observe(dockArea.value)
    dockResize.observe(dock.value)
    if (dialog.value) dockResize.observe(dialog.value)
  }
  window.addEventListener('resize', measureDock)
  document.addEventListener('pointerdown', onOutsidePointer)
  document.addEventListener('keydown', onEscape)
})

onUnmounted(() => {
  snapMotion?.cancel()
  panelMotion?.cancel()
  dockResize?.disconnect()
  window.removeEventListener('resize', measureDock)
  stopViewportSync()
  document.removeEventListener('pointerdown', onOutsidePointer)
  document.removeEventListener('keydown', onEscape)
})
defineExpose({ open })
</script>

<style scoped>
.assistant-area {
  position: fixed;
  top: max(12px, env(safe-area-inset-top));
  left: max(12px, env(safe-area-inset-left));
  right: max(24px, env(safe-area-inset-right));
  bottom: max(24px, env(safe-area-inset-bottom));
  z-index: 36;
  pointer-events: none;
}
.assistant-dock {
  position: absolute;
  right: 0;
  bottom: 0;
  width: max-content;
  pointer-events: auto;
}

.assistant-launcher {
  display: grid;
  justify-items: center;
  gap: 4px;
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--c-ink);
  font: inherit;
  font-weight: 700;
  touch-action: none;
  user-select: none;
  cursor: grab;
}
.assistant-dock[data-dragging] .assistant-launcher { scale: 1; filter: none; transition: none; cursor: grabbing; }

.shortcuts-toggle {
  position: absolute;
  top: 0;
  right: calc(100% + 8px);
  display: grid;
  width: var(--h-control);
  height: var(--h-control);
  place-items: center;
  margin-top: 7px;
  padding: 0;
  border: 1px solid var(--c-line);
  border-radius: 50%;
  background: var(--c-card);
  color: var(--c-primary);
  box-shadow: 0 4px 16px rgb(16 38 48 / 12%);
  font: inherit;
  font-size: 17px;
  cursor: pointer;
}

.assistant-dock[data-dock-side="left"] .shortcuts-toggle {
  right: auto;
  left: calc(100% + 8px);
}

.shortcuts-toggle::after {
  position: absolute;
  inset: 0 -9px 0 auto;
  width: 9px;
  content: '';
}

.assistant-dock[data-dock-side="left"] .shortcuts-toggle::after { left: -9px; right: auto; }

.shortcuts-toggle:hover,
.shortcuts-toggle[aria-expanded='true'] {
  background: var(--c-selected);
}

.shortcuts-toggle .app-icon { stroke-width: 2.8; }

.shortcuts-toggle,
.shortcut-link,
.assistant-launcher {
  -webkit-tap-highlight-color: transparent;
}

.assistant-shortcuts {
  --shortcut-offset: 10px;
  position: absolute;
  right: 0;
  bottom: 100%;
  width: max(100%, 168px);
  padding-bottom: var(--sp-3);
}
.assistant-dock[data-shortcuts-below] .assistant-shortcuts {
  --shortcut-offset: -10px;
  top: 100%;
  bottom: auto;
  padding-top: var(--sp-3);
  padding-bottom: 0;
}
.assistant-dock[data-dock-side="left"] .assistant-shortcuts { left: 0; right: auto; }
.assistant-dock[data-dock-side="left"] .assistant-shortcuts ul { justify-items: start; }

.assistant-shortcuts ul {
  display: grid;
  justify-items: end;
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
  max-height: var(--shortcut-room, 280px);
  overflow: auto;
  padding: 4px;
}

@media (min-width: 1024px) {
  .assistant-area--workspace { right: max(12px, env(safe-area-inset-right)); }
  .assistant-area--workspace .assistant-dock .shortcuts-toggle {
    inset: auto 5px calc(100% + 4px) auto;
    margin: 0;
  }
  .assistant-area--workspace .assistant-dock[data-shortcuts-below] .shortcuts-toggle { inset: calc(100% + 4px) 5px auto auto; }
  .assistant-area--workspace .assistant-dock .shortcuts-toggle::after {
    inset: -5px 0;
    width: auto;
  }
  .assistant-area--workspace .assistant-shortcuts { bottom: calc(100% + 48px); }
  .assistant-area--workspace .assistant-dock[data-shortcuts-below] .assistant-shortcuts { top: calc(100% + 48px); bottom: auto; }
}

.shortcut-link {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  min-height: var(--h-control);
  padding: 3px 4px 3px var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: 999px;
  background: var(--c-card);
  font: inherit;
  color: var(--c-ink);
  box-shadow: 0 6px 20px rgb(16 38 48 / 13%);
  font-weight: 650;
  cursor: pointer;
  text-decoration: none;
}

.shortcut-link:hover {
  border-color: var(--c-primary);
  color: var(--c-primary);
}

.shortcut-icon {
  display: grid;
  width: 36px;
  height: 36px;
  place-items: center;
  border-radius: 50%;
  background: var(--c-selected);
  color: var(--c-primary);
  font-size: 16px;
}

.shortcuts-enter-active { transition: opacity 300ms var(--ease-arrive); }
.shortcuts-leave-active { transition: opacity var(--motion-exit); }

.shortcuts-enter-active li {
  transition: transform 245ms var(--ease-arrive), opacity 170ms var(--ease-arrive);
}

.shortcuts-leave-active li {
  transition: transform var(--motion-exit), opacity var(--motion-exit);
}

.shortcuts-enter-active li:nth-child(2) {
  transition-delay: 45ms;
}

.shortcuts-enter-from,
.shortcuts-leave-to {
  opacity: 0;
}

.shortcuts-leave-active {
  pointer-events: none;
}

.shortcuts-enter-from li,
.shortcuts-leave-to li {
  transform: translateY(var(--shortcut-offset)) scale(.84, .7);
  opacity: 0;
}

.launcher-label {
  padding: 1px 8px;
  border: 1px solid var(--c-line);
  border-radius: 999px;
  background: var(--c-card);
  box-shadow: 0 4px 16px rgb(16 38 48 / 12%);
  font-size: 12px;
  line-height: 18px;
  white-space: nowrap;
}

.launcher-orb,
.assistant-avatar {
  display: grid;
  flex: none;
  place-items: center;
  color: var(--c-card);
  background: radial-gradient(circle at 31% 21%, var(--c-primary), var(--c-rail));
}

.launcher-orb {
  width: 58px;
  height: 58px;
  border: 1px solid var(--c-night-line);
  border-radius: 50%;
  box-shadow: 0 7px 18px rgb(16 38 48 / 24%);
  font-size: 28px;
}

.assistant-dialog {
  position: fixed;
  inset: 0 auto auto 0;
  z-index: 35;
  width: 420px;
  height: 612px;
  max-width: var(--assistant-max-width, calc(100vw - 24px));
  max-height: var(--assistant-max-height, calc(100dvh - 24px));
  margin: 0;
  padding: 0;
  overflow: hidden;
  transform-origin: top left;
  border: 1px solid var(--c-line);
  border-radius: 22px;
  background: var(--c-card);
  color: var(--c-ink);
  box-shadow: 0 18px 50px rgb(16 38 48 / 30%);
}

.assistant-dialog--compact {
  height: auto;
  overflow-y: auto;
}

.assistant-dialog[data-closing] { pointer-events: none; }

.assistant-panel {
  display: grid;
  grid-template-rows: auto minmax(64px, 1fr) auto;
  height: 100%;
  overflow-y: auto;
}

.assistant-dialog--compact .assistant-panel {
  display: block;
  height: auto;
}

.shortcut-detail {
  display: grid;
  gap: var(--sp-4);
  padding: var(--sp-4);
}

.shortcut-detail ol,
.shortcut-detail p { margin: 0; }
.shortcut-detail ol { padding-left: var(--sp-6); }
.shortcut-detail li + li { margin-top: var(--sp-2); }

.shortcut-detail-link {
  justify-self: start;
}

.assistant-head {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 12px 14px;
  background: var(--surface-night);
  color: white;
}

.assistant-avatar {
  width: 42px;
  height: 42px;
  border: 1px solid var(--c-night-line);
  border-radius: 13px;
  font-size: 20px;
}

.assistant-identity {
  flex: 1;
  min-width: 0;
}

.assistant-identity h2 {
  margin: 0;
  font-size: 19px;
  line-height: 24px;
}

.assistant-identity p {
  margin: 0;
  color: var(--c-night-muted);
  font-size: 12px;
  line-height: 17px;
}

.assistant-close {
  display: grid;
  flex: none;
  place-items: center;
  width: 44px;
  height: 44px;
  border: 1px solid var(--c-night-line);
  border-radius: 12px;
  background: rgb(255 255 255 / 7%);
  color: white;
  font: inherit;
  cursor: pointer;
}

.assistant-close:hover { background: rgb(255 255 255 / 17%); }
.assistant-close:focus-visible { outline: 2px solid var(--c-brass-hover); outline-offset: 2px; }

.assistant-scroll {
  overflow: auto;
  overscroll-behavior: contain;
  min-width: 0;
  padding: 17px;
  background: var(--c-bg);
}

.assistant-welcome h3 {
  margin: 0;
  font-size: 21px;
  line-height: 28px;
  color: var(--c-ink);
}

.assistant-welcome p {
  margin: 5px 0 14px;
  color: var(--c-ink-2);
}

.assistant-conversation {
  display: grid;
  gap: 8px;
}

.assistant-examples h3 {
  margin: 0 0 var(--sp-1);
  color: var(--c-ink-2);
  font-size: 12px;
  line-height: 18px;
}

.assistant-example-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 5px;
}

.assistant-example {
  min-height: 36px;
  padding: var(--sp-1) var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--bento-tint);
  color: var(--c-primary);
  font: 13px/1.3 var(--font-stack);
  text-align: start;
  cursor: pointer;
}

.assistant-example:hover { background: var(--c-selected); }

.assistant-user-message,
.assistant-response,
.assistant-error,
.assistant-pending {
  overflow-wrap: anywhere;
  min-width: 0;
}

.assistant-user-message {
  justify-self: end;
  max-width: 86%;
  margin: 0;
  padding: 8px 12px;
  border-radius: 14px 14px 3px 14px;
  background: var(--c-selected);
  white-space: pre-wrap;
}

.assistant-demo {
  margin-block-end: var(--sp-1);
}

.assistant-error {
  padding: 8px 11px;
  border-radius: 11px;
  background: var(--c-red-bg);
  color: var(--c-red);
}

.assistant-error p { margin: 0; }

.assistant-error .action-button { margin-block-start: var(--sp-2); }

.assistant-pending {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 10px 0 0;
  color: var(--c-ink-2);
}

.assistant-stream {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.pending-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--c-primary);
  animation: assistant-pulse 1.05s ease-in-out infinite alternate;
}

.assistant-composer {
  padding: 11px 14px 10px;
  border-top: 1px solid var(--c-line);
}

.project-choice { width: 100%; min-width: 0; margin-bottom: 6px; font-size: 13px; }
.assistant-controls { display: flex; gap: 6px; flex-wrap: wrap; }
.assistant-controls > :first-child { flex: 1 1 126px; }
.assistant-controls .plan-trigger { width: auto; flex: none; color: var(--c-ink); }
.assistant-controls .plan-trigger:disabled { opacity: .55; cursor: default; }
.assistant-tools-toggle {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: 34px;
  gap: var(--sp-2);
  padding: 0 var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--bento-tint);
  color: var(--c-primary);
  font: 650 12px/1.35 var(--font-stack);
  cursor: pointer;
}
.assistant-tools-toggle:hover { background: var(--c-selected); }
.assistant-tools-chevron {
  margin-inline-start: auto;
  transform: rotate(90deg);
  transition: transform 200ms cubic-bezier(.22, 1, .36, 1);
}
.assistant-tools-toggle[aria-expanded='true'] .assistant-tools-chevron { transform: rotate(270deg); }
.assistant-tools {
  display: grid;
  grid-template-rows: 0fr;
  margin-block-end: var(--sp-2);
  transition: grid-template-rows 220ms cubic-bezier(.22, 1, .36, 1);
}
.assistant-tools[data-expanded] { grid-template-rows: 1fr; }
.assistant-tools-content {
  display: flex;
  flex-direction: column;
  min-block-size: 0;
  max-block-size: min(215px, 36dvh);
  gap: var(--sp-2);
  overflow: hidden;
}
.assistant-tools[data-expanded] .assistant-tools-content { overflow-y: auto; }
.assistant-tools-content > :first-child { margin-block-start: var(--sp-2); }

.assistant-attachment {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-width: 0;
  gap: var(--sp-2);
  margin-block-end: var(--sp-2);
  padding: 0 var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-selected);
  color: var(--c-ink-2);
  font-size: 12px;
}
.assistant-attachment span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.assistant-remove-file {
  flex: none;
  min-height: 30px;
  padding: 0 var(--sp-1);
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--c-primary);
  font: inherit;
  cursor: pointer;
}
.assistant-remove-file:disabled { color: var(--c-ink-2); cursor: default; }

.assistant-form {
  display: flex;
  align-items: flex-end;
  gap: var(--sp-2);
}

.assistant-form textarea {
  flex: 1;
  min-width: 0;
  min-height: 52px;
  max-height: 104px;
  resize: vertical;
  padding: 7px 9px;
  border: 1px solid var(--c-input-line);
  border-radius: 10px;
  background: var(--c-card);
  color: var(--c-ink);
  font: inherit;
}

.assistant-send {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  min-height: 44px;
  gap: 4px;
  padding: 0 9px;
  border: 0;
  border-radius: 10px;
  background: var(--c-primary);
  color: white;
  font: inherit;
  font-weight: 700;
  cursor: pointer;
}

.assistant-send:hover:not(:disabled) { background: var(--c-primary-hover); }
.assistant-send:disabled { background: var(--c-disabled); color: var(--c-ink-2); cursor: default; }

.assistant-composer p {
  margin: 5px 0 0;
  color: var(--c-ink-2);
  font-size: 12px;
  line-height: 18px;
}

.assistant-launcher:focus-visible,
.shortcuts-toggle:focus-visible,
.shortcut-link:focus-visible,
.assistant-example:focus-visible,
.assistant-tools-toggle:focus-visible,
.assistant-remove-file:focus-visible,
.assistant-form textarea:focus-visible,
.assistant-send:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.assistant-scroll:focus-visible {
  outline: 2px solid var(--c-primary);
  outline-offset: -2px;
}

@keyframes assistant-pulse {
  from { opacity: .38; }
  to { opacity: 1; }
}

@media (max-width: 1023px) {
  .assistant-area {
    right: max(14px, env(safe-area-inset-right));
    bottom: calc(72px + env(safe-area-inset-bottom));
  }

  :global(body.chat-input-active .assistant-dock) { visibility: hidden; }
  .assistant-area--workspace { display: none; }
}

@media (max-width: 550px) {
  .assistant-dialog {
    height: 570px;
    border-radius: 19px;
  }

  .assistant-dialog--compact { height: auto; }

  .launcher-orb {
    width: 52px;
    height: 52px;
    font-size: 25px;
  }

  .shortcuts-toggle { margin-top: 4px; }

  .assistant-scroll { padding: 13px; }
  .assistant-form textarea { font-size: 16px; }
}

@media (prefers-reduced-motion: reduce) {
  .assistant-tools,
  .assistant-tools-chevron { transition: none; }
  .shortcuts-enter-active li:nth-child(2) { transition-delay: 0ms; }
  .shortcuts-enter-from li,
  .shortcuts-leave-to li { transform: none; }
}
</style>
