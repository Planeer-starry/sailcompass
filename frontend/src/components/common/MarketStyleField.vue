<template>
  <div class="market-style bento-inset">
    <label :for="id">{{ purpose === 'copy' ? '文案风格' : '图片风格' }}</label>
    <FieldSelect :input-id="id" :label="purpose === 'copy' ? '文案风格' : '图片风格'"
      :described-by="`${id}-hint`" :model-value="selected.value" :options="options" :disabled="disabled" @update:model-value="choice = $event" />
    <p :id="`${id}-hint`">{{ selected.hint }}</p>
    <div class="style-reason">
      <div class="reason-header">
        <strong>{{ isPreset ? '为什么推荐这个风格' : '这个风格适合什么场景' }}</strong>
        <button type="button" class="action-button reason-button" :disabled="disabled || pending" @click="explainStyle">
          <AppIcon name="spark" /> {{ pending ? '正在解析…' : answer ? '重新解析' : 'AI 解析理由' }}
        </button>
      </div>
      <div class="reason-copy" role="status" aria-live="polite">
        <small>{{ answer ? 'AI 解析' : isPreset ? '市场预设' : '风格参考' }}</small>
        <p>{{ answer || selected.reason }}</p>
        <p v-if="notice" class="reason-notice">{{ notice }}</p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'
import { ask } from '@/api/endpoints/ask'
import AppIcon from './AppIcon.vue'
import FieldSelect from './FieldSelect.vue'
import { marketStyles, type MarketStyle } from '@/data/marketStyles'

const props = defineProps<{ market: string; purpose: 'copy' | 'image'; context?: string; disabled?: boolean }>()
const choice = defineModel<MarketStyle | undefined>()
const id = useId()
const options = computed(() => marketStyles(props.market, props.purpose))
const selected = computed(() => options.value.find(({ value }) => value === choice.value) ?? options.value[0])
const isPreset = computed(() => selected.value.value === options.value[0].value)
const pending = ref(false)
const answer = ref('')
const notice = ref('')
let request: AbortController | undefined

function resetReason(): void {
  request?.abort()
  request = undefined
  pending.value = false
  answer.value = ''
  notice.value = ''
}

watch([() => props.market, () => props.purpose, () => props.context, () => selected.value.value], resetReason, { flush: 'sync' })
onBeforeUnmount(resetReason)

async function explainStyle(): Promise<void> {
  if (pending.value || props.disabled) return
  const controller = new AbortController()
  request = controller
  pending.value = true
  notice.value = ''
  const purpose = props.purpose === 'copy' ? '上架文案' : '商品图'
  const context = props.context ? `，${props.context.slice(0, 36)}` : ''
  const question = `跨境电商${purpose}，面向${props.market}${context}，采用「${selected.value.label}」。请用两句中文解释具体好处和适用条件。只分析风格，不假定国家偏好、不引用未核实数据、不改风格。只输出纯文本。`
  try {
    const result = await ask(question, [], undefined, { signal: controller.signal })
    if (request !== controller) return
    const reason = typeof result?.answer === 'string' ? result.answer.trim() : ''
    if (result?.demo) notice.value = '当前为演示模式，已保留风格参考。配置文本模型后可使用 AI 解析。'
    else if (reason) answer.value = reason.slice(0, 400)
    else notice.value = '本次未收到解析，可再次尝试。'
  } catch {
    if (request === controller) notice.value = '暂时无法获取 AI 理由，可继续使用当前风格或重试。'
  } finally {
    if (request === controller) {
      request = undefined
      pending.value = false
    }
  }
}
</script>

<style scoped>
.market-style { display: grid; gap: var(--sp-1); min-width: 0; padding: var(--sp-3); }
label { color: var(--c-ink); font-weight: 650; }
p { margin: 0; color: var(--c-ink-2); }
.style-reason { display: grid; gap: var(--sp-1); margin-top: var(--sp-2); padding-top: var(--sp-2); border-top: 1px solid var(--c-line); }
.reason-header { display: flex; align-items: center; flex-wrap: wrap; justify-content: space-between; gap: var(--sp-1) var(--sp-2); }
.reason-header strong { color: var(--c-ink); font-weight: 650; }
.reason-button { min-height: 34px; padding: 0 var(--sp-2); }
.reason-copy { display: grid; gap: var(--sp-1); overflow-wrap: anywhere; white-space: pre-line; }
.reason-copy small { color: var(--c-primary); }
.reason-notice { font-size: var(--fs-small, 0.8125rem); }
</style>
