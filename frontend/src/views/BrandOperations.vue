<template>
  <section class="brand-page tool-workbench">
    <PageHeader feature="brand" title="品牌运营">
      <p>从商品卖点和目标市场出发，生成品牌定位、内容栏目和执行计划。</p>
      <template #actions>
        <button class="action-button hero-action" type="button" :disabled="pending" @click="showExample">{{ exampleVisible ? '关闭示例' : '查看示例' }}</button>
      </template>
    </PageHeader>

    <div class="tool-split">
      <form class="panel tool-panel" @submit.prevent="generate()">
        <div class="tool-head"><h2>品牌资料与策略</h2></div>
        <section v-if="props.project && sourceId" class="tool-section" aria-label="当前商品项目">
          <div class="tool-head"><strong>{{ projectTitle || '当前商品项目' }}</strong>
            <RouterLink class="action-button" :to="{ name: 'ProductProject', params: { taskId: sourceId } }">返回项目</RouterLink>
          </div>
          <p v-if="projectNotice" class="hint" role="status">{{ projectNotice }}</p>
          <p v-if="projectLoading" class="hint" role="status">正在读取项目方案…</p>
          <div v-else-if="projectError" class="tool-actions">
            <p class="error">暂时无法读取项目方案。</p>
            <button type="button" class="action-button" @click="loadProject">重试</button>
          </div>
        </section>
        <ReportAutofill :available="!brief.product || !brief.market || !brief.channel || !brief.notes"
          :preferred-id="sourceId" :disabled="pending" :apply="applyReport" />
        <FileDrop :accept="documentFileTypes" title="拖入品牌或商品资料"
          hint="支持表格、文档和纯文本，带入空白商品字段和运营资料。" :disabled="pending" :read="importBrandFile" />
        <fieldset :disabled="pending">
          <div class="tool-section"><h3>商品与渠道</h3></div>
          <label><span>商品名称 <small class="required">必填</small></span>
            <input id="brand-product" v-model.trim="brief.product" required maxlength="120" placeholder="例如 500 mL 通勤保温杯" />
          </label>
          <label>品牌名称
            <input v-model.trim="brief.brand" maxlength="80" placeholder="还没有品牌时可留空" />
          </label>
          <div class="field-grid">
            <label>目标市场
              <input v-model.trim="brief.market" maxlength="80" placeholder="例如 英国" />
            </label>
            <label>运营渠道
              <input v-model.trim="brief.channel" maxlength="100" placeholder="例如 TikTok Shop" />
            </label>
            <div class="choice-field">
              <label for="brand-goal">运营目标</label>
              <FieldSelect v-model="brief.goal" input-id="brand-goal" label="运营目标" :options="brandGoals" :disabled="pending" />
            </div>
            <div class="choice-field">
              <label for="brand-days">计划周期</label>
              <FieldSelect v-model="brief.days" input-id="brand-days" label="计划周期" :options="periodOptions" :disabled="pending" />
            </div>
          </div>
          <details class="tool-section strategy-details">
            <summary>补充品牌背景（选填）</summary>
            <div class="field-grid">
              <label v-for="field in strategyFields" :key="field.key">{{ field.label }}
                <input v-model.trim="strategy[field.key]" maxlength="100" :placeholder="field.placeholder" />
              </label>
            </div>
            <p class="tool-muted">这些字段会并入 Agent 的补充资料，共 {{ combinedNotes.length }} / 800 字符。</p>
          </details>
          <label>补充资料
            <textarea v-model.trim="brief.notes" maxlength="800" rows="4" placeholder="商品卖点、预算、内容产能、可用素材等" />
          </label>
        </fieldset>
        <div class="actions">
          <button class="tool-cta" type="submit" :disabled="pending || !brief.product.trim()">{{ pending ? '正在生成…' : '生成运营方案' }}</button>
          <button v-if="pending" class="control" type="button" @click="stop">停止接收</button>
          <button v-else class="action-button" type="button" :disabled="!brief.product.trim()" @click="generateCalendar">生成 30 天营销计划</button>
        </div>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p v-if="message" class="hint" role="status">{{ message }}</p>
      </form>

      <section class="panel plan-panel tool-panel" aria-labelledby="brand-plan-title">
        <header class="plan-head">
          <h2 id="brand-plan-title" ref="planHeading" tabindex="-1">品牌运营方案</h2>
          <span v-if="pending" class="tool-status" role="status">正在生成</span>
          <span v-else-if="visiblePlan?.demo" class="tool-status" data-tone="warning">{{ exampleVisible ? '示例方案' : '演示生成' }}</span>
          <span v-else-if="visiblePlan" class="tool-status" data-tone="success">{{ locallyEdited ? '已手动编辑' : '方案已生成' }}</span>
          <button v-if="visiblePlan && !pending && !editing" class="control" type="button" @click="copyPlan">复制 Markdown</button>
        </header>
        <div v-if="visiblePlan && !pending && !editing" class="plan-export">
          <div v-if="!exampleVisible" class="tool-actions plan-tools">
            <button type="button" class="action-button" @click="regeneratePlan">重新生成</button>
            <button type="button" class="action-button" @click="startEdit">编辑内容</button>
            <button v-if="props.project" type="button" class="action-button" :disabled="!canSaveProject || savingProject"
              @click="saveProjectPlan">{{ savingProject ? '正在保存…' : '保存到商品项目' }}</button>
            <button type="button" class="action-button" :disabled="props.project && !canSaveProject"
              @click="savePlan">{{ props.project ? '保存到本机项目' : '保存到此浏览器' }}</button>
          </div>
          <FieldSelect v-model="exportFormat" label="导出格式" :options="exportFormats" :disabled="exporting" />
          <button class="action-button action-button--primary" type="button" :disabled="exporting" @click="exportPlan">
            <AppIcon name="download" /> {{ exporting ? '正在导出…' : '导出方案' }}
          </button>
        </div>
        <p v-if="saveMessage" class="tool-muted" role="status">{{ saveMessage }}</p>
        <p v-if="exportError" class="error" role="alert">{{ exportError }}</p>
        <p v-if="copyMessage" class="hint" role="status">{{ copyMessage }}</p>
        <div v-if="pending" class="preview-pane">
          <p role="status">{{ streamText ? '正在接收方案…' : '品牌运营 Agent 正在整理资料…' }}</p>
          <StreamText v-if="streamText" :content="streamText" />
        </div>
        <template v-else-if="visiblePlan">
          <button v-if="exampleVisible" class="control" type="button" :disabled="pending" @click="fillExample">填入示例资料</button>
          <form v-if="editing && !exampleVisible" class="revision" @submit.prevent="applyEdit">
            <label>编辑 Markdown
              <textarea v-model="editorText" :maxlength="BRAND_PLAN_LIMIT" rows="13" required />
            </label>
            <div class="tool-actions">
              <button type="submit" class="tool-cta" :disabled="!editorText.trim()">应用修改</button>
              <button type="button" class="action-button" @click="editing = false">取消编辑</button>
            </div>
          </form>
          <template v-else>
            <div class="tool-filters plan-tabs" role="group" aria-label="方案模块">
              <button v-for="item in planModules" :key="item.key" type="button" class="tool-filter"
                :aria-pressed="moduleKey === item.key" @click="moduleKey = item.key">{{ item.label }}</button>
            </div>
            <div class="plan-reading" aria-live="polite">
              <template v-if="moduleKey === 'calendar'">
                <p class="tool-muted">按方案实际排期展示。转为项目任务后可在品牌运营档案中标记完成，不会自动发布。</p>
                <p v-if="operationNotice" role="status" class="tool-muted">{{ operationNotice }}</p>
                <ol v-if="calendarEntries.length" class="plan-schedule">
                  <li v-for="(entry, index) in calendarEntries" :key="index">
                    <div class="tool-head">
                      <strong>{{ entry.period }}</strong>
                      <span class="tool-status" :data-tone="entry.operation?.status === 'done' ? 'success' : 'neutral'">
                        {{ entry.operation?.status === 'done' ? '已完成' : entry.operation ? '待执行' : '计划草案' }}
                      </span>
                    </div>
                    <p class="tool-muted">{{ entry.channel || '渠道待确认' }} · {{ entry.format || '形式见原文' }}</p>
                    <MarkdownView :content="entry.content" />
                    <button v-if="!entry.operation && !exampleVisible && !visiblePlan.demo && canSaveProject" class="action-button"
                      type="button" :disabled="savingOperation || projectLoading || projectError" @click="createOperation(entry)">转为运营任务</button>
                  </li>
                </ol>
                <p v-else class="tool-muted">方案没有可识别的日期、周次或阶段，可在「执行计划」查看原文。</p>
              </template>
              <div v-else-if="moduleKey === 'execution' && moduleContent" class="plan-timeline"><MarkdownView :content="moduleContent" /></div>
              <MarkdownView v-else-if="moduleContent" :content="moduleContent" />
              <p v-else class="tool-muted">本方案没有独立的{{ planModules.find((item) => item.key === moduleKey)?.label }}段落，可查看「完整方案」。</p>
            </div>
          </template>
          <details v-if="copyFallback" open>
            <summary>查看 Markdown 原文</summary>
            <textarea aria-label="方案 Markdown 原文" :value="visiblePlan.plan_markdown" rows="8" readonly />
          </details>
          <form v-if="!exampleVisible && completed && !editing" class="revision" @submit.prevent="revise">
            <label>继续调整这份方案
              <textarea v-model.trim="instruction" maxlength="300" rows="2" placeholder="例如 每周只能拍一条短视频，请调整节奏" />
            </label>
            <button class="control" type="submit" :disabled="pending || !instruction">生成调整版</button>
          </form>
        </template>
        <section v-else class="tool-empty plan-outline" aria-label="方案结构预览">
          <div><h3>从定位到执行的运营方案</h3><p class="tool-muted">填写商品资料后生成，方案按以下模块查看。</p></div>
          <ol>
            <li v-for="(item, index) in outline" :key="item.key">
              <span>{{ String(index + 1).padStart(2, '0') }}</span>
              <div><strong>{{ item.label }}</strong><p class="tool-muted">{{ item.description }}</p></div>
            </li>
          </ol>
          <button v-if="projectFiles?.brand" type="button" class="action-button" @click="restorePlan(projectFiles.brand)">打开项目方案</button>
          <button v-if="savedPlan" type="button" class="action-button" @click="restorePlan(savedPlan)">打开本机方案</button>
        </section>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import PageHeader from '@/components/common/PageHeader.vue'
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError, newRequestId } from '@/api/client'
import { BRAND_PLAN_LIMIT, exportBrandPlan, generateBrandPlan, type BrandBrief, type BrandPlan, type BrandPlanRequest } from '@/api/endpoints/brandOperations'
import type { ExportFormat } from '@/api/endpoints/export'
import { getTask, type Task } from '@/api/endpoints/tasks'
import { saveProjectBrand, saveProjectOperation, type ProjectBrand } from '@/api/endpoints/projects'
import { calendarRequest, marketingCalendar, operationFields, operationFor, type MarketingEntry } from '@/data/brandCalendar'
import { useToolProject } from '@/composables/useToolProject'
import { RouterLink } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import { documentFileTypes, extractFile } from '@/api/endpoints/fileIntake'
import { fileRows, productFileFields } from '@/data/fileFields'
import FieldSelect from '@/components/common/FieldSelect.vue'
import StreamText from '@/components/common/StreamText.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import { lexer } from 'marked'
import { useSessionStore } from '@/stores/session'
import ReportAutofill from '@/components/report/ReportAutofill.vue'

