<template>
  <section v-if="loading || error || result" class="revision-impact" aria-label="保存影响预览"
    aria-live="polite" :aria-busy="loading" :data-kind="result?.kind">
    <div class="impact-heading">
      <strong>保存影响</strong>
      <span v-if="result">对比 v{{ result.current_version }}</span>
    </div>
    <p v-if="loading">正在比对草稿，尚未保存…</p>
    <template v-else-if="error">
      <p>{{ error }}</p>
      <button v-if="!conflict" type="button" class="retry" @click="retry++">重新比对</button>
    </template>
    <template v-else-if="result">
      <p class="impact-reason">{{ result.reason }}</p>
      <ul v-if="result.changes.length" class="changes">
        <li v-for="change in result.changes" :key="change.field">
          <strong>{{ change.label }}：</strong>
          <del>{{ change.before }}</del> → <ins>{{ change.after }}</ins>
          <span v-if="change.conflict" class="conflict">与提交资料（{{ change.submitted }}）不一致</span>
        </li>
      </ul>
      <dl>
        <div v-if="result.reused.length"><dt>沿用正文</dt><dd>{{ names(result.reused) }}</dd></div>
        <div v-if="result.needs_review.length"><dt>待复核</dt><dd>{{ names(result.needs_review) }}</dd></div>
      </dl>
      <p class="impact-next">{{ result.next_step }}</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { ApiError } from '@/api/client'
import { previewRevisionImpact, type RevisionImpact } from '@/api/endpoints/revisionImpact'
import type { TaskSection } from '@/api/endpoints/tasks'
import { STAGE_LABELS } from '@/data/reportWorkflow'

const props = defineProps<{ taskId: string; section: TaskSection; original: string; draft: string }>()
const emit = defineEmits<{ conflict: [] }>()
const result = ref<RevisionImpact | null>(null)
const loading = ref(false)
const error = ref('')
const conflict = ref(false)
const retry = ref(0)
const names = (sections: TaskSection[]) => sections.map(key => STAGE_LABELS[key]).join('、')

// Compare exactly what the existing direct-edit form would submit. Never submit or change the gate here.
watch(() => [props.taskId, props.section, props.original, props.draft, retry.value] as const,
  ([taskId, section, original, draft], _, onCleanup) => {
    result.value = null
    loading.value = false
    error.value = ''
    conflict.value = false
    const content = draft.trim()
    if (!taskId || !content || content === original.trim() || section === 'quality' || section === 'compliance') return
    const controller = new AbortController()
    const timer = window.setTimeout(async () => {
      loading.value = true
      try {
        const impact = await previewRevisionImpact(taskId, section, original, content, controller.signal)
        if (controller.signal.aborted) return
        if (impact.section !== section || !Array.isArray(impact.changes)
          || !Array.isArray(impact.needs_review) || !Array.isArray(impact.reused)) throw new Error('Invalid preview')
        result.value = impact
      } catch (cause) {
        if (controller.signal.aborted) return
        conflict.value = cause instanceof ApiError && cause.status === 409
        if (conflict.value) emit('conflict')
        error.value = conflict.value
          ? '当前版本或执行状态已变化。请先复制草稿，刷新报告后再比对。'
          : '暂时无法预览。保存后仍需重新核验，预览不会替你处理风险。'
      } finally {
        if (!controller.signal.aborted) loading.value = false
      }
    }, 350)
    onCleanup(() => {
      window.clearTimeout(timer)
      controller.abort()
    })
  }, { immediate: true })
</script>

<style scoped>
.revision-impact {
  min-width: 0;
  padding: 11px 12px;
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--bento-tint);
  color: var(--c-ink);
  font-size: 13px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}
.impact-heading { display: flex; justify-content: space-between; gap: 8px; color: var(--c-rail); }
.impact-heading span, .revision-impact dt, .changes del { color: var(--c-ink-2); }
.revision-impact p { margin: 5px 0 0; }
.changes { padding: 0; list-style: none; margin: 5px 0; }
.changes li { padding: 3px 0; }
.changes ins { text-decoration: none; font-weight: 650; }
.conflict { display: block; color: var(--c-yellow); font-weight: 600; }
.revision-impact dl, .revision-impact dd { margin: 0; }
.revision-impact dl > div { display: grid; grid-template-columns: 4.5em 1fr; margin-top: 4px; }
.revision-impact .impact-next { border-top: 1px solid var(--c-line); padding-top: 7px; margin-top: 8px; }
.retry { border: 0; background: none; padding: 5px 0; color: var(--c-primary); cursor: pointer; font: inherit; }
.retry:hover { text-decoration: underline; }
</style>
