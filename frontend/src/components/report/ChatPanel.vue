<template>
  <section class="chat-panel bento-card">
    <header class="cp-head">
      <h2 class="cp-title">追问本段</h2>
      <slot name="header-actions" />
    </header>

    <slot name="before-chat" />

    <p v-if="blockedReason || !messages.length" class="cp-hint">{{ blockedReason || '对该段内容有疑问，可在下方继续追问。' }}</p>

    <ol v-if="messages.length" class="cp-list">
      <li v-for="(msg, index) in messages" :key="index" class="cp-item" :class="`cp-item--${msg.role}`">
        <p v-if="msg.role === 'user'" class="cp-bubble cp-bubble--user">{{ msg.content }}</p>
        <div v-else class="cp-bubble cp-bubble--assistant" :class="{ 'cp-bubble--error': msg.error }">
          <template v-if="!msg.error">
            <ModeIndicator v-if="msg.demo" class="cp-demo" demo compact>演示回复</ModeIndicator>
            <MarkdownView :content="msg.content" />
          </template>
          <template v-else>
            <p class="cp-error-text" role="alert">{{ msg.content }}</p>
            <button type="button" class="cp-retry" :disabled="sending || !!blockedReason" @click="onRetry(index)">
              重试
            </button>
          </template>
        </div>
      </li>
      <li v-if="sending" class="cp-item cp-item--assistant">
        <p class="cp-bubble cp-bubble--assistant cp-pending" role="status" aria-live="polite">正在思考…</p>
      </li>
    </ol>

    <form class="cp-form" @submit.prevent="onSubmit">
      <FileDrop v-if="!blockedReason" :key="section" :accept="documentFileTypes" title="拖入本段的参考资料"
        :disabled="sending" :read="attachFile" />
      <div v-if="attachment" class="cp-attachment">
        <span>{{ attachment.name }}</span>
        <button type="button" class="action-button" :disabled="sending" @click="delete attachments[section]">移除</button>
      </div>
      <label class="cp-label" for="chat-input">追问本段</label>
      <textarea
        id="chat-input"
        v-model="draft"
        class="cp-input"
        rows="2"
        placeholder="输入问题，Enter 发送，Shift+Enter 换行"
        :disabled="sending || !!blockedReason"
        @focus="onFocus"
        @blur="onBlur"
        @keydown.enter.exact="onEnter"
      ></textarea>
      <div class="cp-actions">
        <button type="submit" class="cp-btn cp-btn--primary" :disabled="sending || !!blockedReason || !draft.trim()">
          {{ sending ? '发送中…' : '发送' }}
        </button>
      </div>
    </form>

    <SectionFeedback :key="section" :task-id="taskId" :section="section" :unavailable="!!blockedReason">
      <template #product-suggestion>
        <ProductSuggestion />
      </template>
    </SectionFeedback>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { documentFileTypes, readAnalysisAttachment, type AnalysisAttachment } from '@/api/endpoints/fileIntake'
import type { TaskSection } from '@/api/endpoints/tasks'
import FileDrop from '@/components/common/FileDrop.vue'
import ModeIndicator from '@/components/common/ModeIndicator.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import ProductSuggestion from '@/components/report/ProductSuggestion.vue'
import SectionFeedback from '@/components/report/SectionFeedback.vue'
import { useTaskStore } from '@/stores/task'

const props = defineProps<{ taskId: string; section: TaskSection; blockedReason?: string }>()

const store = useTaskStore()

const messages = computed(() => store.chatMessages[props.section] ?? [])

/** 草稿按段落存 store，切段自然保留。 */
const draft = computed<string>({
  get: () => store.chatDrafts[props.section] ?? '',
  set: (value: string) => store.setDraft(props.section, value),
})

const sending = ref(false)
const focused = ref(false)
const attachments = ref<Partial<Record<TaskSection, AnalysisAttachment>>>({})
const attachment = computed(() => attachments.value[props.section])

