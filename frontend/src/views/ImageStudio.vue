<template>
  <section class="image-studio tool-workbench">
    <PageHeader feature="image" title="智能生图">
      <p>带入出海报告的卖点，按需生成商品主图、详情图或场景图，再预览和保存。</p>
    </PageHeader>

    <div class="tool-split">
      <form class="panel tool-panel" @submit.prevent="onGenerate">
        <h2 class="panel-title">创作控制台</h2>
        <ReportAutofill :key="reportId" :available="!product.trim() || !description.trim()"
          :disabled="genPhase === 'loading' || reportLoading" :apply="applyReport" />
        <section v-if="reportId" class="report-source" aria-label="来源报告">
          <div class="report-source-head">
            <strong>{{ props.project ? '当前商品项目' : '来源报告' }}</strong>
            <RouterLink v-if="props.project" class="action-button" :to="{ name: 'ProductProject', params: { taskId: reportId } }">返回项目</RouterLink>
            <a v-else class="action-button" :href="'#/report/' + encodeURIComponent(reportId)">查看报告 <AppIcon name="arrow" /></a>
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
          <input id="im-product" v-model="product" :disabled="genPhase === 'loading'" class="control" placeholder="如 不锈钢保温杯 500ml" />
        </div>

        <div class="tool-section">
          <h3>出图方式</h3>
          <div class="tool-actions">
            <button class="action-button" type="button" :aria-pressed="isVisualSet" :disabled="genPhase === 'loading'" @click="prepareVisualSet">
              生成商品视觉套图
            </button>
            <small v-if="isVisualSet" class="tool-muted">已选主图、卖点详情图、细节方图和场景图。可上传同一张参考图帮助保持商品外观一致。</small>
          </div>
        </div>

        <div class="row">
          <div class="field">
            <label class="label" for="im-kind">图片类型</label>
            <FieldMultiSelect v-model="kinds" input-id="im-kind" label="图片类型"
              :options="KIND_OPTIONS" :disabled="genPhase === 'loading'" />
          </div>
          <div class="field">
            <label class="label" for="im-count">每种张数</label>
            <FieldSelect v-model="count" input-id="im-count" label="每种张数" :options="COUNT_OPTIONS"
              :disabled="genPhase === 'loading'" :menu-max-height="280" />
          </div>
        </div>

        <div class="field">
          <label class="label" for="im-platform">平台构图预设（可选）</label>
          <FieldSelect v-model="platform" input-id="im-platform" label="平台构图预设"
            :options="platformOptions" :disabled="genPhase === 'loading'" />
          <p v-if="preset" class="tool-muted">
            {{ preset.hint }} <a :href="preset.source" target="_blank" rel="noopener noreferrer">官方说明</a>
            <br />仅调整商品主图构图，实际尺寸以模型输出为准。{{ kinds.includes('main') ? '' : '当前未选择商品主图。' }}
          </p>
        </div>
        <div class="row image-targets">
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
        </div>
        <MarketStyleField v-if="market" v-model="imageStyle" :market="market" purpose="image"
          :context="styleContext" :disabled="genPhase === 'loading'" />

        <div class="field">
          <label class="label" for="im-desc">卖点与画面描述（可选）</label>
          <textarea
            id="im-desc"
            v-model="description" :disabled="genPhase === 'loading'"
            class="control textarea"
            rows="3"
            placeholder="例如 白底商业摄影、正面居中、突出拉丝钢材质"
          />
        </div>

        <div class="prompt-tools">
          <button type="button" class="action-button" :disabled="!product.trim() || promptBusy || genPhase === 'loading'" @click="optimizePrompt">
            {{ promptBusy ? '正在优化…' : 'AI 优化提示词' }}
          </button>
          <p v-if="promptError" class="form-error" role="alert">{{ promptError }}</p>
          <div v-if="promptSuggestion" class="prompt-preview">
            <label class="label" for="im-suggested">核对提示词建议</label>
            <textarea id="im-suggested" v-model="promptSuggestion" class="control" rows="3" maxlength="1000" />
            <div class="tool-actions">
              <button type="button" class="action-button" :disabled="!promptSuggestion.trim() || genPhase === 'loading'" @click="useSuggestedPrompt">采用此提示词</button>
              <button type="button" class="action-button" @click="promptSuggestion = ''">关闭建议</button>
            </div>
          </div>
        </div>
        <details class="tool-section image-options" open>
          <summary>参考图与资料导入</summary>
          <div v-if="projectReferences.length" class="tool-section">
            <p class="tool-muted">选择项目里的图片作为本批参考，核对商品结构后再生成。</p>
            <div class="tool-actions">
              <button v-for="asset in projectReferences" :key="asset.id" type="button"
                class="image-preview-trigger reference-preview" :disabled="refLoading || genPhase === 'loading'"
                :aria-label="'使用项目参考图 ' + asset.id" @click="useProjectReference(asset)">
                <img :src="asset.url" :alt="KIND_LABELS[asset.kind] || asset.kind" loading="lazy" />
              </button>
            </div>
          </div>
          <div class="field" role="group" aria-labelledby="im-ref-label">
            <span id="im-ref-label" class="visually-hidden">生图素材</span>
            <FileDrop ref="referencePicker" :accept="documentFileTypes + ',' + imageFileTypes"
              title="拖入参考图或文档" hint="参考图支持 JPG / PNG，最大 8 MB。文档与表格用于带入商品资料。"
              :disabled="genPhase === 'loading' || refLoading" :read="importImageInput">
              <template #details>
                <p v-if="refLoading" class="hint" role="status">正在读取参考图…</p>
                <p v-if="refError" class="form-error reference-error" role="alert"><AppIcon name="alert" /> {{ refError }}</p>
                <div v-if="reference" class="reference-file bento-inset">
                  <button type="button" class="image-preview-trigger reference-preview" aria-label="查看参考图大图"
                    @click="openPreview([{ url: reference, label: referenceName || '参考图' }], 0)">
                    <img :src="reference" alt="参考图预览" />
                  </button>
                  <strong :title="referenceName">{{ referenceName }}</strong>
                  <button type="button" class="action-button" aria-label="移除参考图" @click="clearReference">
                    <AppIcon name="close" /> 移除
                  </button>
                </div>
              </template>
            </FileDrop>
          </div>

        </details>
        <button type="submit" class="tool-cta" :disabled="genPhase === 'loading' || reportLoading || refLoading || !kinds.length">
          {{ genPhase === 'loading' ? '生成中…' : kinds.length > 1 ? `生成 ${kinds.length * count} 张图片` : '开始生成' }}
        </button>
        <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>
      </form>

      <section class="panel tool-panel gallery-workspace" aria-label="生成结果">
        <header class="tool-head">
          <div>
            <h2 ref="galleryTitle" class="gallery-title" tabindex="-1">作品画廊</h2>
            <p>图集共 {{ images.length }} 张（上限 {{ LIMIT }} 张），收藏仅保存在此浏览器。</p>
          </div>
          <span class="tool-status" role="status" :data-tone="generationStatus.tone">{{ generationStatus.label }}</span>
        </header>
        <div v-if="genPhase === 'loading'" class="result-skeleton" role="status">
          <p class="tool-muted">{{ generationProgress }}</p>
          <div v-if="!generatedCount" class="result-skeleton-grid">
            <Skeleton v-for="index in Math.min(pendingJobs, 2)" :key="index" width="100%" height="156px" rounded="10px" />
          </div>
        </div>
        <p v-if="batchStyle && generatedCount && genPhase === 'done'" class="market-result">
          {{ marketStyleLabel(batchStyle) }} · 已确认应用于 {{ localizedCount }} / {{ generatedCount }} 张
        </p>
        <p v-for="notice in generationNotes" :key="notice" class="tool-status" data-tone="warning" role="status">{{ notice }}</p>
        <ErrorState v-if="genPhase === 'done' && failedKinds.length" :message="generationError"
          retry-label="重试未完成" @retry="retryGeneration" />

        <section class="gallery" aria-label="图集">
          <div class="gallery-head">
            <div class="tool-filters" role="group" aria-label="筛选作品">
              <button v-for="filter in galleryFilters" :key="filter.value" type="button" class="tool-filter"
                :aria-pressed="galleryFilter === filter.value" @click="setGalleryFilter(filter.value)">{{ filter.label }}</button>
            </div>
            <button v-if="canLinkBatch" type="button" class="action-button" :disabled="linking" @click="saveToProject([...recentIds])">关联本批到项目</button>
            <button v-if="batch && genPhase === 'done'" type="button" class="action-button" :disabled="reportLoading || refLoading" @click="regenerate">重新生成本批</button>
          </div>
          <div v-if="selectedIds.size" class="gallery-actions gallery-selection" aria-label="批量操作">
            <button type="button" class="ghost-btn" @click="saveSelected">保存（{{ selectedIds.size }}）</button>
            <button v-if="projectKey && galleryFilter !== 'project'" type="button" class="ghost-btn" :disabled="linking" @click="saveToProject([...selectedIds])">关联所选到项目</button>
            <button type="button" class="ghost-btn danger" @click="openDeletion()">删除（{{ selectedIds.size }}）</button>
          </div>
          <div v-if="projectKey && galleryFilter === 'project'" class="tool-actions">
            <span v-if="projectLoading" class="tool-muted" role="status">正在读取项目图集…</span>
            <template v-else-if="projectError">
              <span class="form-error" role="alert">无法读取项目图集。</span>
              <button type="button" class="action-button" @click="loadProject">重试</button>
            </template>
            <template v-else-if="localOnly.length">
              <span class="tool-muted">另有 {{ localOnly.length }} 张图片仅在此浏览器关联。</span>
              <button type="button" class="action-button" :disabled="linking" @click="saveToProject(localOnly)">同步本机关联</button>
            </template>
          </div>
          <p v-if="batchNotice" class="batch-notice" role="status">{{ batchNotice }}</p>
          <LoadingState v-if="galleryPhase === 'loading'" text="读取图集…" />
          <ErrorBanner v-else-if="galleryPhase === 'error'" :message="galleryError" :retry="() => loadGallery()" />
          <p v-if="images.length >= LIMIT" class="limit-note">图集已达 {{ LIMIT }} 张，生成前请确认需要保留的作品。</p>
          <div v-if="!visibleGallery.length && !visibleResultGroups.length && galleryPhase !== 'error' && galleryPhase !== 'loading' && genPhase !== 'loading' && !(galleryFilter === 'project' && (projectLoading || projectError))" class="tool-empty gallery-empty">
            <span class="gallery-empty-icon"><AppIcon name="image" /></span>
            <h3>{{ galleryFilter === 'project' ? '暂无已关联图片' : galleryFilter === 'saved' ? '还没有收藏的图片' : galleryFilter === 'recent' ? '本次还没有生成图片' : '开始创作你的商品视觉内容' }}</h3>
            <p class="tool-muted">{{ galleryFilter === 'project' ? '生成后可把本批图片关联到这个项目。' : galleryFilter === 'saved' ? '在图片卡片上选择收藏，即可在这里查看。' : '填写商品信息与画面要求，生成适合海外电商平台的商品图片。' }}</p>
          </div>
          <ul v-if="visibleGallery.length" class="gallery-grid">
              <li v-for="asset in visibleGallery" :key="asset.id" class="gallery-item">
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
                    @load="measure(asset.id, $event)"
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
                <p v-if="productsByAsset.get(asset.id)" class="asset-product">{{ productsByAsset.get(asset.id) }}</p>
                <time class="tool-muted">{{ assetTime(asset.created_at) }}</time>
                <small v-if="dimensions.has(asset.id)" class="tool-muted">{{ sizeText(asset.id) }}</small>
                <div class="asset-actions">
                  <button v-if="asset.url" type="button" class="action-button" @click="downloadImage(asset)">下载</button>
                  <button v-if="currentAssetKind(asset.id)" type="button" class="action-button" :disabled="genPhase === 'loading'"
                    @click="regenerateAsset(asset.id)">重生成</button>
                  <button type="button" class="action-button" :aria-pressed="favorites.has(asset.id)" @click="toggleFavorite(asset.id)">
                    {{ favorites.has(asset.id) ? '取消收藏' : '收藏' }}
                  </button>
                  <button type="button" class="action-button asset-delete" :aria-label="'删除图片 ' + asset.id" @click="openDeletion([asset.id])">删除</button>
                </div>
              </li>
          </ul>
          <section v-for="{ kind, images: results } in visibleResultGroups" :key="kind" class="result-group" :aria-label="KIND_LABELS[kind]">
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
                  <a class="action-button" :href="result.url" :download="`SailCompass.${extensionOf(result.url)}`" target="_blank" rel="noopener">下载</a>
                  <span v-if="result.demo" class="demo-badge">演示</span>
                </figcaption>
              </figure>
            </div>
          </section>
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
            <div class="image-viewer-body" :class="{ zoomed: previewZoom }">
              <p v-if="previewFailed" role="status">图片无法加载，可能已失效。</p>
              <img v-else :key="previewImage.url" :src="previewImage.url" :alt="previewImage.label" @error="previewFailed = true" />
            </div>
            <footer class="image-viewer-actions">
              <template v-if="previewList.length > 1">
                <button type="button" class="action-button" :disabled="previewIndex === 0" @click="movePreview(-1)">上一张</button>
                <button type="button" class="action-button" :disabled="previewIndex === previewList.length - 1" @click="movePreview(1)">下一张</button>
              </template>
              <button v-if="!previewFailed" class="action-button" type="button" :aria-pressed="previewZoom" @click="previewZoom = !previewZoom">
                {{ previewZoom ? '适应窗口' : '放大预览' }}
              </button>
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
import PageHeader from '@/components/common/PageHeader.vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ApiError, requestBlob } from '@/api/client'
import { dimensionHint, imagePresets, type ImagePlatform } from '@/data/imageSpecifications'
import { ask } from '@/api/endpoints/ask'
import { readProjectImages } from '@/data/productWorkspace'
import { saveProjectImages } from '@/api/endpoints/projects'
import { useToolProject } from '@/composables/useToolProject'
import { RouterLink } from 'vue-router'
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
import { assistantImageDraft, reportImagePrompt } from '@/data/reportImagePrompt'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import ErrorBanner from '@/components/common/ErrorBanner.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import { documentFileTypes, extractFile, imageFileTypes, isImageFile } from '@/api/endpoints/fileIntake'
import { fileProduct } from '@/data/fileFields'
import ErrorState from '@/components/common/ErrorState.vue'
import FieldMultiSelect from '@/components/common/FieldMultiSelect.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import MarketStyleField from '@/components/common/MarketStyleField.vue'
import { marketStyles, marketStyleLabel, matchesMarketStyle, type MarketStyle } from '@/data/marketStyles'
import { useCatalogStore } from '@/stores/catalog'
import LoadingState from '@/components/common/LoadingState.vue'
import { useSessionStore } from '@/stores/session'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { registerFormSubmit } from '@/composables/globalHotkeys'

