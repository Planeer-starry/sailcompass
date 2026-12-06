<template>
  <FieldPopover v-model:open="actionsOpen" :id="menuId" label="报告操作" role="dialog"
    :min-width="224" :max-width="272" @escape="focusTrigger">
    <button ref="trigger" class="action-button actions-trigger" type="button" aria-haspopup="dialog"
      :aria-expanded="actionsOpen" :aria-controls="actionsOpen ? menuId : undefined" @click="toggleActions">
      <AppIcon name="more" /> 更多操作
    </button>
    <template #panel>
      <div ref="actionsPanel" class="actions-panel">
        <a v-if="task.info.product.trim()" class="report-action" :href="'#/compare?report=' + taskParam" @click="actionsOpen = false">
          <AppIcon name="compare" /> 导入竞品对比
        </a>
        <template v-if="task.status === 'done'">
          <a class="report-action" :href="'#/brand-operations?report=' + taskParam" @click="actionsOpen = false">
            <AppIcon :name="workspaceIcons.brand" /> 品牌运营
          </a>
          <a class="report-action" :href="'#/image?report=' + taskParam" @click="actionsOpen = false">
            <AppIcon name="image" /> 用报告卖点生图
          </a>
        </template>
        <div class="delete-option">
          <button class="report-action danger" type="button" :disabled="!canDelete" @click="askToDelete">
            <AppIcon name="trash" /> 删除报告
          </button>
          <p v-if="deleteBlock" class="action-note">{{ deleteBlock }}</p>
        </div>
      </div>
    </template>
  </FieldPopover>

  <Teleport to="body">
    <Transition name="dialog-layer">
      <div v-if="confirmOpen" class="delete-backdrop" @click.self="closeConfirmation">
        <section ref="dialog" class="delete-dialog bento-card dialog-layer-panel"
          role="dialog" aria-modal="true" :aria-labelledby="confirmId" :aria-describedby="reportNameId + ' ' + descriptionId">
          <div class="delete-body">
            <header class="delete-heading">
              <span class="delete-emblem"><AppIcon name="trash" /></span>
              <div>
                <h2 :id="confirmId">删除报告？</h2>
                <p :id="descriptionId">报告内容删除后无法恢复。</p>
              </div>
            </header>
            <div class="delete-target bento-inset">
              <span class="report-emblem"><AppIcon name="report" /></span>
              <div>
                <span>报告名称</span>
                <strong :id="reportNameId">{{ task.info.product.trim() || '未命名报告' }}</strong>
              </div>
            </div>
            <div v-if="error" class="delete-error" role="alert">
              <AppIcon name="alert" /><p>{{ error }}</p>
            </div>
          </div>
          <footer class="confirm-actions">
            <button class="action-button" type="button" :aria-disabled="deleting || undefined" @click="closeConfirmation">取消</button>
            <button class="action-button confirm-delete" type="button" :aria-disabled="deleting || !canDelete || undefined" @click="confirmDeletion">
              <AppIcon v-if="deleting" name="refresh" class="delete-progress" />
              {{ deleting ? '正在删除…' : '确认删除' }}
            </button>
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { workspaceIcons } from '@/data/workspaceIcons'
import { computed, nextTick, onBeforeUnmount, ref, useId } from 'vue'
import { ApiError } from '@/api/client'
import { deleteTask, type Task } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldPopover from '@/components/common/FieldPopover.vue'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ task: Task; busy: boolean }>()
const emit = defineEmits<{ deleted: [id: string] }>()
const id = useId()
const menuId = id + '-actions'
const confirmId = id + '-confirm'
const reportNameId = id + '-report-name'
const descriptionId = id + '-description'
const session = useSessionStore()
const deleteBlock = computed(() => {
  if (!session.user) return '登录后可删除自己的报告。'
  if (!['done', 'failed'].includes(props.task.status)) return '报告生成结束后可删除。'
  if (props.busy) return '当前操作完成后可删除。'
  return ''
})
const canDelete = computed(() => !deleteBlock.value)
const taskParam = computed(() => encodeURIComponent(props.task.id))
const actionsOpen = ref(false)
const confirmOpen = ref(false)
const deleting = ref(false)
const error = ref('')
const trigger = ref<HTMLButtonElement>()
const actionsPanel = ref<HTMLElement>()
const dialog = ref<HTMLElement | null>(null)
let request: AbortController | undefined

useFocusTrap(dialog, confirmOpen, closeConfirmation)
onBeforeUnmount(() => request?.abort())

function focusTrigger(): void {
  trigger.value?.focus({ preventScroll: true })
}

function toggleActions(): void {
  actionsOpen.value = !actionsOpen.value
  if (actionsOpen.value) {
    void nextTick(() => {
      if (actionsOpen.value) actionsPanel.value?.querySelector<HTMLElement>('a, button:not(:disabled)')?.focus({ preventScroll: true })
    })
  }
}

function askToDelete(): void {
  if (!canDelete.value) return
  actionsOpen.value = false
  focusTrigger()
  error.value = ''
  confirmOpen.value = true
}

function closeConfirmation(): void {
  if (!deleting.value) confirmOpen.value = false
}

