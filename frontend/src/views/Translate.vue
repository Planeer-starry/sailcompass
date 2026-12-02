<template>
  <section class="translate">
    <header class="page-head">
      <p class="kicker">多语翻译 · 保留型号与认证编号</p>
      <h1 class="title">翻译</h1>
      <p class="desc">粘贴原文或拍摄文档，选择目标语言后查看译文与中文对照。</p>
    </header>

    <div class="layout">
      <form class="panel" @submit.prevent="onSubmit">
        <h2 class="panel-title">原文</h2>
        <DocumentPhotoImport :original="text" :disabled="phase === 'loading'" @apply="applyPhotoText" />

        <div class="field">
          <label class="label" for="tr-doctype">材料类型</label>
          <select id="tr-doctype" v-model="docType" class="control">
            <option v-for="item in DOC_TYPES" :key="item" :value="item">{{ item }}</option>
          </select>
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
            <select id="tr-market" v-model="market" class="control" aria-label="目标市场">
              <option value="">未提供（按通用规则）</option>
              <optgroup v-for="group in catalog.markets" :key="group.group" :label="group.group">
                <option v-for="item in group.items" :key="item" :value="item">{{ item }}</option>
              </optgroup>
            </select>
          </div>
          <div class="field">
            <label class="label" for="tr-platform">目标平台（可选）</label>
            <select id="tr-platform" v-model="platform" class="control" aria-label="目标平台">
              <option value="">未提供（按通用规则）</option>
              <optgroup v-for="group in catalog.platforms" :key="group.group" :label="group.group">
                <option v-for="item in group.items" :key="item" :value="item">{{ item }}</option>
              </optgroup>
            </select>
          </div>
        </div>
        <p class="hint">商品上架文案会按市场与平台调整表达；其它材料类型只保留原结构与术语。</p>

        <fieldset class="field lang-field">
          <legend class="label">目标语言（最多 3 种，已选 {{ selected.length }}/{{ MAX_LANGS }}）</legend>
          <LoadingState v-if="catalog.loading && !catalog.languages.length" text="语言加载中…" />
          <ErrorState
            v-else-if="catalog.error && !catalog.languages.length"
            message="语言列表加载失败"
            @retry="reloadCatalog"
          />
          <EmptyState v-else-if="!catalog.languages.length" title="暂无可选语言" desc="请稍后重试。" />
          <ul v-else class="lang-chips">
            <li v-for="lang in catalog.languages" :key="lang.value">
              <button
                type="button"
                class="lang-chip"
                :class="{ active: selected.includes(lang.value) }"
                :aria-pressed="selected.includes(lang.value)"
                :disabled="selected.length >= MAX_LANGS && !selected.includes(lang.value)"
                @click="toggleLang(lang.value)"
              >
                {{ lang.zh }}
              </button>
            </li>
          </ul>
          <p v-if="selected.length >= MAX_LANGS" class="hint">已达到 3 种语言上限，取消一个后可再选。</p>
        </fieldset>

        <button type="submit" class="primary-btn" :disabled="phase === 'loading'">
          {{ phase === 'loading' ? '翻译中…' : '开始翻译' }}
        </button>
      </form>

      <section class="panel" aria-label="翻译结果">
        <h2 class="panel-title">译文</h2>

        <EmptyState
          v-if="phase === 'idle'"
          title="译文会显示在这里"
          desc="粘贴或拍照识别原文，选择目标语言后开始翻译。"
        />
        <LoadingState v-else-if="phase === 'loading'" text="翻译中…" />
        <ErrorState v-else-if="phase === 'error'" :message="error" @retry="onSubmit" />

        <template v-else>
          <SuccessState :text="`翻译完成 · ${sections.length} 种语言${result?.demo ? '（演示）' : ''}`" />
          <p v-if="result?.demo" class="demo-note">
            演示模式：仅生成术语与占位结构，配置文本模型后输出完整译文。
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
              <p v-if="copyHint" class="copy-hint" role="status">{{ copyHint }}</p>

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
import { computed, nextTick, onMounted, ref } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { MAX_TRANSLATION_SOURCE } from '@/api/endpoints/photoIntake'
import { translate, type TranslateResult } from '@/api/endpoints/translate'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import SuccessState from '@/components/common/SuccessState.vue'
import DocumentPhotoImport from '@/components/translate/DocumentPhotoImport.vue'
import { useCatalogStore } from '@/stores/catalog'

