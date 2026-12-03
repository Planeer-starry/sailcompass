<template>
  <section class="image-studio">
    <header class="workspace-header">
      <div class="workspace-heading">
        <h1 class="title">生图</h1>
        <p class="desc">填写产品与场景后生成，可在图集中勾选并批量保存主图、详情图和场景图。</p>
      </div>
    </header>

    <div class="workspace-split">
      <form class="panel bento-card" @submit.prevent="onGenerate">
        <h2 class="panel-title">生成参数</h2>
        <ReportAutofill :key="reportId" :available="!product.trim() || !description.trim()"
          :disabled="genPhase === 'loading' || reportLoading" :apply="applyReport" />
        <section v-if="reportId" class="report-source" aria-label="来源报告">
          <div class="report-source-head">
            <strong>来源报告</strong>
            <a class="action-button" :href="'#/report/' + encodeURIComponent(reportId)">查看报告 <AppIcon name="arrow" /></a>
          </div>
          <p v-if="reportLoading" role="status">正在读取报告卖点…</p>
          <p v-else-if="reportError" class="form-error" role="alert">{{ reportError }}</p>
          <template v-else-if="imported">
            <p>{{ imported.product }} · {{ imported.from === 'listing' ? '上架文案卖点' : imported.from === 'input' ? '原始商品卖点' : '暂无可带入的卖点' }}{{ imported.demo ? ' · 演示报告' : '' }}</p>
            <p v-if="productMismatch">当前产品名与来源报告不同，核对产品后可带入卖点。</p>
            <button v-else-if="canAppend" class="ghost-btn compact-button" type="button" @click="appendReportPoints">追加报告卖点</button>
          </template>
          <p v-if="reportNotice" role="status">{{ reportNotice }}</p>
        </section>

        <div class="field">
          <label class="label" for="im-product">产品名 <span class="required">必填</span></label>
          <input id="im-product" v-model="product" class="control" placeholder="如 不锈钢保温杯 500ml" />
        </div>

        <div class="row">
          <div class="field">
            <label class="label" for="im-kind">输出类型</label>
            <select id="im-kind" v-model="kind" class="control">
              <option v-for="opt in KIND_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </div>
          <div class="field">
            <label class="label" for="im-count">张数</label>
            <select id="im-count" v-model.number="count" class="control">
              <option v-for="n in 6" :key="n" :value="n">{{ n }}</option>
            </select>
          </div>
        </div>

        <div class="field">
          <label class="label" for="im-scene">场景</label>
          <select id="im-scene" v-model="scene" class="control">
            <option v-for="opt in SCENE_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
        </div>

        <div class="field">
          <label class="label" for="im-desc">卖点与画面描述（可选）</label>
          <textarea
            id="im-desc"
            v-model="description"
            class="control textarea"
            rows="3"
            placeholder="卖点、材质、配色、构图等"
          />
        </div>

        <div class="field">
          <label class="label" for="im-ref">参考图（可选，JPG/PNG，≤8MB）</label>
          <input
            id="im-ref"
            ref="fileInput"
            type="file"
            accept="image/jpeg,image/png"
            class="file"
            @change="onReferenceChange"
          />
          <p v-if="refError" class="form-error" role="alert">{{ refError }}</p>
          <figure v-if="reference" class="ref-preview">
            <img :src="reference" alt="参考图预览" />
            <button type="button" class="ghost-btn" @click="clearReference">移除参考图</button>
          </figure>
          <div class="ref-source" role="status" aria-label="参考来源">
            <span class="ref-source-label">参考来源</span>
            <span v-if="reference" class="ref-badge">用户上传</span>
            <template v-else-if="photoSource.active">
              <span class="ref-badge">拍照原图</span>
              <button type="button" class="ghost-btn ref-clear" @click="clearPhotoSource">清除拍照原图参考</button>
            </template>
            <span v-else-if="count > 1" class="ref-badge">首图</span>
            <span v-else class="ref-none">无</span>
          </div>
          <figure v-if="!reference && photoSource.previewUrl" class="ref-preview">
            <img :src="photoSource.previewUrl" alt="拍照原图预览" />
          </figure>
        </div>

        <button type="submit" class="primary-btn" :disabled="genPhase === 'loading' || reportLoading">
          {{ genPhase === 'loading' ? '生成中…' : '开始生成' }}
        </button>
        <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>
      </form>

      <section class="panel bento-card" aria-label="生成结果">
        <h2 class="panel-title">结果</h2>

        <EmptyState v-if="genPhase === 'idle'" title="生成后的商品图会显示在这里" />
        <LoadingState v-else-if="genPhase === 'loading'" text="生成中，通常需要几十秒…" />
        <ErrorState v-else-if="genPhase === 'error'" :message="genError" @retry="onGenerate" />

        <template v-else>
          <SuccessState :text="genNotice" />
          <p v-if="degradedNote" class="degrade-note" role="alert">{{ degradedNote }}</p>
          <figure v-if="current" class="hero">
            <img :src="current.url" :alt="`${product || '产品'}生成图`" />
            <figcaption class="hero-meta">
              <span class="ai-badge">AI 生成</span>
              <span v-if="current.demo" class="demo-badge">演示</span>
            </figcaption>
          </figure>
        </template>

        <section class="gallery" aria-label="图集">
          <div class="gallery-head">
            <h3 class="gallery-title">图集（最近 60 张）</h3>
            <div class="gallery-actions">
              <button type="button" class="ghost-btn" :disabled="!selectedIds.size" @click="saveSelected">
                保存（{{ selectedIds.size }}）
              </button>
              <button type="button" class="ghost-btn danger" :disabled="!selectedIds.size" @click="deleteSelected">
                删除（{{ selectedIds.size }}）
              </button>
            </div>
          </div>

          <EmptyState
            v-if="galleryPhase === 'idle'"
            title="图集还是空的"
            desc="生成一次后，图片会写入图集并在这里显示。"
          />
          <LoadingState v-else-if="galleryPhase === 'loading'" text="读取图集…" />
          <ErrorState v-else-if="galleryPhase === 'error'" :message="galleryError" @retry="loadGallery" />

          <template v-else>
            <SuccessState :text="`图集共 ${images.length} 张`" />
            <p v-if="images.length >= LIMIT" class="limit-note">
              已达上限 60 张，请先移除不需要的图再生成。
            </p>
            <ul class="gallery-grid">
              <li v-for="asset in images" :key="asset.id" class="gallery-item">
                <label class="check">
                  <input
                    type="checkbox"
                    :checked="selectedIds.has(asset.id)"
                    @change="toggleSelect(asset.id)"
                  />
                  <span class="check-text">选择</span>
                </label>
                <a class="thumb" :href="asset.url" target="_blank" rel="noopener">
                  <img :src="asset.url" :alt="`${KIND_LABELS[asset.kind] ?? asset.kind} 图`" loading="lazy" />
                </a>
                <p class="badges">
                  <span class="ai-badge">AI 生成</span>
                  <span v-if="asset.demo" class="demo-badge">演示</span>
                </p>
                <p class="asset-meta">
                  {{ KIND_LABELS[asset.kind] ?? asset.kind }} · {{ SCENE_LABELS[asset.scene] ?? asset.scene }}
                </p>
              </li>
            </ul>
          </template>

          <p v-if="batchNotice" class="batch-notice" role="status">{{ batchNotice }}</p>
        </section>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  generateImages,
  listImages,
  type ImageAsset,
  type ImageKind,
  type ImageScene,
} from '@/api/endpoints/images'
import { getTask, type Task } from '@/api/endpoints/tasks'
import { reportMatchesProduct, type ReportFillResult } from '@/data/reportAutofill'
import { reportImagePrompt } from '@/data/reportImagePrompt'
import AppIcon from '@/components/common/AppIcon.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import SuccessState from '@/components/common/SuccessState.vue'
import ReportAutofill from '@/components/report/ReportAutofill.vue'
import { usePhotoSourceStore } from '@/stores/photoSource'

