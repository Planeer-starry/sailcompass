<template>
  <section class="ask">
    <header class="page-head">
      <p class="kicker">与四段报告无关的自由提问</p>
      <h1 class="title">自由问答</h1>
      <p class="desc">认证、平台规则、跨境术语、物流、选品——想到什么就问什么，不需要先填产品资料。</p>
    </header>

    <section class="examples" aria-label="示例问题">
      <p class="examples-title">不会问？点一个例子填入输入框：</p>
      <div class="example-grid">
        <button
          v-for="example in EXAMPLES"
          :key="example.key"
          type="button"
          class="example-card"
          @click="fillExample(example.question)"
        >
          <span class="example-tag">{{ example.key }}</span>
          <span class="example-text">{{ example.question }}</span>
        </button>
      </div>
    </section>

    <section class="panel">
      <h2 class="panel-title">对话记录</h2>
      <div class="bubbles" aria-live="polite">
        <EmptyState
          v-if="!messages.length && !thinking"
          title="还没有提问"
          desc="点上面的示例，或直接输入你的问题。"
        />
        <template v-for="message in messages" :key="message.id">
          <p v-if="message.role === 'user'" class="bubble bubble--user">{{ message.content }}</p>
          <div v-else-if="message.role === 'assistant'" class="bubble bubble--assistant">
            <MarkdownView :content="message.content" />
          </div>
          <ErrorState
            v-else
            class="bubble bubble--error"
            :message="message.content"
            @retry="retry"
          />
        </template>
        <LoadingState v-if="thinking" text="罗盘正在思考…" />
      </div>

      <form class="input-row" @submit.prevent="submit">
        <input
          ref="inputRef"
          v-model="question"
          class="input"
          type="text"
          maxlength="500"
          aria-label="问题"
          placeholder="例如：CE 认证一定要做吗？"
        />
        <button type="submit" class="send" :disabled="pending || !question.trim()">
          {{ pending ? '思考中…' : '问罗盘' }}
        </button>
      </form>
      <p class="hint">回答仅供参考，涉及法规和平台政策请人工核实。</p>
    </section>
  </section>
</template>

<script setup lang="ts">
import { nextTick, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '@/api/client'
import { ask, type AskMessage } from '@/api/endpoints/ask'
import { parseIntent } from '@/api/endpoints/intent'
import type { TaskInfo } from '@/api/endpoints/tasks'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import { usePrefillStore } from '@/stores/prefill'

type BubbleRole = 'user' | 'assistant' | 'error'

interface Bubble {
  id: number
  role: BubbleRole
  content: string
}

const EXAMPLES: { key: string; question: string }[] = [
  { key: '认证', question: 'CE 认证一定要做吗？' },
  { key: '平台', question: 'TikTok 美国站现在还能做吗？' },
  { key: '物流', question: '跨境物流怎么选？' },
  { key: '选品', question: '新手做跨境，怎么选第一个产品？' },
]

const router = useRouter()
const prefillStore = usePrefillStore()

const inputRef = ref<HTMLInputElement | null>(null)
const question = ref('')
const messages = ref<Bubble[]>([])
const history = ref<AskMessage[]>([])
const pending = ref(false)
const thinking = ref(false)
const lastQuestion = ref('')

let seq = 0
/** 组件已卸载：丢弃在途请求的回包，避免对已清空的对话再次写入。 */
let disposed = false

function fillExample(text: string): void {
  question.value = text
  void nextTick(() => inputRef.value?.focus())
}

function submit(): void {
  void send(question.value)
}

async function send(text: string): Promise<void> {
  const content = text.trim()
  if (!content || pending.value) return
  pending.value = true
  thinking.value = true
  question.value = ''
  lastQuestion.value = content
  messages.value.push({ id: ++seq, role: 'user', content })

  try {
    let parsed: Awaited<ReturnType<typeof parseIntent>> | null = null
    try {
      parsed = await parseIntent(content)
    } catch {
      // 意图接口不可用时不阻断提问：退回旧版咨询路径。
      parsed = null
    }
    if (disposed) return

    if (parsed?.intent === 'generate' && parsed.product.trim()) {
      const info: TaskInfo = {
        product: parsed.product,
        selling_points: parsed.selling_points || '',
        params: parsed.params || '',
        category: parsed.category || '',
        platform: parsed.platform || '',
        market: parsed.market || '',
        languages: parsed.languages ?? [],
      }
      prefillStore.set(info)
      await router.push('/report')
      return
    }

    await requestAnswer(content)
  } finally {
    if (!disposed) {
      thinking.value = false
      pending.value = false
    }
  }
}

async function requestAnswer(content: string): Promise<void> {
  try {
    const result = await ask(content, history.value.slice(-6))
    if (disposed) return
    messages.value.push({ id: ++seq, role: 'assistant', content: result.answer })
    history.value.push(
      { role: 'user', content },
      { role: 'assistant', content: result.answer },
    )
  } catch (err) {
    if (disposed) return
    messages.value.push({
      id: ++seq,
      role: 'error',
      content: err instanceof ApiError ? err.message : '罗盘现在有点忙，稍后再试',
    })
  }
}

function retry(): void {
  if (pending.value || !lastQuestion.value) return
  if (messages.value[messages.value.length - 1]?.role === 'error') messages.value.pop()
  const previous = messages.value[messages.value.length - 1]
  if (previous?.role === 'user' && previous.content === lastQuestion.value) messages.value.pop()
  void send(lastQuestion.value)
}

onUnmounted(() => {
  disposed = true
  thinking.value = false
  pending.value = false
  messages.value.length = 0
  history.value.length = 0
  lastQuestion.value = ''
})

defineExpose({ messages, history })
</script>

<style scoped>
.ask {
  display: flex;
  flex-direction: column;
  gap: var(--sp-6);
  max-width: 860px;
}

.page-head {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.kicker {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-title);
  line-height: var(--lh-title);
}

.desc {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.examples {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.examples-title {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.example-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--sp-3);
}

.example-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  min-width: 0;
  padding: var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  text-align: left;
  cursor: pointer;
}

.example-card:hover {
  border-color: var(--c-input-line);
}

.example-card:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.example-tag {
  color: var(--c-primary);
  font-weight: 600;
}

.example-text {
  overflow-wrap: anywhere;
}

.panel {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-4);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-bg);
}

.panel-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.bubbles {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  min-width: 0;
}

.bubble {
  margin: 0;
  min-width: 0;
  overflow-wrap: anywhere;
}

.bubble--user {
  align-self: flex-end;
  max-width: 85%;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-card);
  background: var(--c-selected);
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.bubble--assistant {
  align-self: stretch;
}

.bubble--error {
  align-self: stretch;
}

.input-row {
  display: flex;
  gap: var(--sp-2);
  min-width: 0;
}

.input {
  flex: 1 1 auto;
  min-width: 0;
  min-height: var(--h-control);
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.input:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.send {
  flex: 0 0 auto;
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-primary);
  border-radius: var(--r-control);
  background: var(--c-primary);
  color: var(--c-card);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  cursor: pointer;
}

.send:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.send:disabled {
  border-color: var(--c-disabled);
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.hint {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

@media (max-width: 767px) {
  .example-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>