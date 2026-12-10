<template>
  <section class="image-studio">
    <header class="workspace-header">
      <WorkspaceHeading feature="image" title="智能生图">
        <p>带入出海报告的卖点，按需生成商品主图、详情图或场景图，再预览和保存。</p>
      </WorkspaceHeading>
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
            <FieldMultiSelect v-model="kinds" input-id="im-kind" label="输出类型"
              :options="KIND_OPTIONS" :disabled="genPhase === 'loading'" />
          </div>
          <div class="field">
            <label class="label" for="im-count">每种张数</label>
            <FieldSelect v-model="count" input-id="im-count" label="每种张数" :options="COUNT_OPTIONS"
              :disabled="genPhase === 'loading'" :menu-max-height="280" />
          </div>
        </div>

        <div class="field">
          <label class="label" for="im-scene">场景</label>
          <FieldSelect v-model="scene" input-id="im-scene" label="场景" :options="SCENE_OPTIONS"
            :disabled="genPhase === 'loading'" />
        </div>

        <div class="field">
          <label class="label" for="im-market">目标市场（可选）</label>
          <FieldSelect v-model="market" input-id="im-market" label="目标市场" :options="marketOptions"
            :disabled="genPhase === 'loading'" :menu-max-height="320" />
          <button v-if="catalog.error && !catalog.markets.length" type="button" class="action-button"
            @click="catalog.load(true)">重试市场列表</button>
        </div>
        <MarketStyleField v-if="market" v-model="imageStyle" :market="market" purpose="image"
          :context="styleContext" :disabled="genPhase === 'loading'" />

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

        <div class="field" role="group" aria-labelledby="im-ref-label">
          <span id="im-ref-label" class="label">参考图 <small>选填</small></span>
          <div class="reference-picker bento-inset">
            <div class="reference-meta">
              <span class="reference-icon"><AppIcon :name="reference ? 'check' : 'image'" /></span>
              <div class="reference-copy">
                <strong :title="referenceName || undefined" aria-live="polite">{{ refLoading ? '正在读取图片…' : referenceName || '未选择参考图' }}</strong>
                <small id="im-ref-hint">JPG 或 PNG，最大 8 MB</small>
              </div>
            </div>
            <div class="reference-actions">
              <button v-if="reference" type="button" class="action-button reference-remove" aria-label="移除参考图" @click="clearReference">
                <AppIcon name="close" /> 移除
              </button>
            </div>
          </div>
          <FileDrop ref="referencePicker" :accept="documentFileTypes + ',' + imageFileTypes"
            title="拖入参考图或生图资料" hint="JPG / PNG 作为参考图，表格或文档可带入商品及画面描述。"
            :disabled="genPhase === 'loading' || refLoading" :read="importImageInput" />
          <p v-if="refError" class="form-error reference-error" role="alert"><AppIcon name="alert" /> {{ refError }}</p>
          <figure v-if="reference" class="ref-preview">
            <button type="button" class="image-preview-trigger" aria-label="查看参考图大图"
              @click="openPreview([{ url: reference, label: referenceName || '参考图' }], 0)">
              <img :src="reference" alt="参考图预览" />
            </button>
          </figure>
        </div>

        <button type="submit" class="primary-btn" :disabled="genPhase === 'loading' || reportLoading || refLoading || !kinds.length">
          {{ genPhase === 'loading' ? '生成中…' : kinds.length > 1 ? `生成 ${kinds.length * count} 张图片` : '开始生成' }}
        </button>
        <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>
      </form>

      <section class="panel bento-card" aria-label="生成结果">
        <h2 class="panel-title">结果</h2>

        <EmptyState
          v-if="genPhase === 'idle'"
          title="生成结果会显示在这里"
          desc="填写产品名后点「开始生成」。"
        />
        <div v-else-if="genPhase === 'loading'" class="result-skeleton" role="status" :aria-label="generationProgress">
          <div class="result-skeleton-grid">
            <Skeleton v-for="index in 2" :key="index" width="100%" height="220px" rounded="12px" />
          </div>
        </div>
        <SuccessState v-else-if="!failedKinds.length && generatedCount" :text="`已生成 ${generatedCount} 张图片`" />
        <p v-if="batchStyle && generatedCount && genPhase === 'done'" class="market-result">
          {{ marketStyleLabel(batchStyle) }} · 已确认应用于 {{ localizedCount }} / {{ generatedCount }} 张
        </p>
        <section v-for="{ kind, images: results } in resultGroups" :key="kind" class="result-group" :aria-label="KIND_LABELS[kind]">
          <h3>{{ KIND_LABELS[kind] }} <small>{{ results.length }} 张</small></h3>
          <div class="result-grid">
            <figure v-for="(result, index) in results" :key="index" class="hero">
              <button type="button" class="image-preview-trigger" :aria-label="`预览${KIND_LABELS[kind]} ${index + 1}`"
                @click="previewResults(kind, results, index)">
                <img :src="result.url" :alt="`${batch?.params.product ?? '产品'}${KIND_LABELS[kind]} ${index + 1}`" />
                <span class="preview-affordance" aria-hidden="true"><AppIcon name="search" /></span>
              </button>
              <figcaption class="hero-meta">
                <span class="ai-badge">AI 生成</span>
                <span v-if="result.demo" class="demo-badge">演示</span>
              </figcaption>
            </figure>
          </div>
        </section>
        <ErrorState v-if="genPhase === 'done' && failedKinds.length" :message="generationError"
          retry-label="重试未完成" @retry="retryGeneration" />

        <section class="gallery" aria-label="图集">
          <div class="gallery-head">
            <h3 ref="galleryTitle" class="gallery-title" tabindex="-1">图集（最近 60 张）</h3>
            <div class="gallery-actions">
              <button type="button" class="ghost-btn" :disabled="!selectedIds.size" @click="saveSelected">
                保存（{{ selectedIds.size }}）
              </button>
              <button type="button" class="ghost-btn danger" :disabled="!selectedIds.size" @click="openDeletion">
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
          <ErrorBanner v-else-if="galleryPhase === 'error'" :message="galleryError" :retry="() => loadGallery()" />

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
                <button v-if="asset.url && failedThumbnails.get(asset.id) !== asset.url" class="thumb image-preview-trigger" type="button"
                  :aria-label="`预览图集图片 ${KIND_LABELS[asset.kind] ?? asset.kind}`" @click="previewGallery(asset.id)">
                  <img :src="asset.url" :alt="KIND_LABELS[asset.kind] ?? asset.kind" loading="lazy"
                    @error="failedThumbnails.set(asset.id, asset.url)" />
                  <span class="preview-affordance" aria-hidden="true"><AppIcon name="search" /></span>
                </button>
                <div v-else class="thumb-placeholder"><AppIcon name="image" /> 图片暂不可用</div>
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
    <Teleport to="body">
      <Transition name="dialog-layer">
        <div v-if="previewImage" class="gallery-delete-backdrop" @click.self="closePreview">
          <section ref="previewDialog" class="image-viewer bento-card dialog-layer-panel" role="dialog" aria-modal="true"
            aria-labelledby="image-preview-title" @keydown.left.prevent="movePreview(-1)" @keydown.right.prevent="movePreview(1)">
            <header class="image-viewer-head">
              <div><h2 id="image-preview-title">{{ previewImage.label }}</h2>
                <span v-if="previewList.length > 1" class="preview-position" aria-live="polite">{{ previewIndex + 1 }} / {{ previewList.length }}</span>
              </div>
              <button type="button" class="action-button" aria-label="关闭图片预览" @click="closePreview"><AppIcon name="close" /></button>
            </header>
            <div class="image-viewer-body">
              <p v-if="previewFailed" role="status">图片无法加载，可能已失效。</p>
              <img v-else :key="previewImage.url" :src="previewImage.url" :alt="previewImage.label" @error="previewFailed = true" />
            </div>
            <footer class="image-viewer-actions">
              <template v-if="previewList.length > 1">
                <button type="button" class="action-button" :disabled="previewIndex === 0" @click="movePreview(-1)">上一张</button>
                <button type="button" class="action-button" :disabled="previewIndex === previewList.length - 1" @click="movePreview(1)">下一张</button>
              </template>
              <a v-if="!previewFailed" class="action-button action-button--primary" :href="previewImage.url"
                :download="`${previewImage.label}.${extensionOf(previewImage.url)}`" target="_blank" rel="noopener">保存原图</a>
            </footer>
          </section>
        </div>
      </Transition>
      <Transition name="dialog-layer">
        <div v-if="confirmOpen" class="gallery-delete-backdrop" @click.self="closeDeletion">
          <section ref="deleteDialog" class="gallery-delete-dialog bento-card dialog-layer-panel"
            role="dialog" aria-modal="true" aria-labelledby="gallery-delete-title" aria-describedby="gallery-delete-description">
            <header class="gallery-delete-heading">
              <span class="gallery-delete-icon"><AppIcon name="trash" /></span>
              <div>
                <h2 id="gallery-delete-title">删除 {{ deleteIds.length }} 张图片？</h2>
                <p id="gallery-delete-description">删除后，所选图片将从图集移除。</p>
              </div>
            </header>
            <p v-if="deleteError" class="gallery-delete-error" role="alert">{{ deleteError }}</p>
            <footer class="gallery-actions gallery-delete-actions">
              <button class="action-button" type="button" :aria-disabled="deleting || undefined" @click="closeDeletion">取消</button>
              <button class="action-button gallery-confirm-delete" type="button" :aria-disabled="deleting || undefined" @click="confirmDeletion">
                {{ deleting ? '正在删除…' : '确认删除' }}
              </button>
            </footer>
          </section>
        </div>
      </Transition>
    </Teleport>
  </section>
