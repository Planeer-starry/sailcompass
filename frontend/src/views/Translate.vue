<template>
  <section class="translate">
    <header class="workspace-header">
      <WorkspaceHeading feature="translate" title="翻译">
        <p>粘贴、上传或拍摄材料，查看多语译文与中文对照，便于核对型号和认证编号。</p>
      </WorkspaceHeading>
    </header>

    <div class="workspace-split">
      <form class="panel bento-card" @submit.prevent="onSubmit">
        <h2 class="panel-title">原文</h2>
        <ReportAutofill :available="canFillFromReport" :disabled="phase === 'loading'" :apply="applyReport" />
        <FileDrop :accept="documentFileTypes" title="拖入附件作为翻译原文"
          hint="支持 DOCX、文字版 PDF、表格和纯文本。" :disabled="phase === 'loading'" :read="importTranslationFile" />
        <DocumentPhotoImport :original="text" :disabled="phase === 'loading'" @apply="applyPhotoText" />

        <div class="field">
          <label class="label" for="tr-doctype">材料类型</label>
          <FieldSelect v-model="docType" input-id="tr-doctype" label="材料类型" :options="docTypeOptions" />
          <input
            v-if="docType === '自定义'"
            v-model="customType"
            class="control"
            placeholder="填写材料类型，如 包装标签"
            aria-label="自定义材料类型"
          />
        </div>

        <div class="field">
          <label class="label" for="tr-text">原文</label>
          <textarea
            id="tr-text"
            ref="sourceInput"
            v-model="text"
            class="control textarea"
            rows="10"
            placeholder="粘贴要翻译的说明书、上架文案或合同原文"
          />
          <p class="hint">{{ sourceLength }} / {{ MAX_TRANSLATION_SOURCE.toLocaleString() }} 字</p>
        </div>

        <div class="field">
          <label class="label" for="tr-terms">术语要求（可选）</label>
          <textarea
            id="tr-terms"
            v-model="terms"
            class="control textarea"
            rows="2"
            placeholder="品牌名、固定写法等，如 BrandX 统一写法"
          />
        </div>

        <div class="field-row">
          <div class="field">
            <label class="label" for="tr-market">目标市场（可选）</label>
            <FieldSelect v-model="market" input-id="tr-market" label="目标市场" :options="marketOptions"
              :menu-max-height="320" />
          </div>
          <div class="field">
            <label class="label" for="tr-platform">目标平台（可选）</label>
            <FieldSelect v-model="platform" input-id="tr-platform" label="目标平台" :options="platformOptions"
              :menu-max-height="320" />
          </div>
        </div>
        <MarketStyleField v-if="docType === DOC_TYPES[0] && market" v-model="copyStyle"
          :market="market" purpose="copy" :context="platform ? `平台为${platform}` : undefined"
          :disabled="phase === 'loading'" />
        <p v-else class="hint">{{ docType === DOC_TYPES[0] ? '选择目标市场后可设置商品上架文案风格。' : '按原结构和术语翻译。' }}</p>

        <fieldset class="field lang-field">
          <legend class="label">目标语言（最多 {{ MAX_LANGS }} 种，已选 {{ selected.length }}/{{ MAX_LANGS }}）</legend>
          <div v-if="catalog.loading && !catalog.languages.length" class="catalog-skeleton" role="status" aria-label="语言列表加载中">
            <Skeleton :count="6" width="96px" height="40px" rounded="999px" />
          </div>
          <ErrorState
            v-else-if="catalog.error && !catalog.languages.length"
            message="语言列表加载失败"
            @retry="reloadCatalog"
          />
          <EmptyState v-else-if="!catalog.languages.length" title="暂无可选语言" desc="请稍后重试。" />
          <LanguageChips v-else :languages="catalog.languages" :selected="selected" :limit="MAX_LANGS" @toggle="toggleLang" />
          <p v-if="selected.length >= MAX_LANGS" class="hint">已达到 {{ MAX_LANGS }} 种语言上限，取消一个后可再选。</p>
        </fieldset>

        <button type="submit" class="primary-btn" :disabled="phase === 'loading'">
          {{ phase === 'loading' ? '翻译中…' : '开始翻译' }}
        </button>
      </form>

      <section class="panel bento-card" aria-label="翻译结果">
        <h2 class="panel-title">译文</h2>

        <EmptyState v-if="phase === 'idle'" title="译文会显示在这里" />
        <div v-else-if="phase === 'loading'" class="result-skeleton" role="status" aria-label="翻译中">
          <Skeleton width="34%" height="30px" rounded="999px" />
          <Skeleton :count="4" width="100%" height="14px" />
          <Skeleton width="72%" height="14px" />
        </div>
        <ErrorState v-else-if="phase === 'error'" :message="error" @retry="onSubmit" />

        <template v-else>
          <SuccessState :text="`翻译完成 · ${sections.length} 种语言${result?.demo ? '（演示）' : ''}`" />
          <p v-if="requestedStyle" class="hint">{{ marketStyleLabel(requestedStyle) }} ·
            {{ result && !result.demo && matchesMarketStyle(requestedStyle, result.localization) ? '已应用' : '服务未确认应用所选风格' }}</p>
          <p v-if="result?.demo" class="demo-note">
            {{ result.degraded ? '模型繁忙，以下是演示内容。请稍后重试以获取完整译文。' : '演示模式：仅生成术语与占位结构，配置文本模型后输出完整译文。' }}
          </p>

          <template v-if="sections.length">
            <div class="lang-tabs" role="tablist" aria-label="译文语言">
              <button
                v-for="section in sections"
                :key="section.lang"
                type="button"
                class="tab"
                role="tab"
                :aria-selected="selectedLang === section.lang"
                :class="{ active: selectedLang === section.lang }"
                @click="selectLang(section.lang)"
              >
                {{ langLabel(section.lang) }}
              </button>
            </div>

            <div v-if="currentSection" class="result-block" role="tabpanel">
              <div class="result-head">
                <h3 class="result-lang">{{ langLabel(currentSection.lang) }} · {{ currentSection.lang }}</h3>
                <div class="result-actions">
                  <button type="button" class="ghost-btn" @click="copyText(currentBlock)">复制当前译文</button>
                  <button type="button" class="ghost-btn" @click="copyText(result?.translation ?? '')">复制全文</button>
                </div>
              </div>

              <div class="md" v-html="renderMarkdown(currentSection.body)"></div>

              <section class="zh-block" aria-label="中文对照">
                <h4 class="zh-title">中文对照</h4>
                <div class="md" v-html="renderMarkdown(currentSection.zh || ZH_FALLBACK)"></div>
              </section>
            </div>
          </template>

          <EmptyState v-else title="未解析到语言分节" desc="模型未按语言分节输出，请查看全文。" />
        </template>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { MAX_TRANSLATION_SOURCE } from '@/api/endpoints/photoIntake'