type GenPhase = 'idle' | 'loading' | 'done' | 'error'
type GalleryPhase = 'idle' | 'loading' | 'done' | 'error'

const LIMIT = 60
const MAX_REF_BYTES = 8 * 1024 * 1024
const REF_TYPES = ['image/jpeg', 'image/png']

const KIND_OPTIONS: { value: ImageKind; label: string }[] = [
  { value: 'main', label: '主图' },
  { value: 'detail', label: '详情图' },
  { value: 'detail_square', label: '详情方图' },
  { value: 'scene', label: '场景图' },
  { value: 'other', label: '其他' },
]
const KIND_LABELS: Record<string, string> = {
  main: '主图',
  detail: '详情图',
  detail_square: '详情方图',
  scene: '场景图',
  other: '其他',
}
const SCENE_OPTIONS: { value: ImageScene; label: string }[] = [
  { value: 'outdoor', label: '户外' },
  { value: 'home', label: '家居' },
  { value: 'gift', label: '礼品' },
]
const SCENE_LABELS: Record<string, string> = { outdoor: '户外', home: '家居', gift: '礼品' }

const product = ref('')
const props = defineProps<{ report?: unknown }>()
const reportId = computed(() => typeof props.report === 'string' ? props.report.trim() : '')
const imported = ref<(ReturnType<typeof reportImagePrompt> & { product: string; demo: boolean }) | null>(null)
const reportLoading = ref(false)
const reportNotice = ref('')
const reportError = ref('')
const kind = ref<ImageKind>('main')
const count = ref(1)
const scene = ref<ImageScene>('outdoor')
const description = ref('')
const reference = ref('')
const refError = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