</template>

<script setup lang="ts">
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ApiError } from '@/api/client'
import {
  deleteImages,
  generateImages,
  listImages,
  type GenerateImagesBody,
  type ImageAsset,
  type ImageKind,
  type ImageScene,
} from '@/api/endpoints/images'
import { getTask, type Task } from '@/api/endpoints/tasks'
import { reportMatchesProduct, type ReportFillResult } from '@/data/reportAutofill'
import ReportAutofill from '@/components/report/ReportAutofill.vue'
import { reportImagePrompt } from '@/data/reportImagePrompt'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import ErrorBanner from '@/components/common/ErrorBanner.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import { documentFileTypes, extractFile, imageFileTypes, isImageFile } from '@/api/endpoints/fileIntake'
import { fileProduct } from '@/data/fileFields'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import FieldMultiSelect from '@/components/common/FieldMultiSelect.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import MarketStyleField from '@/components/common/MarketStyleField.vue'
import { marketStyles, marketStyleLabel, matchesMarketStyle, type MarketStyle } from '@/data/marketStyles'
import { useCatalogStore } from '@/stores/catalog'
import LoadingState from '@/components/common/LoadingState.vue'
import SuccessState from '@/components/common/SuccessState.vue'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { registerFormSubmit } from '@/composables/globalHotkeys'

