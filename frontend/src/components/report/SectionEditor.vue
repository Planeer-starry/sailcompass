<template>
  <dialog ref="panel" class="section-editor" aria-labelledby="editor-title" @cancel.prevent="cancel">
    <form id="report-rewrite-form" class="rewrite-form" @submit.prevent="submit">
      <header>
        <div>
          <h2 id="editor-title"><AppIcon name="edit" /> 编辑{{ STAGE_LABELS[section] }}正文</h2>
          <span v-if="version">基于 v{{ version }}</span>
        </div>
        <button class="icon" type="button" aria-label="关闭正文编辑" :disabled="busy" @click="cancel"><AppIcon name="close" /></button>
      </header>
      <div class="editor-content">
        <div class="manuscript">
          <div class="field-head">
            <label for="rewrite-instruction">编辑本段正文</label>
            <span>{{ draft.length.toLocaleString('zh-CN') }} 字符</span>
          </div>
          <textarea id="rewrite-instruction" ref="input" v-model="draft" class="rewrite-input" :readonly="busy"
            rows="14" autofocus spellcheck="false" @input="discarding = false; copyHint = ''"></textarea>
        </div>
        <aside aria-label="保存前检查">
          <div v-if="stale" class="conflict" role="alert">
            <h3><AppIcon name="alert" /> 当前版本已变化</h3>
            <p>已暂停保存，避免覆盖新内容。请先复制草稿，再刷新报告，比对最新正文后重新编辑。</p>
          </div>
          <p v-else-if="error" class="conflict" role="alert">{{ error }}</p>
          <div v-if="!stale && !changed" class="guide">
            <h3><AppIcon name="compare" /> 保存影响</h3>
            <p>修改正文后，这里会对照原稿，标出发生变化的规格与需要复核的段落。</p>
            <p>保存只会更新本段。旧核验不会自动应用到新版本。</p>
          </div>
          <RevisionImpactPreview v-if="!stale" :task-id="taskId" :section="section" :original="original"
            :draft="draft" @conflict="previewConflict = true" />
        </aside>
      </div>
      <div v-if="discarding" class="discard" role="alert">
        <p>草稿尚未保存，要放弃这些修改吗？</p>
        <button type="button" @click="discarding = false; input?.focus()">继续编辑</button>
        <button type="button" class="discard-confirm" @click="emit('close')">放弃修改</button>
      </div>
      <div v-else class="rewrite-actions">
        <button type="button" class="copy" @click="copyDraft"><AppIcon name="draft" /> 复制草稿</button>
        <small v-if="copyHint" role="status">{{ copyHint }}</small>
        <button type="button" :disabled="busy" @click="cancel">取消</button>
        <button type="submit" class="primary" :disabled="!changed || busy || stale">{{ busy ? '保存中…' : '保存正文' }}</button>
      </div>
    </form>
  </dialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'
import type { TaskSection } from '@/api/endpoints/tasks'
import { STAGE_LABELS } from '@/data/reportWorkflow'
import RevisionImpactPreview from './RevisionImpactPreview.vue'

const props = defineProps<{
  taskId: string; section: TaskSection; original: string; version?: number; busy: boolean; error: string; conflict: boolean
}>()
const emit = defineEmits<{ save: [content: string]; close: [] }>()
const panel = ref<HTMLDialogElement>()
const input = ref<HTMLTextAreaElement>()
const draft = ref(props.original)
const copyHint = ref('')
const discarding = ref(false)
const previewConflict = ref(false)
const stale = computed(() => props.conflict || previewConflict.value)
const changed = computed(() => Boolean(draft.value.trim()) && draft.value.trim() !== props.original.trim())

onMounted(() => {
  panel.value?.showModal()
  input.value?.focus()
})
onBeforeUnmount(() => panel.value?.close())

function cancel() {
  if (props.busy) return
  if (draft.value !== props.original) discarding.value = !discarding.value
  else emit('close')
}

function submit() {
  if (!changed.value || props.busy || stale.value || discarding.value) return
  emit('save', draft.value.trim())
}

async function copyDraft() {
  try {
    await navigator.clipboard.writeText(draft.value)
    copyHint.value = '草稿已复制'
  } catch {
    input.value?.focus()
    input.value?.select()
    copyHint.value = '已选中草稿，请手动复制'
  }
}
</script>

