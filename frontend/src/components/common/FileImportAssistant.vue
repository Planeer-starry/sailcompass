<template>
  <div class="import-assistant">
    <FileDrop :accept="accepted" :disabled="disabled || resolving" title="拖入文件，识别要点与可填字段"
      hint="支持 Excel、CSV、TSV、Word、PDF、文本与 JPG / PNG。最大 8 MB。" :read="readFile">
      <template #details>
        <details class="import-options">
          <summary>识别选项</summary>
          <label><input v-model="allowOcr" type="checkbox" /> 允许 OCR（照片或扫描页会发送到视觉模型）</label>
          <label><input v-model="useAi" type="checkbox" /> 允许 AI 补充要点和列匹配（发送必要的片段）</label>
        </details>
      </template>
    </FileDrop>
    <section v-if="preview" class="import-preview bento-inset" aria-label="文件导入预览">
      <header class="import-title">
        <span class="import-icon"><AppIcon name="spark" /></span>
        <div><h3>导入预览</h3><p>{{ filename }} · {{ preview.kinds.map(kind => importKindLabels[kind]).join('、') }}</p></div>
        <button type="button" class="action-button" aria-label="关闭导入预览" @click="clear"><AppIcon name="close" /></button>
      </header>
      <ul v-if="preview.highlights.length" class="import-highlights" aria-label="文件要点">
        <li v-for="item in preview.highlights.slice(0, 8)" :key="item.source + item.text"><span>{{ item.text }}</span><small>{{ item.source }}</small></li>
      </ul>
      <p v-if="aiNote" class="import-note">{{ aiNote }}</p>
      <ul v-if="preview.issues.length" class="import-issues" aria-label="待核对事项">
        <li v-for="issue in preview.issues" :key="issue">{{ issue }}</li>
      </ul>
      <label v-if="records.length > 1" class="import-field">
        选择要填入的{{ profile === 'warehouse' ? ' SKU' : '商品' }}
        <select v-model.number="selection" class="field-control">
          <option v-for="(item, index) in records" :key="index" :value="index">{{ recordLabel(item.record, index) }}</option>
        </select>
      </label>
      <details v-if="currentRecord || selectedSales" class="import-details" open>
        <summary>可带入字段</summary>
        <dl v-if="currentRecord" class="import-values">
          <div v-for="(cell, field) in currentRecord.record.fields" :key="field">
            <dt>{{ importFieldLabels[profile === 'product' ? 'product' : 'stock'][field] ?? field }}</dt>
            <dd>{{ cell.value }}
              <button type="button" class="source-button" @click="showSource(currentRecord.section, cell.line, cell.column, cell.value)">
                {{ importCellSource(currentRecord.section, cell.line, cell.column) }}
              </button>
            </dd>
          </div>
        </dl>
        <p v-if="selectedSales" class="import-note">文件含日销量。填表时会核对仓库、SKU 和销售范围，再带入匹配的日期和数量。</p>
      </details>
      <aside v-if="reference" class="source-preview" aria-label="源文件片段">
        <header><strong>{{ reference.title }}</strong><button type="button" class="source-button" @click="reference = undefined">收起</button></header>
        <p>
          <template v-for="(value, index) in reference.cells" :key="index">
            <mark v-if="index === reference.active">{{ value }}</mark><span v-else>{{ value }}</span>
          </template>
        </p>
      </aside>
      <fieldset v-if="!records.length && Object.keys(preview.proposals ?? {}).length" class="import-proposals">
        <legend>从原文提取的 AI 候选</legend>
        <label v-for="(cell, key) in preview.proposals" :key="key">
          <input v-model="selectedProposals" type="checkbox" :value="key" />
          <span><strong>{{ importFieldLabels.product[key] ?? key }}</strong> {{ cell.value }}<small>{{ cell.evidence }}</small></span>
        </label>
      </fieldset>
      <details v-if="preview.sections.length" class="import-details">
        <summary>校正表头与字段</summary>
        <div v-for="section in preview.sections" :key="section.index + ':' + mappingRevision" class="import-mapping">
          <header><strong>{{ section.name }}</strong><small>{{ importKindLabels[section.kind] }}</small></header>
          <div class="import-mapping-options">
            <label class="import-field">表格类型
              <select class="field-control" :disabled="resolving" :value="effectiveKind(section) ?? ''" @change="setKind(section, $event)">
                <option value="" disabled>请选择</option>
                <option v-for="kind in availableKinds" :key="kind" :value="kind">{{ importKindLabels[kind] }}</option>
              </select>
            </label>
            <label v-if="section.positions.length > 1 && new Set(section.positions).size > 1" class="import-field">表头行
              <select class="field-control" :disabled="resolving" :value="section.header" @change="setHeader(section, $event)">
                <option v-for="(line, index) in section.positions.slice(0, 30)" :key="index" :value="index">第 {{ line }} 行</option>
              </select>
            </label>
          </div>
          <template v-if="effectiveKind(section)">
            <label v-for="column in section.columns" :key="column.index" class="import-column">
              <span>{{ column.label || '第 ' + (column.index + 1) + ' 列' }}
                <small v-if="column.candidates.length">候选 {{ column.candidates.map(field => fieldLabel(section, field)).join('、') }}</small>
              </span>
              <select class="field-control" :disabled="resolving" :value="column.field ?? ''" @change="setColumn(section, column.index, $event)">
                <option value="">不带入</option>
                <option v-for="(label, field) in fieldsFor(section)" :key="field" :value="field">{{ label }}</option>
              </select>
            </label>
          </template>
        </div>
      </details>
      <p v-if="error" class="import-error" role="alert">{{ error }}</p>
      <p v-if="resolving" role="status">正在重新校对字段…</p>
      <footer class="import-actions">
        <slot name="apply-options" />
        <button type="button" class="action-button action-button--primary" :disabled="disabled || resolving || (!currentRecord && !selectedSales && !selectedProposals.length)"
          @click="applySelected">确认填入表单</button>
      </footer>
    </section>
    <p v-if="feedback" class="import-note" role="status">{{ feedback }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  documentFileTypes, imageFileTypes, previewFileImport, resolveFileImport,
  type ImportKind, type ImportOverride, type ImportPreview, type ImportProfile, type ImportRecord, type ImportSection,
} from '@/api/endpoints/fileIntake'
import { importCellSource, importFieldLabels, importKindLabels } from '@/data/fileImportFields'
import AppIcon from './AppIcon.vue'
import FileDrop from './FileDrop.vue'