type GenPhase = 'idle' | 'loading' | 'done'
type GalleryPhase = 'idle' | 'loading' | 'done' | 'error'
type ImageParameters = Omit<GenerateImagesBody, 'image_kind' | 'count'>
type ImageJob = { kind: ImageKind; count: number }
type Batch = { params: ImageParameters; jobs: ImageJob[] }
type PreviewImage = { url: string; demo: boolean; localized: boolean }
type PreviewEntry = { url: string; label: string }

const LIMIT = 60
const catalog = useCatalogStore()
const market = ref('')
const imageStyle = ref<MarketStyle>()
watch(market, () => { imageStyle.value = undefined }, { flush: 'sync' })
const marketOptions = computed(() => [
  { value: '', label: '不限市场' },
  ...catalog.markets.flatMap(({ group, items }) => items.map((value) => ({ value, label: value, group }))),
])
const MAX_REF_BYTES = 8 * 1024 * 1024
const REF_TYPES = ['image/jpeg', 'image/png']
const GENERATION_CONCURRENCY = 2
const COUNT_OPTIONS = Array.from({ length: 6 }, (_, index) => ({ value: index + 1, label: (index + 1) + ' 张' }))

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
const kinds = ref<ImageKind[]>(['main'])
const count = ref(1)
const scene = ref<ImageScene>('outdoor')
const styleContext = computed(() => {
  const types = kinds.value.map((kind) => KIND_LABELS[kind]).join('、')
  return [types && `图种为${types}`, `场景为${SCENE_LABELS[scene.value]}`].filter(Boolean).join('，')
})
const description = ref('')
const reference = ref('')
const referenceName = ref('')
const refError = ref('')
const refLoading = ref(false)
const referencePicker = ref<InstanceType<typeof FileDrop>>()
let referenceReader: FileReader | undefined
let disposed = false