<style scoped>
.section-editor {
  width: min(1040px, calc(100vw - 32px)); max-width: none; max-height: calc(100dvh - 32px);
  padding: 0; margin: auto; border: 0; border-radius: 20px; background: var(--glacier-page);
  color: var(--glacier-ink); box-shadow: 0 30px 100px #04274440; overscroll-behavior: contain;
  font-size: 14px; line-height: 1.55; overflow-wrap: anywhere;
}
.section-editor::backdrop { background: rgb(6 33 58 / 52%); backdrop-filter: blur(3px); }
.rewrite-form { display: flex; flex-direction: column; max-height: calc(100dvh - 32px); }
header, header > div, h2, h3, .field-head, button, .rewrite-actions, .discard { display: flex; align-items: center; gap: 8px; }
header { padding: 11px 22px; justify-content: space-between; color: var(--c-white); background: var(--surface-night); }
header > div { flex-wrap: wrap; }
header span { font-size: 13px; color: var(--c-night-muted); margin-inline-start: 6px; }
h2, h3, p { margin: 0; }
h2 { font-size: 20px; line-height: 1.35; color: inherit; }
h2 .app-icon { color: var(--glacier-light); }
h3 { font-size: 16px; }
button {
  min-height: 40px; justify-content: center; border-radius: 10px; padding: 7px 14px; font: inherit; font-weight: 600;
  color: var(--c-primary); background: var(--c-white); border: 1px solid var(--c-selected-line); cursor: pointer;
}
button:disabled { cursor: not-allowed; background: var(--c-disabled); color: var(--c-ink-2); border-color: var(--c-line); }
button:hover:not(:disabled) { border-color: currentColor; }
button:focus-visible, textarea:focus-visible { outline: 2px solid var(--c-primary); outline-offset: 2px; }
button.icon { flex: none; width: 40px; padding: 0; color: var(--c-white); background: transparent; border-color: transparent; }
button.icon:focus-visible { outline-color: var(--c-white); }
.editor-content {
  min-height: 0; overflow-y: auto; overscroll-behavior: contain; display: grid; gap: 20px;
  grid-template-columns: minmax(0, 1.6fr) minmax(300px, 1fr); padding: 20px 24px; align-items: start;
}
.manuscript, aside { min-width: 0; }
.field-head { justify-content: space-between; margin-bottom: 9px; }
.field-head label { font-weight: 700; font-size: 15px; }
.field-head span, small { color: var(--c-ink-2); font-size: 13px; }
.rewrite-input {
  display: block; width: 100%; min-height: 125px; height: clamp(260px, 54dvh, 530px);
  margin: 0; resize: vertical; border: 1px solid var(--c-input-line); border-radius: 12px;
  background: var(--c-white); color: var(--glacier-ink); padding: 14px 16px; font: inherit; font-size: 15px; line-height: 1.7;
}
.guide, .conflict, aside :deep(.revision-impact) {
  border: 1px solid var(--c-selected-line); padding: 16px; border-radius: 14px; background: var(--c-white);
  font-size: 14px; line-height: 1.6;
}
.guide p, .conflict p { margin-top: 10px; }
.guide p { color: var(--c-ink-2); }
.conflict { color: var(--c-red); background: var(--c-red-bg); border-color: transparent; }
aside :deep(.impact-heading strong) { font-size: 16px; }
aside :deep(.changes li) { padding: 8px 10px; border-radius: 8px; background: var(--glacier-wash); margin: 7px 0; }
aside :deep(.changes li:has(.conflict)) { background: var(--c-yellow-bg); }
aside :deep(.changes ins) { font-size: 15px; color: var(--c-rail); }
aside :deep(.impact-next) { color: var(--c-ink-2); }
.rewrite-actions, .discard {
  background: var(--c-white); border-top: 1px solid var(--c-line); flex-wrap: wrap; justify-content: flex-end;
  padding: 12px 22px; flex: none;
}
button.copy { border-color: transparent; margin-inline-end: auto; padding-inline: 3px; }
.primary:not(:disabled) { background: var(--c-rail); color: var(--c-white); }
.discard p { margin-inline-end: auto; font-weight: 600; }
.discard-confirm { background: var(--c-red-bg); color: var(--c-red); border-color: transparent; }
@media (max-width: 780px) {
  .section-editor { width: calc(100vw - 20px); border-radius: 16px; }
  .section-editor, .rewrite-form { max-height: calc(100dvh - 20px); }
  header { padding: 8px 14px; }
  h2 { font-size: 17px; }
  header span { margin-inline-start: 0; }
  .editor-content { padding: 14px; grid-template-columns: minmax(0, 1fr); gap: 13px; }
  .rewrite-input { font-size: 16px; height: clamp(140px, 30dvh, 280px); padding: 9px 11px; line-height: 1.55; }
  .guide, .conflict, aside :deep(.revision-impact) { padding: 12px; font-size: 13px; }
  .rewrite-actions, .discard { gap: 6px; padding: 9px 12px; }
  button { min-height: 44px; font-size: 13px; padding: 6px 10px; }
  small { order: 3; width: 100%; }
}
</style>
