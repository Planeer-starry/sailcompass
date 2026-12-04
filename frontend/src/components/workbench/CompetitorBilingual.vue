<template>
  <section class="bilingual bento-inset" aria-label="商品中英对照">
    <button type="button" class="action-button" :disabled="!source || pending" :aria-expanded="visible"
      :aria-controls="panelId" @click="toggle">
      <AppIcon name="translate" />
      {{ pending ? '正在翻译…' : visible && result ? '收起中英对照' : result ? '查看中英对照' : '生成中英对照' }}
    </button>
    <div v-show="visible" :id="panelId" :aria-busy="pending">
      <p v-if="feedback" :role="failed ? 'alert' : 'status'">{{ feedback }}</p>
      <div v-if="result" class="bilingual-columns">
        <section lang="zh-CN">
          <h4>中文</h4>
          <MarkdownView :content="result.zh" compact />
        </section>
        <section lang="en">
          <h4>English</h4>
          <MarkdownView :content="result.body" compact />
        </section>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'
import { competitorRequestError } from '@/api/endpoints/competitors'
import { translate } from '@/api/endpoints/translate'
import AppIcon from '@/components/common/AppIcon.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import type { ProductDraft } from '@/data/competitorProducts'
import { parseTranslationSections, type TranslationSection } from '@/data/translationSections'

const props = defineProps<{ product: ProductDraft }>()
const panelId = useId()
const visible = ref(false)
const pending = ref(false)
const failed = ref(false)
const feedback = ref('')
const result = ref<TranslationSection>()
let request: AbortController | undefined

const source = computed(() => [
  ['商品名称', props.product.name],
  ['核心规格', props.product.specs],
  ['主要卖点', props.product.sellingPoints],
].flatMap(([label, value]) => value.trim() ? [label + '：' + value.trim()] : []).join('\n\n'))

function reset(): void {
  request?.abort()
  request = undefined
  visible.value = false
  pending.value = false
  failed.value = false
  feedback.value = ''
  result.value = undefined
}

async function toggle(): Promise<void> {
  if (!source.value || pending.value) return
  if (result.value) {
    visible.value = !visible.value
    return
  }
  const controller = new AbortController()
  request = controller
  visible.value = true
  pending.value = true
  failed.value = false
  feedback.value = ''
  try {
    const response = await translate(source.value, '商品资料', ['English'],
      '逐项保留商品名称、核心规格和主要卖点的结构。保留品牌、型号、数字和单位。', undefined, undefined, controller.signal)
    if (request !== controller) return
    if (response.demo) {
      feedback.value = '演示模式暂未提供可核对的中英译文。'
      return
    }
    const section = parseTranslationSections(response.translation ?? '')
      .find(({ lang }) => /^(English|英语|英文)$/i.test(lang))
    if (!section?.body || !section.zh) {
      failed.value = true
      feedback.value = '未返回完整的中英对照，请重试。'
      return
    }
    result.value = section
  } catch (error) {
    if (request !== controller) return
    failed.value = true
    feedback.value = competitorRequestError(error, '中英对照', '请稍后重试。')
  } finally {
    if (request === controller) {
      request = undefined
      pending.value = false
    }
  }
}

watch(source, reset)
onBeforeUnmount(() => request?.abort())
</script>

<style scoped>
.bilingual { display: grid; gap: var(--sp-2); padding: var(--sp-3); }
.bilingual > button { justify-self: start; }
.bilingual-columns { display: grid; gap: var(--sp-2); grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr)); }
.bilingual-columns section { min-width: 0; }
h4 { margin: 0 0 var(--sp-1); color: var(--c-primary); }
p { margin: 0; color: var(--c-ink-2); }
p[role="alert"] { color: var(--c-red); }
</style>
