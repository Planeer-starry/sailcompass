<template>
  <details class="document-import" @toggle="open = ($event.currentTarget as HTMLDetailsElement).open">
    <summary><AppIcon name="camera" /> 拍摄文档识别原文</summary>
    <div class="document-content">
      <p class="hint">拍摄说明书、标签或纸质表格。请让整页入镜，避开反光。</p>
      <PhotoPicker v-if="open" v-model="photo" photo-label="文档" />
      <div v-if="photo" class="actions">
        <button type="button" class="photo-action primary" :disabled="busy || disabled" @click="run">
          {{ busy ? '正在识别原文…' : result ? '重新识别原文' : '识别原文' }}
        </button>
        <button v-if="busy" type="button" class="photo-action" @click="cancel">取消识别</button>
      </div>
      <p v-if="busy" class="hint" role="status">正在读取照片中的文字…</p>
      <p v-if="error" class="problem" role="alert">{{ error }}</p>
      <p v-if="result && !recognized" class="problem" role="alert">没有识别到文字，请换一张更清晰的照片。</p>

      <section v-if="recognized && result" class="document-review" aria-label="识别原文核对">
        <ul v-if="warnings.length" class="warnings">
          <li v-for="(warning, index) in warnings" :key="index">{{ warning }}</li>
        </ul>
        <p v-if="result.demo" class="warnings">演示识别结果，示例文字供流程预览。</p>
        <label for="tr-ocr-review">核对并编辑识别原文</label>
        <textarea id="tr-ocr-review" ref="reviewInput" v-model="review" rows="5" dir="auto" />
        <p v-if="tooLong" class="problem" role="alert">追加后原文会超过 12,000 字，请先缩短内容。</p>
        <div class="actions">
          <button type="button" class="photo-action primary" :disabled="!review.trim() || tooLong || disabled" @click="apply">
            {{ original.trim() ? '追加到原文' : '写入原文' }}
          </button>
          <button type="button" class="photo-action" @click="discard">丢弃识别结果</button>
        </div>
      </section>
      <p v-if="notice" class="notice" role="status">{{ notice }}</p>
    </div>
  </details>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { MAX_TRANSLATION_SOURCE, recognizeDocument } from '@/api/endpoints/photoIntake'
import AppIcon from '@/components/common/AppIcon.vue'
import PhotoPicker from '@/components/common/PhotoPicker.vue'
import { usePhotoRecognition } from '@/composables/usePhotoRecognition'

const props = defineProps<{ original: string; disabled: boolean }>()
const emit = defineEmits<{ apply: [source: string] }>()
const open = ref(false)
const review = ref('')
const notice = ref('')
const reviewInput = ref<HTMLTextAreaElement>()
const { photo, result, busy, error, run, cancel } = usePhotoRecognition(
  recognizeDocument, '当前服务尚未开通文档识别。可在下方手动输入原文。', '文档',
)
const recognized = computed(() => typeof result.value?.text === 'string' ? result.value.text.trim() : '')
const warnings = computed(() => Array.isArray(result.value?.warnings) ? result.value.warnings.filter((item) => typeof item === 'string' && item.trim()) : [])
const composed = computed(() => [props.original.trimEnd(), review.value.trim()].filter((text) => text.trim()).join('\n\n'))
const tooLong = computed(() => Array.from(composed.value.trim()).length > MAX_TRANSLATION_SOURCE)

watch(recognized, (value) => {
  review.value = value
  if (value && open.value) void nextTick(() => reviewInput.value?.focus())
})
watch(photo, (file) => { if (file) notice.value = '' })

function discard(): void {
  result.value = null
  review.value = ''
}

function apply(): void {
  if (!review.value.trim() || tooLong.value || props.disabled) return
  emit('apply', composed.value)
  photo.value = null
  notice.value = '已写入原文。选择目标语言后即可翻译，也可以继续拍摄下一页。'
}
</script>

<style scoped>
.document-import { min-width: 0; border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-bg); }
summary { padding: 0 var(--sp-3); line-height: var(--h-control); color: var(--c-primary); font-weight: 700; cursor: pointer; border-radius: var(--r-control); }
summary .app-icon { margin-inline: var(--sp-1); }
.document-content, .document-review { display: grid; gap: var(--sp-2); min-width: 0; }
.document-content { padding: 0 var(--sp-3) var(--sp-3); }
.document-review { border-top: 1px solid var(--c-line); padding-top: var(--sp-2); }
.hint, .problem, .notice, .warnings { margin: 0; overflow-wrap: anywhere; }
.hint { color: var(--c-ink-2); }
.problem { color: var(--c-red); }
.notice { color: var(--c-green); }
.warnings { padding: var(--sp-2) var(--sp-3); border-radius: var(--r-control); color: var(--c-yellow); background: var(--c-yellow-bg); }
ul.warnings { padding-inline-start: var(--sp-8); }
label { font-weight: 650; }
textarea { width: 100%; min-width: 0; padding: var(--sp-2); resize: vertical; border: 1px solid var(--c-input-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-ink); font: inherit; }
.actions { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.photo-action { min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); color: var(--c-ink); background: var(--c-card); font: inherit; cursor: pointer; }
.primary { color: var(--c-card); background: var(--c-primary); border-color: var(--c-primary); font-weight: 650; }
.photo-action:hover:not(:disabled) { border-color: var(--c-primary); }
.primary:hover:not(:disabled) { background: var(--c-primary-hover); }
.photo-action:disabled { background: var(--c-disabled); color: var(--c-ink-2); border-color: var(--c-line); cursor: default; }
summary:focus-visible, textarea:focus-visible, .photo-action:focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
