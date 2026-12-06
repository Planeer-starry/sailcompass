<template>
  <section class="ask workspace-readable">
    <header class="workspace-header">
      <WorkspaceHeading feature="ask" title="自由问答">
        <p>认证、平台规则、跨境术语、物流、选品——想到什么就问什么，不需要先填产品资料。</p>
      </WorkspaceHeading>
    </header>

    <section class="examples" aria-label="示例问题">
      <p class="examples-title">不会问？点一个例子填入输入框：</p>
      <div class="example-grid">
        <button
          v-for="example in ASK_EXAMPLES"
          :key="example.key"
          type="button"
          class="example-card action-card bento-card"
          @click="fillExample(example.question)"
        >
          <span class="example-tag">{{ example.key }}</span>
          <span class="example-text">{{ example.question }}</span>
        </button>
      </div>
    </section>

    <section class="panel bento-card">
      <h2 class="panel-title">对话记录</h2>
      <div class="bubbles" aria-live="polite">
        <EmptyState
          v-if="!messages.length && !pending"
          title="还没有提问"
          desc="点上面的示例，或直接输入你的问题。"
        />
        <template v-for="message in messages" :key="message.id">
          <p v-if="message.role === 'user'" class="bubble bubble--user">{{ message.content }}</p>
          <div v-else-if="message.role === 'assistant'" class="bubble bubble--assistant">
            <ModeIndicator v-if="message.demo" demo compact>演示回复</ModeIndicator>
            <MarkdownView :content="message.content" />
          </div>
          <ErrorState
            v-else-if="message.id === messages[messages.length - 1]?.id"
            class="bubble bubble--error"
            :message="message.content"
            @retry="retry"
          />
          <p v-else class="bubble bubble--error">{{ message.content }}</p>
        </template>
        <div v-if="preview" class="bubble bubble--assistant" aria-live="off">
          <ModeIndicator v-if="preview.demo" demo compact>演示回复</ModeIndicator>
          <p class="bubble-preview">{{ preview.text }}</p>
        </div>
        <LoadingState v-else-if="pending" text="罗盘正在思考…" />
      </div>

      <FileDrop :accept="documentFileTypes" title="拖入附件提问" hint="支持表格、文档和纯文本，发送时随问题一起分析。"
        :disabled="pending" :read="attachFile" />
      <p v-if="attachment" class="hint">已添加 {{ attachment.name }}
        <button type="button" class="action-button" :disabled="pending" @click="removeAttachment">移除附件</button>
      </p>
      <form class="input-row" @submit.prevent="submit">
        <input
          ref="inputRef"
          v-model="question"
          class="input"
          type="text"
          :maxlength="ASK_QUESTION_LIMIT"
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
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import { nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { parseIntent } from '@/api/endpoints/intent'
import { documentFileTypes } from '@/api/endpoints/fileIntake'
import FileDrop from '@/components/common/FileDrop.vue'
import type { TaskInfo } from '@/api/endpoints/tasks'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import ModeIndicator from '@/components/common/ModeIndicator.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import { ASK_EXAMPLES, ASK_QUESTION_LIMIT, useAskConversation } from '@/composables/useAskConversation'
import { usePrefillStore } from '@/stores/prefill'

const router = useRouter()
const props = defineProps<{ initialQuestion?: unknown }>()
const prefillStore = usePrefillStore()
const inputRef = ref<HTMLInputElement | null>(null)
const { question, messages, history, pending, preview, attachment, attachFile, removeAttachment, submit, retry } = useAskConversation(prepareReport)

function fillExample(text: string): void {
  question.value = text
  void nextTick(() => inputRef.value?.focus())
}

watch(() => props.initialQuestion, (value) => {
  if (typeof value === 'string' && value.trim()) fillExample(value.trim().slice(0, ASK_QUESTION_LIMIT))
}, { immediate: true })

async function prepareReport(content: string): Promise<(() => Promise<unknown>) | undefined> {
  let parsed: Awaited<ReturnType<typeof parseIntent>>
  try {
    parsed = await parseIntent(content)
  } catch {
    return
  }
  if (parsed.intent !== 'generate' || !parsed.product.trim()) return

  const info: TaskInfo = {
    product: parsed.product,
    selling_points: parsed.selling_points || '',
    params: parsed.params || '',
    category: parsed.category || '',
    platform: parsed.platform || '',
    market: parsed.market || '',
    languages: parsed.languages ?? [],
  }
  return () => {
    prefillStore.set(info)
    return router.push('/report')
  }
}

defineExpose({ messages, history })
</script>

<style scoped>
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
  --bento-surface: var(--c-bg);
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

.bubble-preview { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }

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
