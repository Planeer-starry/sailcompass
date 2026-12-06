<template>
  <div class="photo-picker">
    <div v-if="modelValue && !cameraOnly" class="selected-photo">
      <img v-if="preview" :src="preview" :alt="photoLabel + '预览'" />
      <AppIcon v-else name="image" />
      <div class="photo-meta">
        <strong :title="modelValue.name">{{ modelValue.name }}</strong>
        <span>{{ fileSize }}</span>
      </div>
      <button type="button" class="photo-button remove-photo" aria-label="移除照片" @click="removePhoto">
        <AppIcon name="close" />
      </button>
    </div>

    <div class="photo-actions">
      <button ref="takeButton" type="button" class="photo-button photo-button--camera" :disabled="disabled || opening || Boolean(stream)" @click="openCamera">
        <AppIcon name="camera" /> {{ opening ? '正在打开相机…' : modelValue ? '重新拍摄' : '拍摄' + photoLabel }}
      </button>
    </div>
    <input ref="captureInput" type="file" accept="image/jpeg,image/png,.jpg,.jpeg,.png" capture="environment" :disabled="disabled" hidden @change="onChoose" />
    <FileDrop v-if="!cameraOnly" :accept="imageFileTypes" :title="'拖入' + photoLabel + '照片'" :max-bytes="MAX_BYTES"
      :button-label="modelValue ? '更换照片' : '选择照片'" :disabled="disabled" :read="acceptPhoto" />

    <div v-if="opening || stream" class="camera-panel">
      <video v-if="stream" ref="video" autoplay playsinline muted :aria-label="photoLabel + '拍摄预览'" />
      <p v-if="opening" class="photo-hint" role="status">请允许浏览器访问相机。</p>
      <div class="photo-actions">
        <button v-if="stream" type="button" class="photo-button photo-button--camera" :disabled="!cameraReady || snapping" @click="takePhoto">
          <AppIcon name="camera" /> 拍下照片
        </button>
        <button type="button" class="photo-button" @click="closeCamera(true)">关闭相机</button>
      </div>
    </div>

    <p v-if="!modelValue && !cameraOnly" class="photo-hint">JPG 或 PNG，最大 20 MB</p>
    <p v-if="error" class="photo-error" role="alert">{{ error }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import FileDrop from './FileDrop.vue'
import { imageFileTypes } from '@/api/endpoints/fileIntake'

const props = defineProps<{ modelValue: File | null; photoLabel: string; cameraOnly?: boolean; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [file: File | null] }>()

const MAX_BYTES = 20 * 1024 * 1024
const captureInput = ref<HTMLInputElement>()
const takeButton = ref<HTMLButtonElement>()
const video = ref<HTMLVideoElement>()
const preview = ref('')
const stream = shallowRef<MediaStream>()
const error = ref('')
const opening = ref(false)
const cameraReady = ref(false)
const snapping = ref(false)
let cameraAttempt = 0

const fileSize = computed(() => {
  const size = props.modelValue?.size ?? 0
  return size >= 1024 * 1024 ? `${(size / (1024 * 1024)).toFixed(1)} MB` : `${Math.max(1, Math.round(size / 1024))} KB`
})

function clearPreview(): void {
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
}

watch(() => props.modelValue, (file) => {
  clearPreview()
  if (file && !props.cameraOnly && typeof URL.createObjectURL === 'function') preview.value = URL.createObjectURL(file)
}, { immediate: true })

function closeCamera(refocus = false): void {
  cameraAttempt += 1
  stream.value?.getTracks().forEach((track) => track.stop())
  stream.value = undefined
  opening.value = false
  cameraReady.value = false
  snapping.value = false
  if (refocus) void nextTick(() => takeButton.value?.focus())
}

watch(() => props.disabled, (disabled) => {
  if (disabled) closeCamera()
})

function acceptPhoto(file: File): void {
  error.value = ''
  const type = file.type || (/\.jpe?g$/i.test(file.name) ? 'image/jpeg' : /\.png$/i.test(file.name) ? 'image/png' : '')
  if (!['image/jpeg', 'image/png'].includes(type)) {
    error.value = '请选择 JPG 或 PNG 格式的照片。'
    return
  }
  if (!file.size || file.size > MAX_BYTES) {
    error.value = file.size ? '照片超过 20 MB，请压缩后重试。' : '照片内容为空，请重新选择。'
    return
  }
  closeCamera()
  emit('update:modelValue', file.type ? file : new File([file], file.name, { type }))
}

function onChoose(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) acceptPhoto(file)
  input.value = ''
}