async function importBrandFile(file: File, signal: AbortSignal) {
  const source = await extractFile(file, signal)
  if (signal.aborted || pending.value) return
  const rows = fileRows(source, {
    product: productFileFields.product, market: productFileFields.market, channel: [...productFileFields.platform, '运营渠道'],
    brand: ['品牌', '品牌名', '品牌名称'], notes: ['补充资料', '运营资料', '卖点', '预算'],
  }, (keys) => keys.length > 0)
  if (rows.length > 1) throw new Error('文件中有多条运营资料，请只保留要分析的一条。')
  const row = rows[0]
  if (brief.product && row?.product && !reportMatchesProduct(brief.product, row.product)) {
    throw new Error('附件商品与当前商品不同，请核对后再导入。')
  }
  const notes = row?.notes || (!row ? Array.from(source.text).slice(0, 800).join('') : '')
  if (!fillReportBlanks(brief, {
    product: row?.product?.slice(0, 120), market: row?.market?.slice(0, 80),
    channel: row?.channel?.slice(0, 100), brand: row?.brand?.slice(0, 80), notes: notes.slice(0, 800),
  })) throw new Error('没有可填写的空白字段。')
  return notes.length === 800 && source.text.length > 800 ? '已带入前 800 个字，请核对其余资料。' : '运营资料已带入，请核对后生成方案。'
}
import { brandExampleBrief, brandExamplePlan, brandGoals } from '@/data/brandOperations'
import { fillReportBlanks, reportMatchesProduct, type ReportFillResult } from '@/data/reportAutofill'
import { downloadBlob } from '@/utils/downloadBlob'