type GenPhase = 'idle' | 'loading' | 'done'
type GalleryPhase = 'idle' | 'loading' | 'done' | 'error'
type ImageParameters = Omit<GenerateImagesBody, 'image_kind' | 'count'>
type ImageJob = { kind: ImageKind; count: number }
type Batch = { params: ImageParameters; jobs: ImageJob[]; platform?: ImagePlatform }
type PreviewImage = { assetId?: number; url: string; demo: boolean; localized: boolean }
type PreviewEntry = { url: string; label: string }

const LIMIT = 60
const catalog = useCatalogStore()
const platform = ref<ImagePlatform>('')
const platformOptions = [{ label: '通用构图', value: '' as const }, ...imagePresets]
const preset = computed(() => imagePresets.find(item => item.value === platform.value))
const dimensions = ref(new Map<number, [number, number]>())
function measure(id: number, event: Event) {
  const image = event.currentTarget as HTMLImageElement
  dimensions.value.set(id, [image.naturalWidth, image.naturalHeight])
}
function sizeText(id: number) {
  const size = dimensions.value.get(id)
  return size ? dimensionHint(platform.value, ...size) : ''
}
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
  { value: 'main', label: '商品主图' },
  { value: 'detail', label: '商品详情图' },
  { value: 'detail_square', label: '详情方图（细节）' },
  { value: 'scene', label: '商品场景图' },
  { value: 'other', label: '其他（品牌宣传图）' },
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
const props = defineProps<{ report?: unknown; mode?: unknown; project?: boolean; gallery?: unknown; assistant?: unknown; targetMarket?: unknown }>()
const reportId = computed(() => typeof props.report === 'string' ? props.report.trim() : '')
const imported = ref<(ReturnType<typeof reportImagePrompt> & { product: string; demo: boolean }) | null>(null)
const reportLoading = ref(false)
const reportNotice = ref('')
const reportError = ref('')
const kinds = ref<ImageKind[]>(['main'])
const visualSet: readonly ImageKind[] = ['main', 'detail', 'detail_square', 'scene']
const isVisualSet = computed(() => kinds.value.length === visualSet.length && visualSet.every(kind => kinds.value.includes(kind)))
const count = ref(1)
function prepareVisualSet() {
  kinds.value = [...visualSet]
  count.value = 1
}
watch(() => props.mode, (mode) => {
  const kind = KIND_OPTIONS.find(item => item.value === mode)?.value
  if (kind && genPhase.value !== 'loading') kinds.value = [kind]
})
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
const initialKind = KIND_OPTIONS.find(item => item.value === props.mode)?.value
if (initialKind) kinds.value = [initialKind]
const batch = ref<Batch>()
const batchProjectId = ref('')
const promptSuggestion = ref('')
const promptError = ref('')
const promptBusy = ref(false)
let promptRequest: AbortController | undefined
watch([product, description, kinds, scene, market], () => {
  promptRequest?.abort()
  promptRequest = undefined
  promptBusy.value = false
  promptSuggestion.value = promptError.value = ''
}, { flush: 'sync' })