const formError = ref('')
const genPhase = ref<GenPhase>('idle')
const batch = ref<Batch>()
const generated = ref<Partial<Record<ImageKind, PreviewImage[]>>>({})
const failures = ref<Partial<Record<ImageKind, { remaining: number; message: string }>>>({})
const completedJobs = ref(0)
const pendingJobs = ref(0)
const resultGroups = computed(() => batch.value?.jobs.flatMap(({ kind }) => {
  const images = generated.value[kind]
  return images?.length ? [{ kind, images }] : []
}) ?? [])
const generatedCount = computed(() => resultGroups.value.reduce((total, group) => total + group.images.length, 0))
const localizedCount = computed(() => resultGroups.value.reduce((total, group) =>
  total + group.images.filter((image) => image.localized).length, 0))
const batchStyle = computed(() => {
  const params = batch.value?.params
  return params?.market && params.market_style ? { market: params.market, market_style: params.market_style } : undefined
})
const failedKinds = computed(() => batch.value?.jobs.filter(({ kind }) => failures.value[kind]) ?? [])
const generationProgress = computed(() => `生成中，已处理 ${completedJobs.value} / ${pendingJobs.value} 种。`)
const generationError = computed(() => failedKinds.value.map(({ kind }) => {
  const failure = failures.value[kind]
  return failure ? `${KIND_LABELS[kind]}（${failure.remaining} 张）${failure.message}` : ''
}).join('，'))

const images = ref<ImageAsset[]>([])
const galleryPhase = ref<GalleryPhase>('idle')
const galleryError = ref('')
const selectedIds = ref<Set<number>>(new Set())
const failedThumbnails = ref(new Map<number, string>())
const batchNotice = ref('')
const galleryTitle = ref<HTMLElement>()
const deleteDialog = ref<HTMLElement | null>(null)
const confirmOpen = ref(false)
const deleteIds = ref<number[]>([])
const deleting = ref(false)
const deleteError = ref('')
let galleryRequest = 0
let deleteRequest: AbortController | undefined

useFocusTrap(deleteDialog, confirmOpen, closeDeletion)

const previewDialog = ref<HTMLElement | null>(null)
const previewList = ref<PreviewEntry[]>([])
const previewIndex = ref(0)
const previewFailed = ref(false)
const previewImage = computed(() => previewList.value[previewIndex.value])
useFocusTrap(previewDialog, computed(() => Boolean(previewImage.value)), closePreview)

function openPreview(entries: PreviewEntry[], index: number) {
  if (!entries[index]?.url) return
  previewIndex.value = index
  previewFailed.value = false
  previewList.value = entries
}

function closePreview() { previewList.value = [] }

function movePreview(offset: number) {
  const index = previewIndex.value + offset
  if (!previewList.value[index]) return
  previewFailed.value = false
  previewIndex.value = index
}

function previewResults(kind: ImageKind, results: PreviewImage[], index: number) {
  openPreview(results.map(({ url }, cursor) => ({ url, label: `${KIND_LABELS[kind]} ${cursor + 1}` })), index)
}

function previewGallery(id: number) {
  const available = images.value.filter((asset) => asset.url && failedThumbnails.value.get(asset.id) !== asset.url)
  openPreview(available.map(({ url, kind, scene }) => ({ url, label: `${KIND_LABELS[kind] ?? kind} · ${SCENE_LABELS[scene] ?? scene}` })),
    available.findIndex((asset) => asset.id === id))
}

function safeImageUrl(value: unknown): string {
  if (typeof value !== 'string' || !value.trim()) return ''
  const text = value.trim()
  if (/^data:image\/(?:png|jpe?g|webp|gif|avif);base64,/i.test(text)) return text
  try {
    const parsed = new URL(text, window.location.origin)
    if (parsed.username || parsed.password) return ''
    if (parsed.protocol === 'https:' || (parsed.protocol === 'http:' && parsed.origin === window.location.origin)) return parsed.href
  } catch {
    return ''
  }
  return ''
}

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

async function loadGallery(quiet = false): Promise<void> {
  const request = ++galleryRequest
  if (!quiet) galleryPhase.value = 'loading'
  galleryError.value = ''
  try {
    const res = await listImages(LIMIT)
    if (disposed || request !== galleryRequest) return
    images.value = res.images.slice(0, LIMIT).map((asset) => ({ ...asset, url: safeImageUrl(asset.url) }))
    const loadedIds = new Set(images.value.map(({ id }) => id))
    selectedIds.value = new Set([...selectedIds.value].filter((id) => loadedIds.has(id)))
    for (const id of failedThumbnails.value.keys()) {
      if (!loadedIds.has(id)) failedThumbnails.value.delete(id)
    }
    galleryPhase.value = images.value.length ? 'done' : 'idle'
  } catch (err) {
    if (disposed || request !== galleryRequest) return
    if (quiet) return
    galleryPhase.value = 'error'
    galleryError.value = err instanceof Error ? err.message : String(err)
  }
}