const props = defineProps<{ report?: unknown; project?: boolean }>()
const sourceId = computed(() => typeof props.report === 'string' ? props.report : '')
const periodOptions = ([7, 30, 90] as const).map((value) => ({ value, label: `${value} 天` }))
const exportFormats: readonly { label: string; value: ExportFormat }[] = [
  { label: 'Markdown (.md)', value: 'md' },
  { label: 'Word (.docx)', value: 'docx' },
  { label: 'PDF (.pdf)', value: 'pdf' },
]
const brief = reactive<BrandBrief>({ product: '', brand: '', market: '', channel: '', goal: 'launch', days: 30, notes: '' })
const completed = shallowRef<{ plan: BrandPlan; brief: BrandBrief }>()
const exampleVisible = ref(false)
const visiblePlan = computed(() => exampleVisible.value ? { plan_markdown: brandExamplePlan, demo: true } : completed.value?.plan)
const streamText = ref('')
const instruction = ref('')
const pending = ref(false)
const error = ref('')
const message = ref('')
const copyMessage = ref('')
const copyFallback = ref(false)
const exportFormat = ref<ExportFormat>('md')
const exportError = ref('')
const exporting = ref(false)
const strategyFields = [
  { key: 'position', label: '品牌定位', placeholder: '例如 日常通勤装备' },
  { key: 'audience', label: '目标消费者', placeholder: '例如 城市通勤者' },
  { key: 'tone', label: '品牌调性', placeholder: '例如 务实、克制' },
  { key: 'advantages', label: '核心竞争优势', placeholder: '可验证的产品优势' },
  { key: 'competitors', label: '竞品品牌', placeholder: '目标市场里的同类品牌' },
  { key: 'story', label: '品牌故事', placeholder: '品牌起源或研发背景' },
] as const
const strategy = reactive({ position: '', audience: '', tone: '', advantages: '', competitors: '', story: '' })
const combinedNotes = computed(() => [
  brief.notes,
  ...strategyFields.flatMap(({ key, label }) => strategy[key] ? [`${label}：${strategy[key]}`] : []),
].filter(Boolean).join('\n'))
const outline = [
  { key: 'position', label: '品牌定位', description: '品牌主张与目标消费者' },
  { key: 'market', label: '市场策略', description: '市场切入点与差异化主张' },
  { key: 'content', label: '内容策略', description: '渠道栏目与内容方向' },
  { key: 'calendar', label: '内容日历', description: '按方案给出的周期整理排期' },
  { key: 'execution', label: '执行计划', description: '阶段行动与衡量指标' },
] as const
const planModules = [...outline, { key: 'all', label: '完整方案' }] as const
const moduleKey = ref<typeof planModules[number]['key']>('position')
type PlanModule = Exclude<typeof moduleKey.value, 'all' | 'calendar'>
const sectionHeadings: Record<PlanModule, RegExp> = {
  position: /^(品牌定位|目标受众|品牌理念|品牌调性)/,
  market: /^(市场策略|目标市场|市场机会|可验证的差异化主张|竞品差异)/,
  content: /^(内容策略|渠道内容栏目|内容栏目|营销关键词)/,
  execution: /^(按周期行动清单|衡量|执行计划|待补资料|内容日历|\d+\s*天行动计划)/,
}
const planSections = computed(() => {
  const byModule: Record<PlanModule, string[]> = { position: [], market: [], content: [], execution: [] }
  let activeModule: PlanModule | undefined
  for (const token of lexer(visiblePlan.value?.plan_markdown ?? '')) {
    if (token.type === 'heading' && token.depth <= 2) {
      activeModule = (Object.keys(sectionHeadings) as PlanModule[]).find((key) => sectionHeadings[key].test(token.text.trim()))
    }
    if (activeModule) byModule[activeModule].push(token.raw)
  }
  return byModule
})
const moduleContent = computed(() => moduleKey.value === 'all'
  ? visiblePlan.value?.plan_markdown ?? ''
  : moduleKey.value === 'calendar' ? '' : planSections.value[moduleKey.value].join('').trim())