type Phase = 'idle' | 'loading' | 'done' | 'error'

interface Section {
  lang: string
  body: string
  zh: string
}

const DOC_TYPES = ['商品上架文案', '产品说明书', '商务合同', '其他', '自定义']
const MAX_LANGS = 3
const ZH_FALLBACK = '演示模式未输出中文对照；配置文本模型后将输出与译文对应的中文对照。'

const catalog = useCatalogStore()

const docType = ref(DOC_TYPES[0])
const customType = ref('')
const text = ref('')
const sourceInput = ref<HTMLTextAreaElement>()
const sourceLength = computed(() => Array.from(text.value.trim()).length)
const terms = ref('')
const market = ref('')
const platform = ref('')
const selected = ref<string[]>([])

const phase = ref<Phase>('idle')
const error = ref('')
const result = ref<TranslateResult | null>(null)
const requested = ref<string[]>([])
const selectedLang = ref('')
const copyHint = ref('')

/** 语言分节：`## <lang>` 起一节，节内 `### 中文对照` 之后为中文对照。 */
function parseSections(markdown: string): Section[] {
  const raw: { lang: string; lines: string[] }[] = []
  let current: { lang: string; lines: string[] } | null = null
  for (const line of markdown.split(/\r?\n/)) {
    const heading = /^##\s+(.+?)\s*$/.exec(line)
    if (heading) {
      if (current) raw.push(current)
      current = { lang: heading[1].trim(), lines: [] }
      continue
    }
    if (current) current.lines.push(line)
  }
  if (current) raw.push(current)

  return raw.map(({ lang, lines }) => {
    const zhAt = lines.findIndex((line) => /^###\s*中文对照\s*$/.test(line))
    return {
      lang,
      body: (zhAt >= 0 ? lines.slice(0, zhAt) : lines).join('\n').trim(),
      zh: zhAt >= 0 ? lines.slice(zhAt + 1).join('\n').trim() : '',
    }
  })
}

const sections = computed<Section[]>(() => {
  const markdown = result.value?.translation ?? ''
  const parsed = parseSections(markdown)
  if (parsed.length) return parsed
  if (!markdown.trim()) return []
  // 模型未按 `## 语言` 分节时退化为单块，仍保留可读输出。
  return [{ lang: requested.value[0] ?? '译文', body: markdown, zh: '' }]
})

const currentSection = computed<Section | null>(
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
  copyHint.value = ''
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

async function copyText(value: string): Promise<void> {
  if (!value.trim()) {
    copyHint.value = '没有可复制的内容'
    return
  }
  copyHint.value = (await writeClipboard(value)) ? '已复制到剪贴板' : '复制失败，请手动选择文本复制'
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
  copyHint.value = ''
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
  try {
    result.value = await translate(
      text.value.trim(),
      effectiveDocType.value,
      requested.value,
      terms.value.trim(),
      market.value,
      platform.value,
    )
    phase.value = 'done'
    selectedLang.value = sections.value[0]?.lang ?? ''
  } catch (err) {
    phase.value = 'error'
    error.value = err instanceof Error ? err.message : String(err)
  }
}

onMounted(() => {
  void catalog.load()
})
</script>

<style scoped>
.translate {
  display: flex;
  flex-direction: column;
  gap: var(--sp-6);
}

.page-head {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.kicker,
.desc,
.hint {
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

.layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--sp-4);
  align-items: start;
}

.panel {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  min-width: 0;
  padding: var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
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

.lang-chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.lang-chip {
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

.lang-chip.active {
  background: var(--c-selected);
  border-color: var(--c-primary);
  color: var(--c-primary);
  font-weight: 600;
}

.lang-chip:disabled {
  background: var(--c-disabled);
  color: var(--c-ink-2);
  border-color: var(--c-line);
  cursor: not-allowed;
}

.lang-chip:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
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

.copy-hint {
  margin: 0;
  color: var(--c-green);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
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
  .layout {
    grid-template-columns: minmax(0, 1fr);
  }

  .field-row {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