async function attachFile(file: File, signal: AbortSignal): Promise<void> {
  const section = props.section
  const source = await readAnalysisAttachment(file, signal)
  if (signal.aborted || props.section !== section) return
  attachments.value[section] = source
  if (!draft.value.trim()) draft.value = '请结合附件分析本段，说明有哪些差异或需要补充的内容。'
}

const BODY_CLASS = 'chat-input-active'
/** 视口高度比窗口矮超过该像素即判定软键盘弹出。 */
const KEYBOARD_THRESHOLD = 120

function keyboardOpen(): boolean {
  const viewport = window.visualViewport
  if (!viewport) return false
  return viewport.height < window.innerHeight - KEYBOARD_THRESHOLD
}

function setBodyActive(active: boolean): void {
  document.body.classList.toggle(BODY_CLASS, active)
}

/** 聚焦或键盘弹出时标记 body，供 Report 在手机端折叠导出区。 */
function syncBodyClass(): void {
  setBodyActive(focused.value && keyboardOpen())
}

function onFocus(): void {
  focused.value = true
  setBodyActive(true)
}

function onBlur(): void {
  focused.value = false
  setBodyActive(false)
}

function onViewportResize(): void {
  syncBodyClass()
}

async function send(question: string, attachmentText?: string): Promise<void> {
  if (sending.value || props.blockedReason || !question || store.current?.id !== props.taskId) return
  sending.value = true
  try {
    await store.sendChat(props.section, question, attachmentText)
  } finally {
    sending.value = false
  }
}

function onSubmit(): void {
  const question = draft.value.trim()
  if (!question) return
  void send(question, attachment.value?.text)
}

function onEnter(event: KeyboardEvent): void {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  onSubmit()
}

/** 重试失败气泡：复用其前一条用户提问再次发送。 */
function onRetry(index: number): void {
  for (let i = index - 1; i >= 0; i -= 1) {
    const item = messages.value[i]
    if (item && item.role === 'user') {
      void send(item.content, item.attachmentText)
      return
    }
  }
}

onMounted(() => {
  window.visualViewport?.addEventListener('resize', onViewportResize)
})

onUnmounted(() => {
  window.visualViewport?.removeEventListener('resize', onViewportResize)
  setBodyActive(false)
})
</script>

<style scoped>
.chat-panel {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-3) var(--sp-4);
}

.cp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.cp-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.cp-hint {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.cp-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.cp-item {
  display: flex;
}

.cp-item--user {
  justify-content: flex-end;
}

.cp-bubble {
  max-width: 100%;
  overflow-wrap: anywhere;
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.cp-bubble--user {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-selected);
  color: var(--c-ink);
  white-space: pre-wrap;
}

.cp-bubble--assistant {
  width: 100%;
}

.cp-demo {
  margin-block-end: var(--sp-1);
}

.cp-bubble--assistant :deep(.md-body) {
  padding: 0;
  border: none;
  background: transparent;
}

.cp-bubble--error {
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-red);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
}

.cp-error-text {
  margin: 0 0 var(--sp-2);
}

.cp-retry {
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-red);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-red);
  font-size: var(--fs-body);
  cursor: pointer;
}

.cp-retry:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.cp-pending {
  margin: 0;
  color: var(--c-ink-2);
}

.cp-form {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.cp-label {
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.cp-attachment {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  overflow-wrap: anywhere;
  font-size: var(--fs-body);
}

.cp-input {
  width: 100%;
  box-sizing: border-box;
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  resize: vertical;
}

.cp-input:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.cp-actions {
  display: flex;
  justify-content: flex-end;
}

.cp-btn {
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-size: var(--fs-body);
  cursor: pointer;
}

.cp-btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.cp-btn:disabled {
  border-color: var(--c-disabled);
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.cp-btn--primary {
  border-color: var(--c-primary);
  background: var(--c-primary);
  color: var(--c-card);
}

.cp-btn--primary:hover:not(:disabled) {
  background: var(--c-primary-hover);
}
</style>