const formError = ref('')
const genPhase = ref<GenPhase>('idle')
const genError = ref('')
const genNotice = ref('已完成')
const current = ref<{ url: string; demo: boolean } | null>(null)

const images = ref<ImageAsset[]>([])
const galleryPhase = ref<GalleryPhase>('idle')
const galleryError = ref('')
const selectedIds = ref<Set<number>>(new Set())
const batchNotice = ref('')

const photoSource = usePhotoSourceStore()
const degradedNote = ref('')

/** 无手动参考且已拍照时生图携带拍照原图 id（后端字段为字符串）。 */
const photoSourceRefId = computed(() =>
  reference.value || photoSource.sourceAssetId === null ? '' : String(photoSource.sourceAssetId),
)

const productMismatch = computed(() => Boolean(imported.value && product.value.trim() && product.value.trim() !== imported.value.product))
const canAppend = computed(() => Boolean(
  imported.value?.description && !productMismatch.value && !description.value.includes(imported.value.description),
))

function appendReportPoints(): void {
  if (!imported.value || !canAppend.value) return
  if (!product.value.trim()) product.value = imported.value.product
  description.value = [description.value.trimEnd(), imported.value.description].filter(Boolean).join('\n\n')
  reportNotice.value = '已带入报告卖点，可编辑后再生成。'
}

function applyReport(task: Task): ReportFillResult {
  const name = task.info.product.trim()
  if (!reportMatchesProduct(product.value, name)) return 'different-product'
  const prompt = reportImagePrompt(task)
  const fillName = !product.value.trim()
  const fillDescription = !description.value.trim() && Boolean(prompt.description)
  if (fillName) product.value = name
  if (fillDescription) description.value = prompt.description
  return fillName || fillDescription
}

watch(reportId, async (id, _, onCleanup) => {
  imported.value = null
  reportNotice.value = ''
  reportError.value = ''
  reportLoading.value = Boolean(id)
  if (!id) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  try {
    const { task } = await getTask(id, request.signal)
    if (request.signal.aborted) return
    const name = task.info.product?.trim()
    if (task.id !== id || !name || task.status !== 'done') {
      reportError.value = '报告资料暂不可用，请使用已完成的报告或手动填写。'
      return
    }
    imported.value = { ...reportImagePrompt(task), product: name, demo: Boolean(task.demo) }
    if (!product.value.trim()) product.value = name
    if (!description.value.trim()) appendReportPoints()
  } catch {
    if (!request.signal.aborted) reportError.value = '报告读取失败，可返回报告重试或手动填写。'
  } finally {
    if (!request.signal.aborted) reportLoading.value = false
  }
}, { immediate: true })

