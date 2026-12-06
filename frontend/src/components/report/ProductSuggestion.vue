<template>
  <button type="button" class="action-button" aria-haspopup="dialog" @click="show">提建议</button>
  <dialog ref="dialog" class="suggestion-dialog" :aria-labelledby="titleId" @cancel.prevent="close">
    <h2 :id="titleId">给出海罗盘提建议</h2>
    <div v-if="submitted" class="suggestion-body">
      <p role="status" tabindex="-1" ref="confirmation">建议已提交，感谢你的建议。</p>
      <button type="button" class="action-button suggestion-primary" @click="close">完成</button>
    </div>
    <form v-else class="suggestion-body" @submit.prevent="submitSuggestion">
      <fieldset :disabled="pending">
        <legend>建议类型</legend>
        <div class="suggestion-options">
          <label><input v-model="category" type="radio" name="suggestion-category" value="feature" /> 功能建议</label>
          <label><input v-model="category" type="radio" name="suggestion-category" value="experience" /> 体验改进</label>
          <label><input v-model="category" type="radio" name="suggestion-category" value="other" /> 其他</label>
        </div>
      </fieldset>
      <label :for="contentId">具体建议</label>
      <textarea :id="contentId" ref="contentInput" v-model="content" rows="4" maxlength="800" required
        :disabled="pending" placeholder="你希望新增或改进什么？" />
      <p v-if="error" class="suggestion-error" role="alert">{{ error }}</p>
      <div class="suggestion-actions">
        <button type="button" class="action-button" :disabled="pending" @click="close">取消</button>
        <button type="submit" class="action-button suggestion-primary" :disabled="!content.trim() || pending">
          {{ pending ? '提交中…' : '提交建议' }}
        </button>
      </div>
    </form>
  </dialog>
</template>

<script setup lang="ts">
import { nextTick, ref, useId } from 'vue'
import { submitProductSuggestion, type ProductSuggestionPayload } from '@/api/endpoints/suggestions'
import { useFeedbackSubmission } from '@/composables/useFeedbackSubmission'

const titleId = useId()
const contentId = useId()
const dialog = ref<HTMLDialogElement>()
const contentInput = ref<HTMLTextAreaElement>()
const confirmation = ref<HTMLElement>()
const category = ref<ProductSuggestionPayload['category']>('feature')
const content = ref('')
const { pending, submitted, error, submit, reset } = useFeedbackSubmission<ProductSuggestionPayload>(submitProductSuggestion)

async function show() {
  if (!dialog.value || dialog.value.open) return
  if (submitted.value) {
    content.value = ''
    category.value = 'feature'
    reset()
  }
  dialog.value.showModal()
  await nextTick()
  contentInput.value?.focus()
}

function close() {
  if (!pending.value) dialog.value?.close()
}

async function submitSuggestion() {
  const text = content.value.trim()
  if (!text) return
  await submit({ category: category.value, content: text })
  if (submitted.value) {
    await nextTick()
    confirmation.value?.focus()
  }
}
</script>

<style scoped>
.suggestion-dialog {
  box-sizing: border-box;
  width: min(460px, calc(100% - 32px));
  max-height: calc(100dvh - 32px);
  padding: var(--sp-5);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
  color: var(--c-ink);
  box-shadow: var(--shadow-panel);
}
.suggestion-dialog::backdrop { background: var(--c-overlay, #102c4c66); }
.suggestion-dialog h2 { margin: 0 0 var(--sp-4); font-size: var(--fs-section); }
.suggestion-body { display: grid; gap: var(--sp-2); }
.suggestion-body p { margin: 0; overflow-wrap: anywhere; }
fieldset { margin: 0 0 var(--sp-2); min-width: 0; padding: 0; border: 0; }
legend { margin-bottom: var(--sp-2); padding: 0; }
.suggestion-options, .suggestion-actions { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.suggestion-options label {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-1);
  min-height: var(--h-control);
  padding-inline: var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  cursor: pointer;
}
.suggestion-options label:has(:checked) { background: var(--c-selected); border-color: var(--c-primary); }
.suggestion-options input { accent-color: var(--c-primary); }
textarea {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font: inherit;
  resize: vertical;
}
textarea:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.suggestion-actions { justify-content: flex-end; }
.suggestion-primary { justify-self: end; }
.suggestion-primary:not(:disabled) { background: var(--c-primary); color: var(--c-card); }
.suggestion-error { color: var(--c-red); }
</style>