async function confirmDeletion(): Promise<void> {
  if (!canDelete.value || deleting.value || !confirmOpen.value) return
  const id = props.task.id
  const current = new AbortController()
  request = current
  deleting.value = true
  error.value = ''
  try {
    await deleteTask(id, current.signal)
    if (!current.signal.aborted) emit('deleted', id)
  } catch (cause) {
    if (current.signal.aborted) return
    if (cause instanceof ApiError && [405, 501].includes(cause.status)) {
      error.value = '当前服务暂未接入报告删除。'
    } else if (cause instanceof ApiError && cause.status === 409) {
      error.value = '报告正在处理，请稍后再试。'
    } else if (cause instanceof ApiError && [401, 403].includes(cause.status)) {
      error.value = '登录后可删除自己的报告。'
    } else if (cause instanceof ApiError && cause.status === 404) {
      error.value = '这份报告已不存在或不可访问。'
    } else {
      error.value = '暂时无法删除报告，请稍后重试。'
    }
  } finally {
    if (request === current) {
      request = undefined
      deleting.value = false
    }
  }
}
</script>

<style scoped>
.actions-trigger { min-height: 40px; white-space: nowrap; }
.actions-panel { display: grid; }
.report-action {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  width: 100%;
  min-height: 40px;
  padding: var(--sp-1) var(--sp-2);
  border: 0;
  border-radius: var(--r-control);
  background: transparent;
  color: var(--c-ink);
  font: inherit;
  text-align: start;
  text-decoration: none;
  cursor: pointer;
}
.report-action:hover { background: var(--c-selected); }
.report-action:focus-visible { outline: 2px solid var(--c-primary); outline-offset: -2px; }
.report-action .app-icon { color: var(--c-primary); }
.delete-option { margin-top: 3px; padding-top: 3px; border-top: 1px solid var(--c-line); }
.delete-option:first-child { margin: 0; padding: 0; border: 0; }
.report-action.danger { color: var(--c-red); }
.report-action.danger .app-icon { color: currentColor; }
.report-action.danger:hover:not(:disabled) { background: var(--c-red-bg); }
.report-action:disabled { color: var(--c-ink-2); background: transparent; cursor: default; }
.action-note { margin: 0 0 4px; padding-inline: var(--sp-2); color: var(--c-ink-2); font-size: 12px; }
.delete-backdrop {
  position: fixed;
  z-index: 85;
  inset: 0;
  display: grid;
  place-items: center;
  padding: var(--sp-4);
  background: rgb(14 35 65 / 43%);
  backdrop-filter: blur(3px);
}
.delete-dialog {
  --bento-surface: linear-gradient(145deg, #fff, #f6faff);
  --delete-padding: clamp(18px, 4vw, 26px);
  width: min(100%, 450px);
  max-height: calc(100dvh - var(--sp-8));
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-color: #f9fcff;
  border-radius: 21px;
  box-shadow: 0 22px 64px rgb(11 32 61 / 28%);
}
.delete-body { display: grid; gap: var(--sp-4); min-height: 0; padding: var(--delete-padding); overflow-y: auto; }
.delete-heading { display: flex; align-items: center; gap: var(--sp-3); }
.delete-emblem, .report-emblem { display: grid; flex: none; place-items: center; }
.delete-emblem {
  width: 48px;
  height: 48px;
  border: 1px solid #f2d7da;
  border-radius: 15px;
  background: linear-gradient(145deg, #fff3f4, var(--c-red-bg));
  color: var(--c-red);
  font-size: 18px;
}
.delete-dialog h2, .delete-dialog p { margin: 0; }
.delete-dialog h2 { margin-bottom: 3px; color: var(--c-ink); font-size: clamp(20px, 3vw, 23px); line-height: 1.25; }
.delete-dialog p { color: var(--c-ink-2); }
.delete-target {
  --bento-surface: var(--bento-tint);
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  padding: var(--sp-2) var(--sp-3);
}
.report-emblem { width: 34px; height: 34px; border-radius: 9px; background: var(--c-selected); color: var(--c-primary); }
.delete-target > div { display: grid; gap: 2px; min-width: 0; }
.delete-target > div > span { color: var(--c-ink-2); font-size: 12px; }
.delete-target strong { color: var(--c-ink); overflow-wrap: anywhere; }
.delete-error {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-2);
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid #f2d7da;
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
}
.delete-error .app-icon { margin-top: 1px; }
.delete-error p { color: inherit; overflow-wrap: anywhere; }
.confirm-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: var(--sp-2);
  padding: var(--sp-3) var(--delete-padding);
  border-top: 1px solid var(--c-line);
  background: var(--bento-tint);
}
.confirm-actions .action-button { min-width: 88px; border-radius: var(--r-control); box-shadow: none; }
.confirm-actions .action-button:focus-visible { box-shadow: var(--focus-ring); }
.confirm-actions .confirm-delete {
  min-width: 104px;
  border-color: var(--c-red);
  background: var(--c-red);
  color: #fff;
}
.confirm-actions .confirm-delete:is(:hover, :active):not([aria-disabled="true"]) {
  border-color: #822b33;
  background: #822b33;
  color: #fff;
}
.confirm-actions .confirm-delete[aria-disabled="true"] {
  border-color: #e8c6cb;
  background: var(--c-red-bg);
  color: var(--c-red);
}
@media (max-width: 480px) {
  .confirm-actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .confirm-actions .action-button { min-width: 0; }
}
@media (prefers-reduced-motion: no-preference) {
  .dialog-layer-enter-active .delete-dialog { transition: transform 280ms var(--ease-spring); }
  .dialog-layer-enter-from .delete-dialog { transform: translateY(10px) scale(.97); }
  .delete-progress { animation: deletion-progress 850ms linear infinite; }
}
@keyframes deletion-progress {
  to { transform: rotate(360deg); }
}
</style>