async function onGenerate(): Promise<void> {
  if (reportLoading.value || refLoading.value || genPhase.value === 'loading' || !kinds.value.length) return
  formError.value = ''
  batchNotice.value = ''
  if (!product.value.trim()) {
    formError.value = '请填写产品名'
    return
  }

  const params = {
    product: product.value.trim(),
    scene: scene.value,
    description: description.value.trim() || undefined,
    reference_image: reference.value || undefined,
    ...(market.value ? {
      market: market.value,
      market_style: imageStyle.value ?? marketStyles(market.value, 'image')[0].value,
    } : {}),
  }
  const jobs = KIND_OPTIONS.filter(({ value }) => kinds.value.includes(value))
    .map(({ value }) => ({ kind: value, count: count.value }))
  batch.value = { params, jobs }
  generated.value = {}
  failures.value = {}
  await runGeneration(params, jobs)
}

// Cmd/Ctrl + Enter 提交当前表单（生成图片）。
onBeforeUnmount(registerFormSubmit(() => {
  if (!reportLoading.value && !refLoading.value) void onGenerate()
}))

async function retryGeneration(): Promise<void> {
  if (!batch.value || genPhase.value === 'loading') return
  const jobs = failedKinds.value.flatMap(({ kind }) => {
    const failure = failures.value[kind]
    return failure ? [{ kind, count: failure.remaining }] : []
  })
  if (jobs.length) await runGeneration(batch.value.params, jobs)
}

async function runGeneration(params: ImageParameters, jobs: ImageJob[]): Promise<void> {
  genPhase.value = 'loading'
  completedJobs.value = 0
  pendingJobs.value = jobs.length
  const before = generatedCount.value
  for (let index = 0; index < jobs.length && !disposed; index += GENERATION_CONCURRENCY) {
    await Promise.all(jobs.slice(index, index + GENERATION_CONCURRENCY).map((job) => generateKind(params, job)))
  }
  if (disposed) return
  if (generatedCount.value > before) await loadGallery()
  if (!disposed) genPhase.value = 'done'
}

async function generateKind(params: ImageParameters, { kind, count }: ImageJob): Promise<void> {
  try {
    const result = await generateImages({ ...params, image_kind: kind, count })
    if (disposed) return
    const localized = Boolean(batchStyle.value && !result.demo && matchesMarketStyle(batchStyle.value, result.localization))
    const previews = result.images.flatMap((item) => {
      const url = safeImageUrl(item?.url) || safeImageUrl(item?.image_path) || safeImageUrl(item?.image_url) || safeImageUrl(item?.image_b64)
      return url ? [{ url, demo: Boolean(result.demo), localized }] : []
    })
    if (previews.length) generated.value[kind] = [...(generated.value[kind] ?? []), ...previews]
    const remaining = count - previews.length
    if (remaining > 0) failures.value[kind] = { remaining, message: '未返回可显示的图片' }
    else delete failures.value[kind]
  } catch (err) {
    if (!disposed) failures.value[kind] = { remaining: count, message: err instanceof Error ? err.message : '生成失败' }
  } finally {
    if (!disposed) completedJobs.value += 1
  }
}

async function importImageInput(file: File, signal: AbortSignal) {
  if (isImageFile(file)) {
    const type = /\.png$/i.test(file.name) ? 'image/png' : 'image/jpeg'
    setReference(new File([file], file.name, { type }))
    return
  }
  const source = await extractFile(file, signal)
  if (signal.aborted || genPhase.value === 'loading') return
  const fields = fileProduct(source)
  if (fields.product && !reportMatchesProduct(product.value, fields.product)) {
    throw new Error('附件商品和当前商品不同，请先核对。')
  }
  const brief = [fields.selling_points, fields.params].filter(Boolean).join('\n') || (!fields.product ? source.text : '')
  let filled = false
  if (!product.value && fields.product) {
    product.value = fields.product
    filled = true
  }
  if (!description.value && brief) {
    description.value = brief.slice(0, 1000)
    filled = true
  }
  if (!filled) throw new Error('没有可填写的空白商品或画面描述。')
  return '生图资料已带入，请核对后生成图片。'
}