function removePhoto(): void {
  closeCamera()
  error.value = ''
  emit('update:modelValue', null)
  void nextTick(() => takeButton.value?.focus())
}

async function openCamera(): Promise<void> {
  error.value = ''
  if (!navigator.mediaDevices?.getUserMedia || window.matchMedia?.('(pointer: coarse)').matches) {
    captureInput.value?.click()
    return
  }
  const attempt = ++cameraAttempt
  opening.value = true
  try {
    const camera = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } },
      audio: false,
    })
    if (attempt !== cameraAttempt) {
      camera.getTracks().forEach((track) => track.stop())
      return
    }
    stream.value = camera
    opening.value = false
    await nextTick()
    if (attempt !== cameraAttempt || !video.value) return
    video.value.srcObject = camera
    await video.value.play()
    if (attempt === cameraAttempt) cameraReady.value = true
  } catch {
    if (attempt !== cameraAttempt) return
    closeCamera(true)
    error.value = '无法打开相机。请检查设备和浏览器权限，或选择已有照片。'
  }
}

function takePhoto(): void {
  const frame = video.value
  if (!frame?.videoWidth || !frame.videoHeight || snapping.value) return
  const canvas = document.createElement('canvas')
  canvas.width = frame.videoWidth
  canvas.height = frame.videoHeight
  const context = canvas.getContext('2d')
  if (!context) {
    error.value = '无法保存相机画面，请选择已有照片。'
    return
  }
  const attempt = cameraAttempt
  snapping.value = true
  context.drawImage(frame, 0, 0)
  canvas.toBlob((blob) => {
    if (attempt !== cameraAttempt) return
    snapping.value = false
    if (blob) {
      acceptPhoto(new File([blob], 'camera-photo.jpg', { type: 'image/jpeg' }))
      if (!stream.value) void nextTick(() => takeButton.value?.focus())
    } else {
      error.value = '保存相机画面失败，请再拍一次。'
    }
  }, 'image/jpeg', 0.94)
}

onBeforeUnmount(() => { closeCamera(); clearPreview() })
</script>

<style scoped>
.photo-picker, .camera-panel { display: grid; gap: var(--sp-2); min-width: 0; }
.selected-photo { display: flex; align-items: center; gap: var(--sp-3); padding: var(--sp-2); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); }
.selected-photo img, .selected-photo > .app-icon { flex: none; width: 64px; height: 56px; object-fit: contain; border-radius: var(--r-control); background: var(--c-bg); color: var(--c-primary); }
.photo-meta { display: grid; min-width: 0; flex: 1; color: var(--c-ink); }
.photo-meta strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.photo-meta span, .photo-hint { color: var(--c-ink-2); }
.photo-hint, .photo-error { margin: 0; overflow-wrap: anywhere; }
.photo-error { color: var(--c-red); }
.photo-actions { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.photo-button { display: inline-flex; align-items: center; justify-content: center; gap: var(--sp-2); min-height: var(--h-control); padding: 0 var(--sp-3); font: inherit; cursor: pointer; border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-ink); }
.photo-button--camera { border-color: var(--c-primary); background: var(--c-selected); color: var(--c-primary); font-weight: 650; }
.photo-button:hover:not(:disabled) { border-color: var(--c-primary); }
.photo-button:disabled { background: var(--c-disabled); border-color: var(--c-line); color: var(--c-ink-2); cursor: default; }
.remove-photo { width: var(--h-control); padding: 0; flex: none; }
.photo-button:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.camera-panel { padding: var(--sp-2); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); }
video { display: block; width: 100%; max-height: 300px; object-fit: contain; border-radius: var(--r-control); background: var(--c-rail); }
</style>
