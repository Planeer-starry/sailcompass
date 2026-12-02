<template>
  <section class="brand-page">
    <header class="brand-hero">
      <div>
        <h1><AppIcon name="spark" /> 品牌运营</h1>
        <p>从一个商品出发，制定目标市场的品牌定位、内容栏目和执行计划。</p>
      </div>
      <button class="control hero-action" type="button" :disabled="working" @click="showExample">{{ exampleVisible ? '关闭示例' : '查看示例' }}</button>
    </header>

    <div class="brand-layout">
      <form class="panel" @submit.prevent="generate">
        <h2>填写运营资料</h2>
        <div v-if="sourceId" class="import-box">
          <span>用来源报告补齐商品、市场和渠道。</span>
          <button class="control" type="button" :disabled="working || imported" @click="importReport">
            {{ importing ? '正在读取…' : imported ? '已带入报告资料' : '带入报告资料' }}
          </button>
          <p v-if="importMessage" role="status">{{ importMessage }}</p>
        </div>
        <fieldset :disabled="working">
          <label>商品名称 <span class="required">必填</span>
            <input v-model.trim="brief.product" required maxlength="120" placeholder="例如 500 mL 通勤保温杯" />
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
            <label>运营目标
              <select v-model="brief.goal"><option v-for="goal in brandGoals" :key="goal.value" :value="goal.value">{{ goal.label }}</option></select>
            </label>
            <label>计划周期
              <select v-model.number="brief.days"><option :value="7">7 天</option><option :value="30">30 天</option><option :value="90">90 天</option></select>
            </label>
          </div>
          <label>补充资料
            <textarea v-model.trim="brief.notes" maxlength="800" rows="4" placeholder="商品卖点、预算、内容产能、可用素材等" />
          </label>
        </fieldset>
        <div class="actions">
          <button class="control primary" type="submit" :disabled="working">{{ pending ? '正在生成…' : '生成运营方案' }}</button>
        </div>
        <p v-if="message" class="hint" role="status">{{ message }}</p>
      </form>

      <section class="panel plan-panel" aria-labelledby="brand-plan-title">
        <header class="plan-head">
          <h2 id="brand-plan-title" ref="planHeading" tabindex="-1">运营方案</h2>
          <span v-if="visiblePlan?.demo" class="demo">示例方案</span>
          <button v-if="visiblePlan && !pending" class="control" type="button" @click="copyPlan">复制 Markdown</button>
        </header>
        <p v-if="copyMessage" class="hint" role="status">{{ copyMessage }}</p>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p v-if="stopped" class="hint" role="status">已停止接收。</p>
        <div v-if="pending" class="preview-pane">
          <div class="actions">
            <p role="status">{{ streamText ? '正在接收方案…' : '品牌运营 Agent 正在整理资料…' }}</p>
            <button class="control" type="button" @click="stop">停止接收</button>
          </div>
          <pre v-if="streamText">{{ streamText }}</pre>
        </div>
        <template v-else-if="visiblePlan">
          <button v-if="exampleVisible" class="control" type="button" :disabled="working" @click="fillExample">填入示例资料</button>
          <MarkdownView :content="visiblePlan.plan_markdown" />
          <details v-if="copyFallback" open>
            <summary>查看 Markdown 原文</summary>
            <textarea aria-label="方案 Markdown 原文" :value="visiblePlan.plan_markdown" rows="8" readonly />
          </details>
          <form v-if="!exampleVisible && completed" class="revision" @submit.prevent="revise">
            <label>继续调整这份方案
              <textarea v-model.trim="instruction" maxlength="300" rows="2" placeholder="例如 每周只能拍一条短视频，请调整节奏" />
            </label>
            <button class="control" type="submit" :disabled="working || !instruction">生成调整版</button>
          </form>
        </template>
        <EmptyState v-else title="运营方案会显示在这里" desc="填写商品资料后生成方案，或查看示例了解输出内容。" />
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError } from '@/api/client'
import { generateBrandPlan, type BrandBrief, type BrandPlan, type BrandPlanRequest } from '@/api/endpoints/brandOperations'
import { getTask } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import MarkdownView from '@/components/report/MarkdownView.vue'
import { brandExampleBrief, brandExamplePlan, brandGoals } from '@/data/brandOperations'

const props = defineProps<{ report?: unknown }>()
const sourceId = computed(() => typeof props.report === 'string' ? props.report : '')
const brief = reactive<BrandBrief>({ product: '', brand: '', market: '', channel: '', goal: 'launch', days: 30, notes: '' })
const completed = shallowRef<{ plan: BrandPlan; brief: BrandBrief }>()
const exampleVisible = ref(false)
const visiblePlan = computed(() => exampleVisible.value ? { plan_markdown: brandExamplePlan, demo: true } : completed.value?.plan)
const streamText = ref('')
const instruction = ref('')
const pending = ref(false)
const importing = ref(false)
const imported = ref(false)
const working = computed(() => pending.value || importing.value)
const error = ref('')
const message = ref('')
const stopped = ref(false)
const importMessage = ref('')
const copyMessage = ref('')
const copyFallback = ref(false)
const planHeading = ref<HTMLElement>()
let active: AbortController | undefined
let importRequest: AbortController | undefined