const props = defineProps<{
  profile: ImportProfile
  scope?: string | null
  disabled?: boolean
  apply: (preview: ImportPreview, record?: ImportRecord) => string
}>()
const accepted = documentFileTypes + ',' + imageFileTypes
const availableKinds = computed<ImportKind[]>(() => props.profile === 'product' ? ['product'] : ['stock', 'sales'])
const preview = ref<ImportPreview>()
const filename = ref('')
const selection = ref(0)
const selectedProposals = ref<string[]>([])
const mappingRevision = ref(0)
const error = ref('')
const feedback = ref('')
const reference = ref<{ title: string; cells: string[]; active: number }>()
const resolving = ref(false)
const allowOcr = ref(false)
const useAi = ref(false)
let overrides: ImportOverride[] = []
let request: AbortController | undefined
let generation = 0

const records = computed(() => (preview.value?.sections ?? []).flatMap(section =>
  section.kind === (props.profile === 'product' ? 'product' : 'stock')
    ? section.records.map(record => ({ section, record })) : []))
const currentRecord = computed(() => records.value[selection.value])
const selectedSales = computed(() => props.profile === 'warehouse' && preview.value?.sections.some(section =>
  section.kind === 'sales' && section.records.some(row => row.fields.day && row.fields.units)))
const aiNote = computed(() => {
  const state = preview.value?.ai_status
  if (state === 'assisted') return 'AI 已辅助提取要点。候选字段需要确认。'
  if (state === 'unconfigured' || state === 'unavailable') return 'AI 辅助暂不可用，仍可使用规则识别和手动映射。'
  return ''
})