import type { CatalogGroup } from '@/api/endpoints/catalog'
import type { Task } from '@/api/endpoints/tasks'
import { translate, type TranslateResult } from '@/api/endpoints/translate'
import EmptyState from '@/components/common/EmptyState.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import { documentFileTypes, extractFile } from '@/api/endpoints/fileIntake'
import FieldSelect from '@/components/common/FieldSelect.vue'
import MarketStyleField from '@/components/common/MarketStyleField.vue'
import { marketStyles, marketStyleLabel, matchesMarketStyle, type MarketStyle, type MarketStyleApplied } from '@/data/marketStyles'
import ErrorState from '@/components/common/ErrorState.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import ReportAutofill from '@/components/report/ReportAutofill.vue'
import { fillReportBlanks, reportCatalogValue, reportLanguages } from '@/data/reportAutofill'
import { messageFor } from '@/data/errorMessages'
import { parseTranslationSections, type TranslationSection } from '@/data/translationSections'
import LanguageChips from '@/components/common/LanguageChips.vue'
import { registerFormSubmit } from '@/composables/globalHotkeys'
import { useToast } from '@/composables/useToast'
import SuccessState from '@/components/common/SuccessState.vue'
import DocumentPhotoImport from '@/components/translate/DocumentPhotoImport.vue'
import { useCatalogStore } from '@/stores/catalog'

type Phase = 'idle' | 'loading' | 'done' | 'error'

const DOC_TYPES = ['商品上架文案', '产品说明书', '商务合同', '其他', '自定义']
const MAX_LANGS = 3
const ZH_FALLBACK = '演示模式未输出中文对照；配置文本模型后将输出与译文对应的中文对照。'

const catalog = useCatalogStore()
const docTypeOptions = DOC_TYPES.map((value) => ({ value, label: value }))
const marketOptions = computed(() => translationOptions(catalog.markets))
const platformOptions = computed(() => translationOptions(catalog.platforms))