async function optimizePrompt() {
  if (promptBusy.value || genPhase.value === 'loading' || !product.value.trim()) return
  const request = new AbortController()
  promptRequest = request
  promptBusy.value = true
  promptSuggestion.value = promptError.value = ''
  const question = [
    '把下面的资料整理成一段中文电商商品生图提示词，只输出提示词正文。建议构图、布光、背景和色调。',
    '保持商品结构、颜色和规格。不要编造未提供的商品特性、认证或文字。控制在 450 字以内。',
    '商品：' + product.value.trim().slice(0, 120),
    '图片：' + styleContext.value,
    market.value && '目标市场：' + market.value,
    description.value && '要求：' + description.value.trim().slice(0, 700),
  ].filter(Boolean).join('\n')
  try {
    const result = await ask(question, [], undefined, { signal: request.signal })
    if (request.signal.aborted) return
    if (!result || result.demo !== false || !result.answer?.trim()) throw new Error('当前没有可用的真实模型建议，请检查文本模型设置。')
    promptSuggestion.value = result.answer.trim().slice(0, 1000)
  } catch (cause) {
    if (!request.signal.aborted) promptError.value = cause instanceof Error ? cause.message : '暂时无法优化提示词。'
  } finally {
    if (promptRequest === request) {
      promptRequest = undefined
      promptBusy.value = false
    }
  }
}
function useSuggestedPrompt() {
  const text = promptSuggestion.value.trim()
  if (text && genPhase.value !== 'loading') description.value = text
}
const generated = ref<Partial<Record<ImageKind, PreviewImage[]>>>({})
const generationNotes = ref(new Set<string>())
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
const session = useSessionStore()
const baseGalleryFilters = [
  { value: 'all', label: '全部图片' }, { value: 'saved', label: '已收藏' }, { value: 'recent', label: '本次生成' },
  { value: 'main', label: '主图' }, { value: 'detail', label: '详情图' }, { value: 'scene', label: '场景图' },
  { value: 'other', label: '其他（广告等）' },
] as const
type GalleryFilter = typeof baseGalleryFilters[number]['value'] | 'project'
const galleryFilters = computed(() => props.project && reportId.value
  ? [...baseGalleryFilters, { value: 'project' as const, label: '项目图片' }]
  : baseGalleryFilters)