function clear(): void {
  generation++
  request?.abort()
  resolving.value = false
  preview.value = undefined
  feedback.value = ''
  error.value = ''
  reference.value = undefined
  overrides = []
  selection.value = 0
  selectedProposals.value = []
}

async function readFile(file: File, signal: AbortSignal): Promise<void> {
  clear()
  const revision = generation
  const result = await previewFileImport(file, props.profile, { allowOcr: allowOcr.value, useAi: useAi.value }, signal)
  if (signal.aborted || revision !== generation) return
  filename.value = file.name
  preview.value = result
}

function effectiveKind(section: ImportSection): ImportKind | undefined {
  return availableKinds.value.find(kind => kind === section.kind)
}
function fieldsFor(section: ImportSection): Record<string, string> {
  const kind = effectiveKind(section)
  return kind ? importFieldLabels[kind] : {}
}
function fieldLabel(section: ImportSection, field: string) {
  return fieldsFor(section)[field] ?? field
}
function recordLabel(record: ImportRecord, index: number) {
  return [record.fields.warehouse, record.fields.sku, record.fields.product].map(cell => cell?.value)
    .filter(Boolean).join(' · ') || `第 ${index + 1} 条记录`
}
function inputValue(event: Event): string {
  return (event.target as HTMLSelectElement).value
}
function showSource(section: ImportSection, line: number, column: number, value: string): void {
  const source = preview.value?.source
  const table = source?.tables[section.index]
  const position = table?.positions.indexOf(line) ?? -1
  const cells = position >= 0 ? table?.rows[position] : undefined
  const text = source?.chunks.find(chunk => chunk.label === section.name)?.text.split(/\r?\n/)[line - 1]
  reference.value = {
    title: importCellSource(section, line, column),
    cells: cells ?? [text || value],
    active: cells ? column - 1 : 0,
  }
}
function setKind(section: ImportSection, event: Event) {
  const kind = availableKinds.value.find(item => item === inputValue(event))
  if (kind) void update(section.index, { kind, columns: [] })
}
function setHeader(section: ImportSection, event: Event) {
  void update(section.index, { header: Number(inputValue(event)), columns: [] })
}
function setColumn(section: ImportSection, column: number, event: Event) {
  const existing = overrides.find(item => item.table === section.index)?.columns ?? []
  void update(section.index, { columns: [...existing.filter(item => item.column !== column), { column, field: inputValue(event) || null }] })
}

async function update(table: number, patch: Partial<ImportOverride>): Promise<void> {
  if (!preview.value || resolving.value) return
  const current = overrides.find(item => item.table === table) ?? { table, columns: [] }
  const next = [...overrides.filter(item => item.table !== table), { ...current, ...patch }]
  const previous = preview.value
  const controller = new AbortController()
  request = controller
  resolving.value = true
  error.value = ''
  try {
    const result = await resolveFileImport(props.profile, previous.source, next, controller.signal)
    if (controller.signal.aborted) return
    // Model candidates are suggestions. Keep them visible across manual edits to other columns.
    for (const section of result.sections) {
      const earlier = previous.sections.find(item => item.index === section.index && item.kind === section.kind && item.header === section.header)
      for (const column of section.columns) {
        const candidate = earlier?.columns[column.index]
        if (column.method === 'unmapped' && candidate?.method === 'ai') {
          column.candidates = candidate.candidates
          column.method = 'ai'
        }
      }
    }
    result.ai_status = previous.ai_status
    result.proposals = previous.proposals
    result.highlights.push(...previous.highlights.filter(item =>
      !result.highlights.some(other => other.text === item.text && other.source === item.source) && item.source.includes('行')))
    overrides = next
    preview.value = result
    reference.value = undefined
    selection.value = Math.min(selection.value, Math.max(0, records.value.length - 1))
  } catch (cause) {
    if (!controller.signal.aborted) {
      error.value = cause instanceof Error ? cause.message : '更新字段映射失败。'
      mappingRevision.value++
    }
  } finally {
    if (request === controller) resolving.value = false
  }
}