function setReference(file: File): void {
  referenceReader?.abort()
  referenceReader = undefined
  refLoading.value = false
  refError.value = ''
  if (!REF_TYPES.includes(file.type)) {
    refError.value = '参考图只支持 JPG / PNG'
    return
  }
  if (!file.size) {
    refError.value = '参考图内容为空，请重新选择'
    return
  }
  if (file.size > MAX_REF_BYTES) {
    refError.value = '参考图不能超过 8MB'
    return
  }
  const reader = new FileReader()
  referenceReader = reader
  refLoading.value = true
  reader.onload = () => {
    if (referenceReader !== reader) return
    if (typeof reader.result !== 'string') {
      refError.value = '参考图读取失败，请重试'
      return
    }
    reference.value = reader.result
    referenceName.value = file.name
  }
  reader.onerror = () => {
    if (referenceReader === reader) refError.value = '参考图读取失败，请重试'
  }
  reader.onloadend = () => {
    if (referenceReader !== reader) return
    referenceReader = undefined
    refLoading.value = false
  }
  reader.readAsDataURL(file)
}

function clearReference(): void {
  referenceReader?.abort()
  referenceReader = undefined
  refLoading.value = false
  reference.value = ''
  referenceName.value = ''
  refError.value = ''
  void nextTick(() => referencePicker.value?.focus())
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

function openDeletion(): void {
  if (confirmOpen.value || !selectedIds.value.size) return
  deleteIds.value = [...selectedIds.value]
  deleteError.value = ''
  confirmOpen.value = true
}

function closeDeletion(): void {
  if (!deleting.value) confirmOpen.value = false
}

async function confirmDeletion(): Promise<void> {
  if (deleting.value || !confirmOpen.value) return
  const request = new AbortController()
  deleteRequest = request
  deleting.value = true
  deleteError.value = ''
  batchNotice.value = ''
  try {
    const result = await deleteImages(deleteIds.value, request.signal)
    if (request.signal.aborted) return
    const confirmed = new Set(result?.deleted_ids)
    if (!deleteIds.value.every((id) => confirmed.has(id))) {
      deleteError.value = '服务未确认全部图片已删除，请刷新图集后核对。'
      return
    }
    const deleted = new Set(deleteIds.value)
    images.value = images.value.filter(({ id }) => !deleted.has(id))
    selectedIds.value = new Set([...selectedIds.value].filter((id) => !deleted.has(id)))
    galleryPhase.value = images.value.length ? 'done' : 'idle'
    batchNotice.value = `已删除 ${deleted.size} 张图片`
    confirmOpen.value = false
    void nextTick(() => galleryTitle.value?.focus({ preventScroll: true }))
    void loadGallery(true)
  } catch (err) {
    if (request.signal.aborted) return
    deleteError.value = err instanceof ApiError && [404, 405, 501].includes(err.status)
      && ['HTTP_404', 'HTTP_405', 'HTTP_501', 'NOT_IMPLEMENTED'].includes(err.code)
      ? '当前服务尚未接入图片删除。'
      : '删除失败，请稍后重试。'
  } finally {
    deleteRequest = undefined
    deleting.value = false
  }
}

onMounted(() => {
  void loadGallery()
  void catalog.load()
})
onBeforeUnmount(() => {
  disposed = true
  deleteRequest?.abort()
  referenceReader?.abort()
})
</script>

<style scoped>
.market-result { margin: 0; color: var(--c-ink-2); }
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

.control:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.reference-picker {
  --bento-surface: var(--bento-tint);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  padding: var(--sp-3);
}
.reference-meta, .reference-actions { display: flex; align-items: center; gap: var(--sp-2); min-width: 0; }
.reference-meta { flex: 1 1 145px; }
.reference-icon { display: grid; flex: none; place-items: center; width: 38px; height: 38px; border-radius: 11px; background: var(--c-selected); color: var(--c-primary); }
.reference-copy { display: grid; gap: 2px; min-width: 0; }
.reference-copy strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.reference-copy small, #im-ref-label small { color: var(--c-ink-2); font-weight: 400; }
.reference-actions { flex-wrap: wrap; }
.reference-button { background-color: #fff; }
.reference-remove { border-color: transparent; background-color: transparent; box-shadow: none; }
.reference-error { display: flex; align-items: flex-start; gap: var(--sp-1); padding: var(--sp-2); border-radius: var(--r-control); background: var(--c-red-bg); }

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
  max-height: 260px;
  object-fit: contain;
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
  color: var(--c-on-action);
  font-family: var(--font-stack);
  font-size: var(--fs-body);
  font-weight: 600;
  cursor: pointer;
}

.primary-btn:hover:not(:disabled) {
  background: var(--c-action-hover);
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

.result-group { display: grid; gap: var(--sp-2); min-width: 0; }
/* 生成中的图片占位骨架：列宽与真实结果网格一致，数据到达后直接切换 */
.result-skeleton-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 150px), 1fr)); gap: var(--sp-2); }
.result-group h3 { display: flex; gap: var(--sp-2); align-items: baseline; margin: 0; color: var(--c-ink); font-size: var(--fs-body); }
.result-group h3 small { color: var(--c-ink-2); font-weight: 400; }
.result-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 150px), 1fr)); gap: var(--sp-2); }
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
.demo-badge {
  display: inline-block;
  padding: 0 var(--sp-2);
  border-radius: var(--r-control);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.ai-badge {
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

.limit-note {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  color: var(--c-yellow);
  background: var(--c-yellow-bg);
  border: 1px solid var(--c-yellow);
  border-radius: var(--r-card);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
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

.image-preview-trigger { position: relative; display: block; width: 100%; border: 0; padding: 0; background: none; cursor: zoom-in; border-radius: var(--r-control); }
.image-preview-trigger:focus-visible { outline: 2px solid var(--c-primary); outline-offset: 3px; }
.preview-affordance { position: absolute; inset: auto var(--sp-2) var(--sp-2) auto; display: grid; place-items: center; width: 32px; height: 32px; border-radius: 50%; color: var(--c-primary); background: var(--c-card); box-shadow: var(--shadow-card); }

.thumb img, .thumb-placeholder {
  display: block;
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  border-radius: var(--r-control);
  background: var(--c-card);
}

.thumb-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--sp-1);
  padding: var(--sp-1);
  color: var(--c-ink-2);
  font-size: .8rem;
  text-align: center;
}

.gallery-delete-backdrop {
  position: fixed;
  z-index: 110;
  inset: 0;
  display: grid;
  place-items: center;
  padding: var(--sp-3);
  background: rgb(12 35 65 / .38);
}

.gallery-delete-dialog {
  display: grid;
  gap: var(--sp-4);
  width: min(100%, 420px);
  padding: var(--bento-padding);
  background: var(--c-card);
  box-shadow: var(--shadow-panel);
}

.image-viewer { display: grid; gap: var(--sp-3); width: min(100%, 820px); max-height: calc(100dvh - 24px); padding: var(--bento-padding); background: var(--c-card); box-shadow: var(--shadow-panel); overflow: auto; }
.image-viewer-head, .image-viewer-actions { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-2); flex-wrap: wrap; }
.image-viewer-head h2 { margin: 0; font-size: var(--fs-section); overflow-wrap: anywhere; }
.preview-position { color: var(--c-ink-2); font-variant-numeric: tabular-nums; }
.image-viewer-body { min-height: 120px; display: grid; place-items: center; border-radius: var(--r-control); background: var(--c-bg); }
.image-viewer-body img { display: block; max-width: 100%; max-height: min(66dvh, 700px); object-fit: contain; }
.image-viewer-actions { justify-content: flex-end; }

.gallery-delete-heading { display: flex; align-items: center; gap: var(--sp-3); }
.gallery-delete-heading h2 { margin: 0; font-size: var(--fs-section); }
.gallery-delete-heading p { margin: var(--sp-1) 0 0; color: var(--c-ink-2); }
.gallery-delete-icon { display: grid; flex: 0 0 42px; height: 42px; place-items: center; border-radius: var(--r-control); color: var(--c-red); background: var(--c-red-bg); }
.gallery-delete-error { margin: 0; padding: var(--sp-2) var(--sp-3); border-radius: var(--r-control); color: var(--c-red); background: var(--c-red-bg); }
.gallery-delete-actions { justify-content: flex-end; }
.gallery-confirm-delete, .gallery-confirm-delete:hover {
  border-color: var(--c-red);
  background: var(--c-red);
  color: #fff;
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