const calendarEntries = computed(() => marketingCalendar(
  planSections.value.execution.join(''), exampleVisible.value ? '' : completed.value?.brief.channel ?? '',
).map(entry => ({
  ...entry,
  operation: visiblePlan.value?.demo ? undefined : operationFor(entry, projectFiles.value?.operations ?? []),
})))
const operationNotice = ref('')
const savingOperation = ref(false)
async function createOperation(entry: MarketingEntry) {
  if (!canSaveProject.value || !projectFiles.value || savingOperation.value || visiblePlan.value?.demo) return
  if (operationFor(entry, projectFiles.value.operations)) return
  const fields = operationFields(entry)
  if (fields.title.length > 500 || fields.day.length > 60 || fields.channel.length > 150) {
    operationNotice.value = '排期内容太长，请先缩短方案中的该项再创建任务。'
    return
  }
  savingOperation.value = true
  operationNotice.value = ''
  const key = projectKey.value
  try {
    await saveProjectOperation(sourceId.value, { ...fields, id: newRequestId(), status: 'pending' })
    if (key !== projectKey.value) return
    operationNotice.value = '已加入项目运营任务，等待执行。'
    await loadProject()
  } catch {
    if (key === projectKey.value) {
      operationNotice.value = '创建结果未确认，已重新读取项目任务，请核对后重试。'
      await loadProject()
    }
  } finally {
    savingOperation.value = false
  }
}
const editing = ref(false)
const editorText = ref('')
const locallyEdited = ref(false)
const saveMessage = ref('')
const session = useSessionStore()
const baseStorageKey = computed(() => `sailcompass:brand-plan:${session.user?.id ?? 'guest'}`)
const storageKey = computed(() => props.project && sourceId.value
  ? baseStorageKey.value + ':project:' + encodeURIComponent(sourceId.value)
  : baseStorageKey.value)
