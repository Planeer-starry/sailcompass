<template>
  <slot v-if="showLauncher" name="trigger" :show="show"><button type="button" class="action-button" aria-haspopup="dialog" @click="show">
    <AppIcon name="chat" />
    提建议
  </button></slot>
  <Teleport to="body">
  <dialog ref="dialog" class="suggestion-dialog" :aria-labelledby="titleId" @cancel.prevent="close" @close="emit('close')">
    <header class="suggestion-header">
      <span class="suggestion-icon"><AppIcon name="chat" /></span>
      <h2 :id="titleId">给出海罗盘提建议</h2>
      <button type="button" class="action-button suggestion-close" aria-label="关闭建议弹窗" :disabled="pending"
        autofocus @click="close">
        <AppIcon name="close" />
      </button>
    </header>
    <div v-if="submitted">
      <div class="suggestion-success" role="status" tabindex="-1" ref="confirmation">
        <span class="suggestion-success-icon"><AppIcon name="check" /></span>
        <div>
          <strong>建议已提交</strong>
          <p>感谢你帮助我们改进出海罗盘。</p>
        </div>
      </div>
      <footer class="suggestion-actions">
        <button type="button" class="action-button action-button--primary" @click="close">完成</button>
      </footer>
    </div>
    <form v-else @submit.prevent="submitSuggestion">
      <div class="suggestion-body">
        <fieldset :disabled="pending">
          <legend>建议类型</legend>
          <div class="suggestion-options">
            <label><input v-model="category" type="radio" name="suggestion-category" value="feature" /> 功能建议</label>
            <label><input v-model="category" type="radio" name="suggestion-category" value="experience" /> 体验改进</label>
            <label><input v-model="category" type="radio" name="suggestion-category" value="other" /> 其他</label>
          </div>
        </fieldset>
        <div class="suggestion-field">
          <label :for="contentId">具体建议</label>
          <textarea :id="contentId" v-model="content" data-field-part rows="4" :maxlength="suggestionLimit" required
            :disabled="pending" :aria-describedby="counterId" placeholder="你希望新增或改进什么？" />
          <span :id="counterId" class="suggestion-count">{{ content.length }} / {{ suggestionLimit }}</span>
        </div>
        <p v-if="error" class="suggestion-error" role="alert">{{ error }}</p>
      </div>
      <footer class="suggestion-actions">
        <button type="button" class="action-button" :disabled="pending" @click="close">取消</button>
        <button type="submit" class="action-button action-button--primary" :disabled="!content.trim() || pending">
          <AppIcon v-if="!pending" name="arrow" />
          {{ pending ? '提交中…' : '提交建议' }}
        </button>
      </footer>
    </form>
  </dialog>
  </Teleport>
</template>

<script setup lang="ts">
import { nextTick, ref, useId } from 'vue'
import { submitProductSuggestion, type ProductSuggestionPayload } from '@/api/endpoints/suggestions'
import AppIcon from '@/components/common/AppIcon.vue'
import { useFeedbackSubmission } from '@/composables/useFeedbackSubmission'

const suggestionLimit = 800
withDefaults(defineProps<{ showLauncher?: boolean }>(), { showLauncher: true })
const emit = defineEmits<{ close: [] }>()
const titleId = useId()
const contentId = useId()
const counterId = useId()
const dialog = ref<HTMLDialogElement>()
const confirmation = ref<HTMLElement>()
const category = ref<ProductSuggestionPayload['category']>('feature')
const content = ref('')
const { pending, submitted, error, submit, reset } = useFeedbackSubmission<ProductSuggestionPayload>(submitProductSuggestion)

function show() {
  if (!dialog.value || dialog.value.open) return
  if (submitted.value) {
    content.value = ''
    category.value = 'feature'
    reset()
  }
  dialog.value.showModal()
}
defineExpose({ show })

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
  --suggestion-padding: clamp(16px, 5vw, 24px);
  box-sizing: border-box;
  inline-size: min(500px, calc(100% - 24px));
  max-inline-size: none;
  max-block-size: calc(100dvh - 24px);
  margin: auto;
  padding: 0;
  overflow-x: hidden;
  overflow-y: auto;
  overscroll-behavior: contain;
  border: var(--bento-border);
  border-radius: 22px;
  background: var(--c-card);
  color: var(--c-ink);
  box-shadow: var(--shadow-panel);
}