async function loadGallery(): Promise<void> {
  galleryPhase.value = 'loading'
  galleryError.value = ''
  try {
    const res = await listImages(LIMIT)
    images.value = res.images.slice(0, LIMIT)
    galleryPhase.value = images.value.length ? 'done' : 'idle'
  } catch (err) {
    galleryPhase.value = 'error'
    galleryError.value = err instanceof Error ? err.message : String(err)
  }
}

async function onGenerate(): Promise<void> {
  if (reportLoading.value || genPhase.value === 'loading') return
  formError.value = ''
  batchNotice.value = ''
  if (!product.value.trim()) {
    formError.value = '请填写产品名'
    return
  }

  genPhase.value = 'loading'
  genError.value = ''
  current.value = null
  degradedNote.value = ''
  try {
    const res = await generateImages({
      product: product.value.trim(),
      image_kind: kind.value,
      scene: scene.value,
      description: description.value.trim() || undefined,
      reference_image: reference.value || undefined,
      source_asset_id: photoSourceRefId.value || undefined,
      count: count.value,
    })
    const first = res.images.find((item) => typeof item.url === 'string' && item.url)
    if (first?.url) {
      current.value = { url: String(first.url), demo: Boolean(res.demo) }
      genNotice.value = `已生成 ${res.images.length} 张${res.demo ? '（演示）' : ''}`
      degradedNote.value = res.consistency_degraded ? res.note ?? '' : ''
      genPhase.value = 'done'
    } else {
      genPhase.value = 'error'
      genError.value = '生成结果没有可显示的图片'
    }
    await loadGallery()
  } catch (err) {
    genPhase.value = 'error'
    genError.value = err instanceof Error ? err.message : String(err)
  }
}

function onReferenceChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  refError.value = ''
  if (!file) return
  if (!REF_TYPES.includes(file.type)) {
    refError.value = '参考图只支持 JPG / PNG'
    input.value = ''
    return
  }
  if (file.size > MAX_REF_BYTES) {
    refError.value = '参考图不能超过 8MB'
    input.value = ''
    return
  }
  const reader = new FileReader()
  reader.onload = () => {
    reference.value = typeof reader.result === 'string' ? reader.result : ''
  }
  reader.onerror = () => {
    refError.value = '参考图读取失败，请重试'
  }
  reader.readAsDataURL(file)
}

function clearReference(): void {
  reference.value = ''
  refError.value = ''
  if (fileInput.value) fileInput.value.value = ''
}

/** 清除拍照原图参考后，多张图回到首图参考模式。 */
function clearPhotoSource(): void {
  photoSource.clear()
}

function toggleSelect(id: number): void {
  const next = new Set(selectedIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selectedIds.value = next
}

function saveSelected(): void {
  const targets = images.value.filter((asset) => selectedIds.value.has(asset.id) && asset.url)
  if (!targets.length) {
    batchNotice.value = '选中的图片没有可下载地址'
    return
  }
  targets.forEach(downloadImage)
  batchNotice.value = `已开始保存 ${targets.length} 张图`
}

function downloadImage(asset: ImageAsset): void {
  const link = document.createElement('a')
  link.href = asset.url
  link.download = `image-${asset.id}.${extensionOf(asset.url)}`
  link.rel = 'noopener'
  document.body.append(link)
  link.click()
  link.remove()
}

function extensionOf(url: string): string {
  const clean = url.split('?')[0]
  const dot = clean.lastIndexOf('.')
  const ext = dot >= 0 ? clean.slice(dot + 1) : ''
  return /^[a-z0-9]{1,5}$/i.test(ext) ? ext : 'png'
}

function deleteSelected(): void {
  const removed = images.value.filter((asset) => selectedIds.value.has(asset.id)).length
  if (!removed) return
  images.value = images.value.filter((asset) => !selectedIds.value.has(asset.id))
  selectedIds.value = new Set()
  // 后端没有删除图集的端点，这里只移除当前页面的显示，刷新后会重新从库中读到。
  batchNotice.value = `已从当前图集移除 ${removed} 张（刷新后会恢复）`
  if (!images.value.length) galleryPhase.value = 'idle'
}

onMounted(() => {
  void loadGallery()
})
</script>

<style scoped>
.report-source {
  display: grid;
  gap: var(--sp-2);
  min-width: 0;
  padding: var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-selected);
  overflow-wrap: anywhere;
}
.report-source-head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-2); }
.report-source p { margin: 0; color: var(--c-ink-2); }
.report-source .form-error { color: var(--c-red); }
.report-source .compact-button { justify-self: start; }