const projectTitle = ref('')
const projectNotice = ref('')
const { data: projectFiles, error: projectError, loading: projectLoading, load: loadProject, key: projectKey } =
  useToolProject(sourceId, () => Boolean(props.project))
const savingProject = ref(false)
const canSaveProject = computed(() => Boolean(projectKey.value && projectTitle.value && completed.value
  && reportMatchesProduct(completed.value.brief.product, projectTitle.value)))
watch(projectFiles, files => {
  if (files?.brand && !brief.brand) brief.brand = files.brand.brief.brand
})
watch([sourceId, () => props.project], async ([id, project], _, onCleanup) => {
  projectTitle.value = projectNotice.value = ''
  if (!project || !id) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  projectNotice.value = '正在读取项目资料…'
  try {
    const { task } = await getTask(id, request.signal)
    if (request.signal.aborted) return
    if (task?.id !== id || !task.info?.product?.trim()) throw new Error('Invalid project report')
    projectTitle.value = task.info.product.trim()
    const filled = applyReport(task)
    projectNotice.value = filled === 'different-product' ? '当前商品与项目不一致，请核对后再保存。'
      : filled ? '已带入项目资料，请核对。' : '可从报告补齐空白字段。'
  } catch {
    if (!request.signal.aborted) projectNotice.value = '项目资料暂不可用，可手动填写方案。'
  }
}, { immediate: true })
const savedPlan = shallowRef<(NonNullable<typeof completed.value> & { edited?: boolean })>()
watch(storageKey, (key, previousKey) => {
  if (previousKey && completed.value) {
    completed.value = undefined
    editing.value = false
    editorText.value = saveMessage.value = ''
  }
  savedPlan.value = undefined
  try {
    const saved = JSON.parse(localStorage.getItem(key) || 'null')
    if (typeof saved?.plan?.plan_markdown === 'string' && saved.plan.plan_markdown.trim()
      && saved.plan.plan_markdown.length <= BRAND_PLAN_LIMIT && typeof saved.plan.demo === 'boolean'
      && typeof saved?.brief?.product === 'string'
      && ['brand', 'market', 'channel', 'notes'].every((field) => typeof saved.brief[field] === 'string')
      && brandGoals.some(({ value }) => value === saved.brief.goal) && [7, 30, 90].includes(saved.brief.days)) savedPlan.value = saved
  } catch { /* An unavailable local cache does not prevent generation. */ }
}, { immediate: true })