const galleryFilter = ref<GalleryFilter>(props.project && props.gallery === 'project' ? 'project' : 'all')
const { data: projectFiles, key: projectKey, load: loadProject, loading: projectLoading, error: projectError } =
  useToolProject(reportId, () => Boolean(props.project))
const linking = ref(false)
const linkedProjectImages = computed(() => new Set(projectFiles.value?.images.map(asset => asset.id)))
const projectReferences = computed(() => (projectFiles.value?.images ?? [])
  .filter(asset => !asset.demo && /^\/api\/v1\/images\/\d+\/content\.(?:png|jpg)$/.test(asset.url)).slice(0, 5))
let referenceRequest: AbortController | undefined
async function useProjectReference(asset: ImageAsset) {
  if (refLoading.value || genPhase.value === 'loading' || !projectReferences.value.includes(asset)) return
  const request = new AbortController()
  const key = projectKey.value
  referenceRequest = request
  refLoading.value = true
  refError.value = ''
  try {
    const { blob } = await requestBlob(asset.url, { signal: request.signal })
    if (request.signal.aborted || key !== projectKey.value) return
    setReference(new File([blob], '项目参考图 ' + asset.id, { type: blob.type }))
  } catch {
    if (!request.signal.aborted && key === projectKey.value) refError.value = '项目参考图读取失败，请重新选择。'
  } finally {
    if (referenceRequest === request && !referenceReader) refLoading.value = false
  }
}
const localOnly = computed(() => {
  if (!projectFiles.value || !session.user) return []
  const localIds = new Set(readProjectImages(session.user.id, reportId.value))
  return images.value.filter(asset => localIds.has(asset.id) && !linkedProjectImages.value.has(asset.id)).map(asset => asset.id)
})
const favoriteKey = computed(() => `sailcompass:image-favorites:${session.user?.id ?? 'guest'}`)
const favorites = ref(new Set<number>())
const productsByAsset = ref(new Map<number, string>())
const recentIds = computed(() => {
  const results = resultGroups.value.flatMap((group) => group.images)
  const ids = new Set(results.map(({ assetId }) => assetId))
  const urls = new Set(results.map(({ url }) => url))
  return new Set(images.value.filter(({ id, url }) => ids.has(id) || urls.has(url)).map(({ id }) => id))
})
const visibleGallery = computed(() => galleryFilter.value === 'project'
  ? (projectFiles.value?.images || []).map(asset => ({ ...asset, url: safeImageUrl(asset.url) }))
  : images.value.filter(({ id, kind }) => {
  const filter = galleryFilter.value
  if (filter === 'all') return true
  if (filter === 'saved') return favorites.value.has(id)
  if (filter === 'recent') return recentIds.value.has(id)
  return filter === kind || (filter === 'detail' && kind === 'detail_square')
}))
const canLinkBatch = computed(() => Boolean(props.project && session.user && reportId.value
  && batchProjectId.value === reportId.value && genPhase.value === 'done' && recentIds.value.size))