.suggestion-dialog::backdrop { background: rgb(14 43 83 / 34%); }
.suggestion-header,
.suggestion-success {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  padding: var(--suggestion-padding);
}
.suggestion-header {
  border-block-end: 1px solid var(--c-line);
  background: var(--surface-day);
}
.suggestion-header h2 {
  flex: 1;
  min-inline-size: 0;
  margin: 0;
  font-size: var(--fs-section);
  line-height: var(--lh-section);
  overflow-wrap: anywhere;
}
.suggestion-icon, .suggestion-success-icon {
  display: grid;
  place-items: center;
  flex: none;
  inline-size: var(--h-control);
  block-size: var(--h-control);
  border-radius: var(--r-control);
  background: var(--c-selected);
  color: var(--c-primary);
}
.suggestion-close {
  flex: none;
  inline-size: var(--h-control);
  padding: 0;
}
.suggestion-body {
  display: grid;
  gap: var(--sp-4);
  padding: var(--suggestion-padding);
}
fieldset { margin: 0; min-inline-size: 0; padding: 0; border: 0; }
legend { margin-block-end: var(--sp-2); padding: 0; }
legend, .suggestion-field label { font-size: var(--fs-body); font-weight: 600; }
.suggestion-options, .suggestion-actions { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.suggestion-options label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: var(--h-control);
  padding-inline: var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: 999px;
  background: var(--c-card);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  cursor: pointer;
}
.suggestion-options label:has(:checked) {
  border-color: var(--c-selected-line);
  background: var(--c-selected);
  color: var(--c-primary);
}
.suggestion-options input { margin: 0; accent-color: var(--c-primary); }
.suggestion-field { display: grid; gap: var(--sp-2); min-inline-size: 0; }
.suggestion-field textarea {
  box-sizing: border-box;
  inline-size: 100%;
  min-inline-size: 0;
  max-inline-size: 100%;
  padding: var(--sp-3);
  border: 1px solid var(--c-selected-line);
  border-radius: var(--r-control);
  background: #fff;
  color: var(--c-ink);
  font: inherit;
  line-height: var(--lh-body);
  resize: vertical;
}
.suggestion-field textarea:focus-visible {
  outline: none;
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px var(--c-selected);
}
.suggestion-field textarea:disabled { background: var(--c-disabled); }
.suggestion-field textarea::placeholder, .suggestion-count { color: var(--c-ink-2); }
.suggestion-count { justify-self: end; font-size: 12px; font-variant-numeric: tabular-nums; }
.suggestion-actions {
  justify-content: flex-end;
  padding: var(--sp-3) var(--suggestion-padding);
  border-block-start: 1px solid var(--c-line);
  background: var(--surface-day);
}
.suggestion-success-icon { background: var(--c-green-bg); color: var(--c-green); }
.suggestion-success p {
  margin: var(--sp-1) 0 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}
.suggestion-error {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
  overflow-wrap: anywhere;
}

@media (max-width: 360px) {
  .suggestion-header { gap: var(--sp-2); }
  .suggestion-icon { inline-size: 36px; block-size: 36px; }
  .suggestion-options { gap: 6px; }
  .suggestion-options label { gap: var(--sp-1); padding-inline: 5px; }
}

@media (prefers-reduced-motion: no-preference) {
  .suggestion-dialog[open] { animation: suggestion-arrive var(--motion-enter) both; }
  .suggestion-dialog[open]::backdrop { animation: suggestion-backdrop var(--motion-fast) both; }
}
@keyframes suggestion-arrive {
  from { opacity: 0; transform: translateY(10px) scale(.98); }
  to { opacity: 1; transform: none; }
}
@keyframes suggestion-backdrop { from { opacity: 0; } to { opacity: 1; } }
</style>