watch(sourceId, () => {
  importRequest?.abort()
  importing.value = imported.value = false
  importMessage.value = ''
})
onBeforeUnmount(() => {
  active?.abort()
  importRequest?.abort()
})

async function importReport(): Promise<void> {
  if (working.value || !sourceId.value) return
  const request = new AbortController()
  importRequest = request
  importing.value = true
  importMessage.value = ''
  try {
    const { task } = await getTask(sourceId.value, request.signal)
    if (request.signal.aborted) return
    const info = task.info
    brief.product ||= (info.product ?? '').trim().slice(0, 120)
    brief.market ||= (info.market ?? '').trim().slice(0, 80)
    brief.channel ||= (info.platform ?? '').trim().slice(0, 100)
    brief.notes ||= [info.selling_points, info.params].filter(Boolean).join('\n').trim().slice(0, 800)
    imported.value = true
    importMessage.value = '已补齐空白资料，请核对后生成方案。'
  } catch {
    if (!request.signal.aborted) importMessage.value = '报告读取失败，可以重试或手动填写。'
  } finally {
    if (!request.signal.aborted) importing.value = false
  }
}

function clearMessages(): void {
  error.value = message.value = copyMessage.value = ''
  stopped.value = false
  copyFallback.value = false
}

function focusPlan(): void {
  void nextTick(() => planHeading.value?.focus())
}

function showExample(): void {
  if (working.value) return
  clearMessages()
  exampleVisible.value = !exampleVisible.value
  if (exampleVisible.value) focusPlan()
}

function fillExample(): void {
  for (const key of ['product', 'brand', 'market', 'channel', 'notes'] as const) brief[key] ||= brandExampleBrief[key]
  message.value = '已用示例补齐空白资料。'
}

async function run(body: BrandPlanRequest): Promise<void> {
  if (working.value) return
  clearMessages()
  exampleVisible.value = false
  const request = new AbortController()
  active = request
  pending.value = true
  streamText.value = ''
  focusPlan()
  try {
    const plan = await generateBrandPlan(body, request.signal, (text) => {
      if (active === request) streamText.value = text
    })
    if (active !== request) return
    completed.value = { plan, brief: body.brief }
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

function generate(): void {
  if (brief.product.trim()) void run({ brief: { ...brief } })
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
  stopped.value = true
  focusPlan()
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
</script>

<style scoped>
.brand-page { display: grid; gap: var(--sp-4); max-width: 1320px; min-width: 0; }
.brand-hero { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-3); padding: clamp(20px,4vw,40px); border-radius: var(--r-card); background: radial-gradient(ellipse at top right,#36599b,#172846 70%); color: #fff; }
h1,h2,p,pre { margin: 0; overflow-wrap: anywhere; }
h1 { font-size: var(--fs-title); line-height: var(--lh-title); }
h1 .app-icon { color: #a6c7ff; }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
.brand-hero p { margin-top: var(--sp-2); color: #dbe7ff; }
.brand-layout { display: grid; grid-template-columns: minmax(280px, .85fr) minmax(0,1.35fr); align-items: start; gap: var(--sp-4); }
.panel, fieldset, .revision { display: grid; gap: var(--sp-3); min-width: 0; }
.panel { padding: var(--sp-4); border: 1px solid var(--c-line); border-radius: var(--r-card); background: var(--c-card); }
fieldset { margin: 0; padding: 0; border: 0; }
.field-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: var(--sp-2); }
label { display: grid; min-width: 0; gap: var(--sp-1); font-weight: 650; }
label:first-child .required { color: var(--c-ink-2); font-size: 12px; font-weight: 500; }
:is(input,select,textarea) { width: 100%; min-width: 0; min-height: var(--h-control); padding: var(--sp-2) var(--sp-3); border: 1px solid var(--c-input-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-ink); font: inherit; }
textarea { resize: vertical; }
.actions,.plan-head,.import-box { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.plan-head h2 { flex: 1 1 110px; scroll-margin-top: var(--topbar-h); }
.import-box,.preview-pane { padding: var(--sp-3); border-radius: var(--r-control); background: var(--c-bg); }
.import-box p { flex-basis: 100%; }
.preview-pane { display: grid; gap: var(--sp-2); }
.preview-pane pre { white-space: pre-wrap; font: inherit; }
.control { justify-self: start; min-height: var(--h-control); padding-inline: var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); font: inherit; cursor: pointer; }
.primary { border-color: var(--c-primary); background: var(--c-primary); color: var(--c-card); font-weight: 650; }
.control:hover:not(:disabled) { border-color: var(--c-primary); }
.primary:hover:not(:disabled) { background: var(--c-primary-hover); }
.control:disabled { color: var(--c-ink-2); background: var(--c-disabled); border-color: var(--c-line); cursor: default; }
.error { color: var(--c-red); }
.hint { color: var(--c-ink-2); }
.demo { padding-inline: var(--sp-2); border-radius: var(--r-control); color: var(--c-yellow); background: var(--c-yellow-bg); }
.revision { padding-top: var(--sp-3); border-top: 1px solid var(--c-line); }
:is(input,select,textarea,button):focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 790px) { .brand-layout { grid-template-columns: minmax(0,1fr); } }
@media (max-width: 360px) { .field-grid { grid-template-columns: minmax(0,1fr); } }
</style>