function translationOptions(groups: CatalogGroup[]) {
  return [
    { value: '', label: '未提供（按通用规则）' },
    ...groups.flatMap(({ group, items }) => items.map((value) => ({ value, label: value, group }))),
  ]
}

const docType = ref(DOC_TYPES[0])
const customType = ref('')
const text = ref('')
const sourceInput = ref<HTMLTextAreaElement>()
const sourceLength = computed(() => Array.from(text.value.trim()).length)
const terms = ref('')
const market = ref('')
const copyStyle = ref<MarketStyle>()
watch(market, () => { copyStyle.value = undefined }, { flush: 'sync' })
const platform = ref('')
const selected = ref<string[]>([])
const canFillFromReport = computed(() =>
  (docType.value === DOC_TYPES[0] && !text.value.trim()) || !market.value || !platform.value || !selected.value.length,
)

const phase = ref<Phase>('idle')
const error = ref('')
const result = ref<TranslateResult | null>(null)
const requestedStyle = ref<MarketStyleApplied>()
const requested = ref<string[]>([])
const selectedLang = ref('')
const toast = useToast()

const sections = computed<TranslationSection[]>(() => {
  const markdown = result.value?.translation ?? ''
  const parsed = parseTranslationSections(markdown)
  if (parsed.length) return parsed
  if (!markdown.trim()) return []
  // 模型未按 `## 语言` 分节时退化为单块，仍保留可读输出。
  return [{ lang: requested.value[0] ?? '译文', body: markdown, zh: '' }]
})

const currentSection = computed<TranslationSection | null>(
  () => sections.value.find((item) => item.lang === selectedLang.value) ?? sections.value[0] ?? null,
)

const currentBlock = computed(() => {
  const section = currentSection.value
  if (!section) return ''
  return `## ${section.lang}\n\n${section.body}\n\n### 中文对照\n\n${section.zh || ZH_FALLBACK}`.trim()
})

const effectiveDocType = computed(() => (docType.value === '自定义' ? customType.value.trim() : docType.value))

function langLabel(lang: string): string {
  return catalog.languages.find((item) => item.value === lang)?.zh ?? lang
}

function renderMarkdown(markdown: string): string {
  if (!markdown) return ''
  return DOMPurify.sanitize(marked.parse(markdown, { async: false }))
}

function toggleLang(lang: string): void {
  if (selected.value.includes(lang)) {
    selected.value = selected.value.filter((item) => item !== lang)
    return
  }
  // 上限校验放在处理函数里，避免禁用态元素被脚本触发后越界。
  if (selected.value.length >= MAX_LANGS) return
  selected.value = [...selected.value, lang]
}

function selectLang(lang: string): void {
  selectedLang.value = lang

}

function reloadCatalog(): void {
  void catalog.load(true)
}

function applyPhotoText(source: string): void {
  text.value = source
  error.value = ''
  result.value = null
  phase.value = 'idle'
  void nextTick(() => sourceInput.value?.focus())
}

async function importTranslationFile(file: File, signal: AbortSignal) {
  const content = await extractFile(file, signal)
  if (signal.aborted || phase.value === 'loading') return
  if (content.truncated || Array.from(content.text).length > MAX_TRANSLATION_SOURCE) {
    throw new Error('原文超过翻译上限，请拆分成 12,000 字以内的文件。')
  }
  applyPhotoText(content.text)
  return '原文已填入，可选择目标语言后翻译。'
}

function applyReport(task: Task): boolean {
  const next = { text: text.value, market: market.value, platform: platform.value }
  const { info } = task
  const original = task.sections?.listing?.trim() || info.selling_points?.trim()
  const validSource = original && Array.from(original).length <= MAX_TRANSLATION_SOURCE
  const filled = fillReportBlanks(next, {
    text: docType.value === DOC_TYPES[0] && validSource ? original : undefined,
    market: reportCatalogValue(info.market, catalog.markets.flatMap(({ items }) => items)),
    platform: reportCatalogValue(info.platform, catalog.platforms.flatMap(({ items }) => items)),
  })
  if (filled) {
    if (next.text !== text.value) {
      error.value = ''
      result.value = null
      phase.value = 'idle'
    }
    text.value = next.text
    market.value = next.market
    platform.value = next.platform
  }
  const languages = !selected.value.length ? reportLanguages(info.languages, catalog.languages, MAX_LANGS) : []
  if (languages.length) selected.value = languages
  return filled || languages.length > 0
}