function savePlan(): void {
  if (!completed.value || exampleVisible.value || editing.value) return
  if (props.project && (!projectTitle.value || !reportMatchesProduct(completed.value.brief.product, projectTitle.value))) return
  const snapshot = { ...completed.value, edited: locallyEdited.value }
  try {
    localStorage.setItem(storageKey.value, JSON.stringify(snapshot))
    savedPlan.value = snapshot
    saveMessage.value = props.project ? '方案已保存到此浏览器的商品项目。' : '方案已保存到此浏览器。'
  } catch {
    saveMessage.value = '浏览器无法保存方案，可下载 Word、PDF 或 Markdown。'
  }
}

async function saveProjectPlan() {
  if (savingProject.value || !canSaveProject.value || !completed.value || exampleVisible.value || editing.value) return
  const key = projectKey.value
  const current = completed.value
  savingProject.value = true
  saveMessage.value = ''
  try {
    await saveProjectBrand(sourceId.value, { ...current, edited: locallyEdited.value })
    if (key !== projectKey.value) return
    if (completed.value === current) saveMessage.value = '方案已保存到商品项目。'
    await loadProject()
  } catch {
    if (key === projectKey.value) saveMessage.value = '项目保存失败，可重试或先保存到本机。'
  } finally {
    savingProject.value = false
  }
}

function restorePlan(snapshot: ProjectBrand): void {
  clearMessages()
  exampleVisible.value = false
  completed.value = { plan: snapshot.plan, brief: snapshot.brief }
  locallyEdited.value = Boolean(snapshot.edited)
  moduleKey.value = 'all'
  focusPlan()
}

function startEdit(): void {
  if (!completed.value) return
  editorText.value = completed.value.plan.plan_markdown
  editing.value = true
  saveMessage.value = ''
}

function applyEdit(): void {
  const draft = editorText.value.trim()
  if (!completed.value || !draft || draft.length > BRAND_PLAN_LIMIT) return
  completed.value = { ...completed.value, plan: { ...completed.value.plan, plan_markdown: draft } }
  editing.value = false
  locallyEdited.value = true
  moduleKey.value = 'all'
}

function regeneratePlan(): void {
  if (completed.value) void run({ brief: { ...completed.value.brief } })
}

const exportController = new AbortController()
const planHeading = ref<HTMLElement>()
let active: AbortController | undefined
onBeforeUnmount(() => {
  active?.abort()
  exportController.abort()
})