.desc {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-title);
  line-height: var(--lh-title);
  overflow-wrap: anywhere;
}

.panel {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  min-width: 0;
  padding: var(--sp-4);
}

.panel-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  min-width: 0;
  margin: 0;
}

.label {
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  font-weight: 600;
}

.required {
  color: var(--c-red);
  font-weight: 400;
}

.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--sp-3);
}

.control {
  width: 100%;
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

.textarea {
  resize: vertical;
}

.control:focus-visible,
.file:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.file {
  min-height: var(--h-control);
  padding: var(--sp-2) 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
}

.form-error {
  margin: 0;
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.ref-preview {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  margin: 0;
}

.ref-preview img {
  display: block;
  max-width: 100%;
  height: auto;
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.primary-btn {
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-primary);
  border-radius: var(--r-control);
  background: var(--surface-action);
  color: var(--c-card);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  font-weight: 600;
  cursor: pointer;
}

.primary-btn:hover:not(:disabled) {
  background: var(--c-primary-hover);
  border-color: var(--c-primary-hover);
}

.primary-btn:disabled {
  background: var(--c-disabled);
  border-color: var(--c-line);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.primary-btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.hero {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  margin: 0;
  padding: var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-bg);
}

.hero img {
  display: block;
  width: 100%;
  max-height: 420px;
  object-fit: contain;
  border-radius: var(--r-control);
  background: var(--c-card);
}

.hero-meta,
.badges {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
  margin: 0;
}

.ai-badge,
.demo-badge,
.ref-badge {
  display: inline-block;
  padding: 0 var(--sp-2);
  border-radius: var(--r-control);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.ai-badge,
.ref-badge {
  background: var(--c-selected);
  color: var(--c-primary);
  border: 1px solid var(--c-primary);
}

.demo-badge {
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
  border: 1px solid var(--c-yellow);
}

.gallery {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  min-width: 0;
  padding-top: var(--sp-3);
  border-top: 1px solid var(--c-line);
}

.gallery-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
}

.gallery-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section-m);
  line-height: var(--lh-section-m);
}

.gallery-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.ghost-btn {
  min-height: var(--h-control);
  padding: 0 var(--sp-3);
  border: 1px solid var(--c-input-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  cursor: pointer;
}

.ghost-btn.danger {
  color: var(--c-red);
  border-color: var(--c-red);
  background: var(--c-red-bg);
}

.ghost-btn:disabled {
  background: var(--c-disabled);
  border-color: var(--c-line);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.ghost-btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.limit-note,
.degrade-note {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  color: var(--c-yellow);
  background: var(--c-yellow-bg);
  border: 1px solid var(--c-yellow);
  border-radius: var(--r-card);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.ref-source {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--sp-2);
  margin: 0;
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.ref-source-label,
.ref-none {
  color: var(--c-ink-2);
}

.gallery-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(128px, 1fr));
  gap: var(--sp-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.gallery-item {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  min-width: 0;
  padding: var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-bg);
}

.check {
  display: flex;
  align-items: center;
  gap: var(--sp-1);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  cursor: pointer;
}

.check input {
  width: 18px;
  height: 18px;
  accent-color: var(--c-primary);
}

.thumb {
  display: block;
}

.thumb img {
  display: block;
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  border-radius: var(--r-control);
  background: var(--c-card);
}

.asset-meta {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.batch-notice {
  margin: 0;
  color: var(--c-green);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

@media (max-width: 767px) {
}
</style>