async function saveToProject(ids: number[]) {
  const key = projectKey.value
  if (!key || linking.value || !ids.length) return
  linking.value = true
  batchNotice.value = ''
  try {
    await saveProjectImages(reportId.value, ids)
    if (disposed || key !== projectKey.value) return
    batchNotice.value = `已将 ${ids.length} 张图片关联到商品项目。`
    setGalleryFilter('project')
    await loadProject()
  } catch {
    if (key === projectKey.value) batchNotice.value = '关联失败，请核对项目和图片后重试。'
  } finally {
    linking.value = false
  }
}
const visibleResultGroups = computed(() => {
  const filter = galleryFilter.value
  if (filter === 'saved' || filter === 'project') return []
  const urls = new Set(visibleGallery.value.map(({ url }) => url))
  return resultGroups.value.flatMap(({ kind, images: results }) => {
    if (filter !== 'recent' && filter !== 'all' && filter !== kind && !(filter === 'detail' && kind === 'detail_square')) return []
    const unique = results.filter(({ url }) => !urls.has(url))
    return unique.length ? [{ kind, images: unique }] : []
  })
})
const generationStatus = computed(() => {
  if (genPhase.value === 'idle') return { label: '等待生成', tone: 'neutral' }
  if (genPhase.value === 'loading') return { label: '正在生成', tone: 'info' }
  if (failedKinds.value.length) return generatedCount.value
    ? { label: `已生成 ${generatedCount.value} 张 · 部分失败`, tone: 'warning' }
    : { label: '生成失败', tone: 'danger' }
  return generatedCount.value ? { label: `已生成 ${generatedCount.value} 张图片`, tone: 'success' }
    : { label: '本批图片已移除', tone: 'neutral' }
})