function applySelected(): void {
  if (!preview.value || props.disabled || resolving.value) return
  try {
    const proposals = Object.entries(preview.value.proposals ?? {}).filter(([key]) => selectedProposals.value.includes(key))
    const record = currentRecord.value?.record ?? (proposals.length ? { line: 0, fields: Object.fromEntries(proposals) } : undefined)
    const notice = props.apply(preview.value, record)
    clear()
    feedback.value = notice
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '无法填入表单，请核对识别结果。'
  }
}

watch(() => props.scope, clear)
watch(selection, () => { reference.value = undefined })
onBeforeUnmount(clear)
</script>

<style scoped>
.import-assistant { display: grid; gap: 12px; min-width: 0; }
.import-preview { display: grid; gap: 12px; min-width: 0; margin: 0 0 8px; padding: clamp(12px, 2vw, 18px); }
.import-title { display: flex; align-items: center; gap: 10px; }
.import-title > div { min-width: 0; flex: 1; overflow-wrap: anywhere; }
.import-title h3, p, ul, dl, dd { margin: 0; }
.import-title p, small, .import-note { color: var(--glacier-readable, var(--c-muted)); font-size: .88rem; }
.import-title .action-button { flex: none; padding: 6px 10px; }
.import-icon { flex: none; display: grid; place-items: center; width: 38px; height: 38px; border-radius: 9px;
  background: var(--glacier-wash, var(--c-accent-bg)); color: var(--c-primary); }
.import-highlights, .import-issues { display: grid; gap: 4px; padding-inline-start: 19px; overflow-wrap: anywhere; }
.import-highlights small, .import-column small, dd small { display: block; }
.import-proposals { min-width: 0; display: grid; gap: 7px; border: 1px solid var(--glacier-line, var(--c-border)); border-radius: 8px; }
.import-proposals label { display: flex; align-items: baseline; gap: 7px; overflow-wrap: anywhere; }
.import-proposals small { display: block; }
.import-issues { color: var(--c-ink); background: var(--c-amber-bg, var(--glacier-wash)); padding-block: 8px; border-radius: 8px; }
.import-options summary, .import-details summary { cursor: pointer; color: var(--c-primary); font-weight: 650; }
.import-options { margin: 4px 0 0 2px; font-size: .9rem; }
.import-options label { display: flex; align-items: baseline; gap: 6px; margin-top: 4px; }
.import-details { border-top: 1px solid var(--glacier-line, var(--c-border)); padding-top: 9px; min-width: 0; }
.import-details[open] > summary { margin-bottom: 8px; }
.import-values { display: grid; gap: 4px 12px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 190px), 1fr)); }
.import-values div { padding: 5px 0; min-width: 0; overflow-wrap: anywhere; }
.import-values dt { font-weight: 650; }
.source-button { display: block; padding: 0; border: 0; background: transparent; color: var(--c-primary); font: inherit; font-size: .85rem;
  text-align: start; cursor: pointer; overflow-wrap: anywhere; }
.source-button:hover { text-decoration: underline; }
.source-preview { display: grid; gap: 6px; padding: 8px; border: 1px solid var(--glacier-line, var(--c-border)); border-radius: 8px; }
.source-preview header, .source-preview p { display: flex; gap: 5px 10px; flex-wrap: wrap; justify-content: space-between; }
.source-preview p { justify-content: start; overflow-wrap: anywhere; }
.source-preview mark { background: var(--glacier-wash, var(--c-accent-bg)); color: inherit; border-radius: 4px; padding-inline: 3px; }
.import-mapping { display: grid; gap: 8px; padding: 8px; border: 1px solid var(--glacier-line, var(--c-border)); border-radius: 8px; }
.import-mapping + .import-mapping { margin-top: 8px; }
.import-mapping header, .import-mapping-options, .import-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; }
.import-field, .import-column { min-width: 0; overflow-wrap: anywhere; }
.import-field { display: grid; gap: 3px; }
.import-column { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: center; gap: 8px; }
.field-control { max-width: 100%; min-width: 0; }
.import-actions { justify-content: end; }
.import-error { color: var(--c-red); }
</style>
