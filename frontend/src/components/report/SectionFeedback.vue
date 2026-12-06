<template>
  <div class="section-feedback">
    <div class="feedback-actions">
      <p v-if="submitted" class="feedback-status" role="status">反馈已提交，感谢你的建议。</p>
      <button v-else-if="!unavailable" type="button" class="action-button" :aria-expanded="open" :disabled="pending" @click="open = !open">
        {{ open ? '收起反馈' : '反馈本段' }}
      </button>
      <slot name="product-suggestion" />
    </div>
    <form v-if="open && !submitted && !unavailable" class="feedback-form" @submit.prevent="submit">
      <fieldset :disabled="pending">
        <legend>这段内容对你有帮助吗？</legend>
        <div class="feedback-options">
          <label><input v-model="rating" type="radio" name="section-feedback-rating" value="helpful" /> 有帮助</label>
          <label><input v-model="rating" type="radio" name="section-feedback-rating" value="needs_improvement" /> 有待改进</label>
        </div>
        <label class="feedback-label" for="feedback-comment">补充说明（选填）</label>
        <textarea id="feedback-comment" v-model="comment" rows="3" maxlength="500"
          placeholder="例如：产品参数有误，或希望补充某个市场的数据" />
      </fieldset>
      <p v-if="error" class="feedback-error" role="alert">{{ error }}</p>
      <button type="submit" class="action-button feedback-submit" :disabled="!rating || pending">
        {{ pending ? '提交中…' : '提交反馈' }}
      </button>
    </form>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { submitSectionFeedback, type SectionFeedback } from '@/api/endpoints/sections'
import type { TaskSection } from '@/api/endpoints/tasks'
import { useFeedbackSubmission } from '@/composables/useFeedbackSubmission'

const props = defineProps<{ taskId: string; section: TaskSection; unavailable?: boolean }>()
const open = ref(false)
const rating = ref<SectionFeedback['rating']>()
const comment = ref('')
const { pending, submitted, error, submit: send } = useFeedbackSubmission<Omit<SectionFeedback, 'submission_id'>>(
  (payload, signal) => submitSectionFeedback(props.taskId, props.section, payload, signal),
)

function submit() {
  if (rating.value && !props.unavailable) void send({ rating: rating.value, comment: comment.value.trim() })
}
</script>

<style scoped>
.section-feedback {
  border-block-start: 1px solid var(--c-line);
  padding-block-start: var(--sp-3);
}

.feedback-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }

.feedback-form,
fieldset {
  display: grid;
  gap: var(--sp-2);
  min-width: 0;
}

.feedback-form { margin-block-start: var(--sp-3); }
fieldset { margin: 0; padding: 0; border: 0; }
legend, .feedback-label, .feedback-status, .feedback-error {
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}
legend { padding: 0; margin-block-end: var(--sp-2); font-weight: 600; }
.feedback-options { display: flex; gap: var(--sp-2); flex-wrap: wrap; }
.feedback-options label {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-1);
  min-height: var(--h-control);
  padding-inline: var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  font-size: var(--fs-body);
  cursor: pointer;
}
.feedback-options label:has(:checked) { background: var(--c-selected); border-color: var(--c-primary); }
.feedback-options input { accent-color: var(--c-primary); }
textarea {
  box-sizing: border-box;
  width: 100%;
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font: inherit;
  font-size: var(--fs-body);
  resize: vertical;
}
textarea:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.feedback-submit { justify-self: end; }
.feedback-status, .feedback-error { margin: 0; overflow-wrap: anywhere; }
.feedback-status { color: var(--c-ink-2); }
.feedback-error { color: var(--c-red); }
</style>