watch(favoriteKey, (key) => {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(key) || '[]')
    favorites.value = new Set(Array.isArray(stored) ? stored.filter(Number.isSafeInteger) : [])
  } catch {
    favorites.value = new Set()
  }
}, { immediate: true })

function toggleFavorite(id: number): void {
  const next = new Set(favorites.value)
  const added = !next.delete(id)
  if (added) next.add(id)
  try {
    localStorage.setItem(favoriteKey.value, JSON.stringify([...next]))
    favorites.value = next
    if (!added && galleryFilter.value === 'saved') {
      selectedIds.value.delete(id)
      void nextTick(() => galleryTitle.value?.focus({ preventScroll: true }))
    }
    batchNotice.value = added ? '已收藏到此浏览器。' : '已取消收藏。'
  } catch {
    batchNotice.value = '浏览器无法保存收藏。'
  }
}

function setGalleryFilter(value: typeof galleryFilter.value): void {
  galleryFilter.value = value
  selectedIds.value = new Set()
}

function assetTime(value: number): string {
  const date = new Date(value * 1000)
  return Number.isFinite(date.getTime()) ? date.toLocaleString('zh-CN') : '时间未提供'
}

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
const previewZoom = ref(false)
const previewImage = computed(() => previewList.value[previewIndex.value])
useFocusTrap(previewDialog, computed(() => Boolean(previewImage.value)), closePreview)