async function copyText(value: string): Promise<void> {
  if (!value.trim()) {
    toast.info('没有可复制的内容')
    return
  }
  if (await writeClipboard(value)) toast.success('已复制到剪贴板')
  else toast.error('复制失败，请手动选择文本复制')
}

async function writeClipboard(value: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value)
      return true
    }
  } catch {
    // 无权限或非安全上下文时降级到 execCommand。
  }
  try {
    const area = document.createElement('textarea')
    area.value = value
    area.setAttribute('readonly', '')
    area.style.position = 'fixed'
    area.style.opacity = '0'
    document.body.append(area)
    area.select()
    const ok = document.execCommand('copy')
    area.remove()
    return ok
  } catch {
    return false
  }
}

async function onSubmit(): Promise<void> {
  if (phase.value === 'loading') return

  error.value = ''
  if (!text.value.trim()) {
    phase.value = 'error'
    error.value = '请先输入要翻译的原文'
    return
  }
  if (sourceLength.value > MAX_TRANSLATION_SOURCE) {
    phase.value = 'error'
    error.value = '原文太长，请控制在 12,000 字以内'
    return
  }
  if (!selected.value.length) {
    phase.value = 'error'
    error.value = '请选择至少 1 种目标语言'
    return
  }
  if (docType.value === '自定义' && !customType.value.trim()) {
    phase.value = 'error'
    error.value = '请填写自定义材料类型'
    return
  }

  phase.value = 'loading'
  result.value = null
  requested.value = [...selected.value]
  requestedStyle.value = docType.value === DOC_TYPES[0] && market.value
    ? { market: market.value, market_style: copyStyle.value ?? marketStyles(market.value, 'copy')[0].value }
    : undefined
  try {
    result.value = await translate(
      text.value.trim(),
      effectiveDocType.value,
      requested.value,
      terms.value.trim(),
      market.value,
      platform.value,
      undefined,
      requestedStyle.value?.market_style,
    )
    phase.value = 'done'
    selectedLang.value = sections.value[0]?.lang ?? ''
  } catch (err) {
    phase.value = 'error'
    error.value = err instanceof Error ? err.message : String(err)
    toast.error(messageFor(err))
  }
}

// Cmd/Ctrl + Enter 提交当前表单。
onBeforeUnmount(registerFormSubmit(() => {
  if (phase.value !== 'loading') void onSubmit()
}))

onMounted(() => {
  void catalog.load()
})
</script>

<style scoped>
.hint {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

/* 加载骨架：与真实结果区布局接近，数据到达后直接切换避免闪烁 */
.catalog-skeleton { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.result-skeleton { display: grid; gap: var(--sp-3); min-width: 0; }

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
  padding: 0;
  border: 0;
}

.field-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--sp-3);
  min-width: 0;
}

.label {
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  font-weight: 600;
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

.demo-note {
  margin: 0;
  color: var(--c-yellow);
  background: var(--c-yellow-bg);
  border: 1px solid var(--c-yellow);
  border-radius: var(--r-card);
  padding: var(--sp-2) var(--sp-3);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.lang-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.tab {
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

.tab.active {
  background: var(--c-selected);
  border-color: var(--c-primary);
  color: var(--c-primary);
  font-weight: 600;
}

.tab:focus-visible,
.ghost-btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.result-block {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  min-width: 0;
}

.result-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
}

.result-lang {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section-m);
  line-height: var(--lh-section-m);
  overflow-wrap: anywhere;
}

.result-actions {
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


.md,
.zh-block .md {
  padding: var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-bg);
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.md :deep(p),
.md :deep(ul),
.md :deep(ol) {
  margin: 0 0 var(--sp-2);
}

.md :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 0 0 var(--sp-2);
}

.md :deep(th),
.md :deep(td) {
  border: 1px solid var(--c-line);
  padding: var(--sp-1) var(--sp-2);
  text-align: left;
  vertical-align: top;
}

.md :deep(blockquote) {
  margin: 0 0 var(--sp-2);
  padding-left: var(--sp-3);
  border-left: 2px solid var(--c-line);
  color: var(--c-ink-2);
}

.zh-block {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding-top: var(--sp-3);
  border-top: 1px dashed var(--c-line);
}

.zh-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  font-weight: 600;
}

@media (max-width: 767px) {

  .field-row {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