function applyReport({ info, sections, demo }: Task): ReportFillResult {
  const product = info.product.trim().slice(0, 120)
  if (!reportMatchesProduct(brief.product, product)) return 'different-product'
  return fillReportBlanks(brief, {
    product,
    market: info.market?.trim().slice(0, 80),
    channel: info.platform?.trim().slice(0, 100),
    notes: [info.selling_points, info.params, props.project && !demo && sections?.insight?.trim()
      ? '市场洞察摘录（供参考）：' + sections.insight.trim().slice(0, 220) : ''].filter(Boolean).join('\n').trim().slice(0, 650),
  })
}

function clearMessages(): void {
  operationNotice.value = ''
  error.value = message.value = copyMessage.value = exportError.value = ''
  copyFallback.value = false
  saveMessage.value = ''
}

function focusPlan(): void {
  void nextTick(() => planHeading.value?.focus())
}

function showExample(): void {
  if (pending.value) return
  clearMessages()
  editing.value = false
  moduleKey.value = 'all'
  exampleVisible.value = !exampleVisible.value
  if (exampleVisible.value) focusPlan()
}

function fillExample(): void {
  for (const key of ['product', 'brand', 'market', 'channel', 'notes'] as const) brief[key] ||= brandExampleBrief[key]
  message.value = '已用示例补齐空白资料。'
}

async function run(body: BrandPlanRequest, showCalendar = false): Promise<void> {
  if (pending.value) return
  clearMessages()
  exampleVisible.value = false
  editing.value = false
  const request = new AbortController()
  const owner = storageKey.value
  active = request
  pending.value = true
  streamText.value = ''
  try {
    const plan = await generateBrandPlan(body, request.signal, (text) => {
      if (active === request) streamText.value = text
    })
    if (active !== request || storageKey.value !== owner) return
    completed.value = { plan, brief: body.brief }
    locallyEdited.value = false
    moduleKey.value = showCalendar ? 'calendar' : planSections.value.position.length ? 'position' : 'all'
    instruction.value = ''
    focusPlan()
  } catch (cause) {
    if (active !== request) return
    error.value = cause instanceof ApiError && [404, 501].includes(cause.status)
      ? '当前服务尚未接通品牌运营 Agent。可以先查看示例。'
      : cause instanceof ApiError && cause.status === 429 ? '请求过多，请稍后再试。' : '方案生成失败，请重试。'
  } finally {
    if (active === request) {
      active = undefined
      pending.value = false
      streamText.value = ''
    }
  }
}

function generateCalendar(): void {
  generate(true)
}

function generate(showCalendar = false): void {
  if (!brief.product.trim()) return
  if (combinedNotes.value.length > 800) {
    error.value = '品牌背景与补充资料合计不能超过 800 字符。'
    return
  }
  const notes = [combinedNotes.value, showCalendar ? calendarRequest() : ''].filter(Boolean).join('\n')
  if (notes.length > 800) {
    error.value = '资料较长，请精简补充资料，为营销日历指令保留空间。'
    return
  }
  void run({ brief: { ...brief, days: showCalendar ? 30 : brief.days, notes } }, showCalendar)
}

function revise(): void {
  const previous = completed.value
  if (!previous || !instruction.value.trim()) return
  void run({
    brief: { ...previous.brief },
    revision: { instruction: instruction.value.trim(), previous_plan: previous.plan.plan_markdown },
  })
}

function stop(): void {
  active?.abort()
  active = undefined
  pending.value = false
  streamText.value = ''
  message.value = '已停止接收。'
}

async function copyPlan(): Promise<void> {
  if (!visiblePlan.value) return
  try {
    await navigator.clipboard.writeText(visiblePlan.value.plan_markdown)
    copyMessage.value = '已复制方案。'
  } catch {
    copyFallback.value = true
    copyMessage.value = '请在 Markdown 原文中手动复制。'
  }
}