function openPreview(entries: PreviewEntry[], index: number) {
  if (!entries[index]?.url) return
  previewIndex.value = index
  previewZoom.value = false
  previewFailed.value = false
  previewList.value = entries
}

function closePreview() { previewList.value = [] }

function movePreview(offset: number) {
  const index = previewIndex.value + offset
  if (!previewList.value[index]) return
  previewZoom.value = false
  previewFailed.value = false
  previewIndex.value = index
}

function previewResults(kind: ImageKind, results: PreviewImage[], index: number) {
  openPreview(results.map(({ url }, cursor) => ({ url, label: `${KIND_LABELS[kind]} ${cursor + 1}` })), index)
}

function previewGallery(id: number) {
  const available = visibleGallery.value.filter((asset) => asset.url && failedThumbnails.value.get(asset.id) !== asset.url)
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

watch([reportId, () => props.assistant, () => props.targetMarket], async ([id, assistant, target], _, onCleanup) => {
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
    const requested = assistant === 'visual' && typeof target === 'string' ? target.trim().slice(0, 80) : ''
    const suggestedMarket = requested || task.info.market?.trim() || ''
    const prompt = assistant === 'visual' ? assistantImageDraft(task, suggestedMarket) : reportImagePrompt(task)
    imported.value = { ...prompt, product: name, demo: Boolean(task.demo) }
    if (!product.value.trim()) product.value = name
    if (!description.value.trim()) appendReportPoints()
    if (assistant === 'visual') reportNotice.value = '小罗盘已准备创作草稿，请核对参数。点击生成后才会调用图片模型。'
    if (props.project && suggestedMarket && !productMismatch.value) {
      await catalog.load()
      if (!request.signal.aborted && !market.value && marketOptions.value.some(option => option.value === suggestedMarket)) {
        market.value = suggestedMarket
      }
    }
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
  await startBatch({ params, jobs, platform: platform.value })
}

async function startBatch(nextBatch: Batch): Promise<void> {
  if (genPhase.value === 'loading') return
  formError.value = batchNotice.value = ''
  batch.value = nextBatch
  generationNotes.value.clear()
  batchProjectId.value = props.project && reportId.value && imported.value && !reportLoading.value
    && nextBatch.params.product === imported.value.product ? reportId.value : ''
  generated.value = {}
  failures.value = {}
  setGalleryFilter('recent')
  await runGeneration(nextBatch.params, nextBatch.jobs)
}

function currentAssetKind(id: number): ImageKind | undefined {
  return resultGroups.value.find(({ images: results }) => results.some(({ assetId }) => assetId === id))?.kind
}

function regenerateAsset(id: number): void {
  const kind = currentAssetKind(id)
  if (batch.value && kind && !reportLoading.value && !refLoading.value) {
    void startBatch({ ...batch.value, jobs: [{ kind, count: 1 }] })
  }
}

function regenerate(): void {
  if (batch.value && !reportLoading.value && !refLoading.value) void startBatch(batch.value)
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
    const composition = kind === 'main' && imagePresets.find(item => item.value === batch.value?.platform)
    const result = await generateImages({
      ...params, image_kind: kind, count,
      ...(composition ? { description: [params.description, composition.prompt].filter(Boolean).join('\n') } : {}),
    })
    if (disposed) return
    if (result.note || result.consistency_degraded) generationNotes.value.add(result.note || '参考图未能复用，请逐张检查商品外观。')
    const localized = Boolean(batchStyle.value && !result.demo && matchesMarketStyle(batchStyle.value, result.localization))
    const previews = result.images.flatMap((item) => {
      const url = safeImageUrl(item?.url) || safeImageUrl(item?.image_path) || safeImageUrl(item?.image_url) || safeImageUrl(item?.image_b64)
      if (!url) return []
      const assetId = typeof item.id === 'number' && Number.isSafeInteger(item.id) ? item.id : undefined
      if (assetId !== undefined) productsByAsset.value.set(assetId, params.product)
      return [{ url, assetId, demo: Boolean(result.demo), localized }]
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
  referenceRequest?.abort()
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
  const targets = visibleGallery.value.filter((asset) => selectedIds.value.has(asset.id) && asset.url)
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

function openDeletion(ids = [...selectedIds.value]): void {
  if (confirmOpen.value || !ids.length) return
  deleteIds.value = ids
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
    const deletedUrls = new Set(images.value.filter(({ id }) => deleted.has(id)).map(({ url }) => url))
    images.value = images.value.filter(({ id }) => !deleted.has(id))
    for (const { kind, images: results } of resultGroups.value) {
      generated.value[kind] = results.filter(({ assetId, url }) => !deletedUrls.has(url) && (assetId === undefined || !deleted.has(assetId)))
    }
    const remainingFavorites = new Set([...favorites.value].filter((id) => !deleted.has(id)))
    favorites.value = remainingFavorites
    try { localStorage.setItem(favoriteKey.value, JSON.stringify([...remainingFavorites])) } catch { /* The deletion is already confirmed by the server. */ }
    selectedIds.value = new Set([...selectedIds.value].filter((id) => !deleted.has(id)))
    galleryPhase.value = images.value.length ? 'done' : 'idle'
    batchNotice.value = `已删除 ${deleted.size} 张图片`
    if (projectKey.value) void loadProject()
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
  referenceRequest?.abort()
  promptRequest?.abort()
  deleteRequest?.abort()
  referenceReader?.abort()
})
</script>

<style scoped src="./toolWorkbench.css"></style>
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

.reference-file { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: var(--sp-2); padding: var(--sp-2); }
.reference-file strong { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.reference-preview img { display: block; width: 60px; height: 48px; object-fit: contain; border-radius: 8px; }
.reference-error { display: flex; align-items: flex-start; gap: var(--sp-1); padding: var(--sp-2); border-radius: var(--r-control); background: var(--c-red-bg); }

.form-error {
  margin: 0;
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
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


.prompt-tools, .prompt-preview { display: grid; justify-items: start; gap: 6px; }
.prompt-preview { width: 100%; padding: 10px; border: 1px solid var(--tool-line); border-radius: 10px; background: var(--tool-bg); }
.image-studio { --tool-left: 38fr; --tool-right: 62fr; }
.image-options summary { cursor: pointer; font-weight: 650; margin-bottom: 8px; }
.gallery { padding-top: 0; border-top: 0; }
.gallery-head { border-bottom: 1px solid var(--tool-line); padding-bottom: 10px; }
.gallery-grid { grid-template-columns: repeat(auto-fill, minmax(min(100%, 188px), 1fr)); }
.gallery-item { padding: 9px; gap: 6px; background: #fff; }
.gallery-item .thumb img { object-fit: contain; background: var(--tool-bg); }
.asset-actions { display: flex; flex-wrap: wrap; gap: 4px; }
.asset-actions .action-button { min-height: 38px; padding-inline: 5px; font-size: .78rem; }
.asset-actions .asset-delete { color: var(--tool-danger); }
.asset-product { margin: 0; font-weight: 650; overflow-wrap: anywhere; }
.gallery-selection { padding-block: 4px; }
.gallery-empty-icon { display: grid; place-items: center; width: 42px; height: 42px; border-radius: 11px; background: #def0fc; color: var(--tool-blue); font-size: 21px; }
.image-viewer-body.zoomed { display: block; max-height: min(66dvh, 700px); overflow: auto; }
.image-viewer-body.zoomed img { max-width: none; max-height: none; min-width: 150%; }
@media (max-width: 420px) {
  .gallery-grid { grid-template-columns: repeat(2,minmax(0,1fr)); gap: 8px; }
  .gallery-item { padding: 6px; }
}

</style>