async function exportPlan(): Promise<void> {
  const plan = visiblePlan.value
  if (!plan || pending.value || exporting.value) return
  const format = exportFormat.value
  const source = exampleVisible.value ? '示例' : completed.value?.brief.product ?? ''
  const name = source.replace(/[<>:"/\\|?*]/g, '-').trim().slice(0, 60)
  const filename = `${name ? name + '-' : ''}品牌运营方案.${format}`
  exporting.value = true
  exportError.value = ''
  try {
    const blob = format === 'md'
      ? new Blob([plan.plan_markdown], { type: 'text/markdown;charset=utf-8' })
      : (await exportBrandPlan(plan, source, format, exportController.signal)).blob
    if (exportController.signal.aborted) return
    if (!blob.size) throw new Error('Empty export')
    downloadBlob(blob, filename)
  } catch (cause) {
    if (exportController.signal.aborted) return
    exportError.value = cause instanceof ApiError && [404, 501].includes(cause.status)
      ? 'Word 和 PDF 导出服务尚未接入。可先导出 Markdown。' : '导出失败，请稍后重试。'
  } finally {
    exporting.value = false
  }
}
</script>

<style scoped src="./toolWorkbench.css"></style>
<style scoped>
h2,p { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
.panel, fieldset, .revision { display: grid; gap: var(--sp-3); min-width: 0; }
.panel { padding: var(--sp-4);  }
fieldset { margin: 0; padding: 0; border: 0; }
.field-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: var(--sp-2); }
label { display: grid; min-width: 0; gap: var(--sp-1); font-weight: 650; }
label .required { color: var(--c-ink-2); font-size: 12px; font-weight: 500; }
.choice-field { display: grid; gap: var(--sp-1); min-width: 0; }
:is(input,textarea) { width: 100%; min-width: 0; min-height: var(--h-control); padding: var(--sp-2) var(--sp-3); border: 1px solid var(--c-input-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-ink); font: inherit; }
textarea { resize: vertical; }
.actions,.plan-head { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.plan-head h2 { flex: 1 1 110px; }
.preview-pane { display: grid; gap: var(--sp-2); padding: var(--sp-3); border-radius: var(--r-control); background: var(--c-bg); }
.control { justify-self: start; min-height: var(--h-control); padding-inline: var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); font: inherit; cursor: pointer; }
.control:hover:not(:disabled) { border-color: var(--c-primary); }
.control:disabled { color: var(--c-ink-2); background: var(--c-disabled); border-color: var(--c-line); cursor: default; }
.error { color: var(--c-red); }
.hint { color: var(--c-ink-2); }
.revision { padding-top: var(--sp-3); border-top: 1px solid var(--c-line); }
:is(input,textarea,button):focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 360px) { .field-grid { grid-template-columns: minmax(0,1fr); } }

.brand-page { --tool-left: 42fr; --tool-right: 58fr; }
.strategy-details summary { cursor: pointer; font-weight: 650; }
.strategy-details[open] .field-grid { margin-block: 10px; }
.plan-outline ol, .plan-schedule { list-style: none; margin: 0; padding: 0; }
.plan-outline li { display: grid; grid-template-columns: 40px minmax(0,1fr); gap: 10px; padding: 10px 0; border-bottom: 1px solid var(--tool-line); }
.plan-outline li > span { color: var(--tool-blue); font-weight: 750; font-variant-numeric: tabular-nums; }
.plan-outline .action-button { justify-self: start; }
.plan-tabs { border-bottom: 1px solid var(--tool-line); padding-block: 4px 10px; }
.plan-reading { display: grid; gap: 10px; min-width: 0; overflow-wrap: anywhere; }
.plan-export { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.plan-tools { flex-basis: 100%; padding-bottom: 6px; }
.plan-schedule { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr)); gap: 8px; }
.plan-schedule li { min-width: 0; padding: 12px; background: var(--tool-bg); border: 1px solid var(--tool-line); border-radius: 10px; }
.plan-schedule li strong { color: var(--tool-blue); }
.plan-schedule li { display: grid; align-content: start; gap: 8px; }
.plan-schedule li > button { justify-self: start; }
.plan-timeline :deep(ol), .plan-timeline :deep(ul) { border-left: 2px solid var(--tool-primary); margin-left: 6px; padding-left: 24px; }
</style>
