<template>
  <dialog ref="panel" class="trace-panel" aria-labelledby="agent-trace-title" @cancel.prevent="emit('close')"
    @click.self="emit('close')">
    <div class="trace-frame">
      <header class="trace-head">
        <h2 id="agent-trace-title"><AppIcon name="compass" />智能体证据</h2>
        <span>{{ provenance }}</span>
        <button type="button" aria-label="关闭智能体证据" @click="emit('close')"><AppIcon name="close" /></button>
      </header>

      <div class="trace-content">
        <section class="facts" aria-label="输入资料">
          <h3><AppIcon name="box" />资料输入</h3>
          <div>
            <strong>{{ task.info.product || '产品名未记录' }}</strong>
            <span>{{ [task.info.platform, task.info.market].filter(Boolean).join(' · ') || '目标站点未记录' }}</span>
            <p>{{ task.info.params || task.info.selling_points || '未填写参数和卖点' }}</p>
          </div>
        </section>

        <div class="section-line">
          <h3>四个智能体如何协作</h3>
          <button type="button" @click="emit('records')">查看执行记录 <AppIcon name="arrow" /></button>
        </div>
        <p v-if="loading || error" class="notice" role="status">{{ loading ? '正在读取执行记录…' : error }}</p>
        <ol class="trace-map" aria-label="各阶段最近一次执行">
          <li v-for="(node, index) in nodes" :key="node.section" :data-stage="node.section">
            <div class="node-head">
              <span>{{ node.id || '阶段 ' + (index + 1) }}</span>
              <b :data-state="node.state">{{ node.demo ? '演示 · ' : '' }}{{ node.status }}</b>
            </div>
            <button type="button" :aria-label="'查看' + STAGE_LABELS[node.section] + '正文'" @click="emit('inspect', node.section)">
              <AppIcon :name="STAGE_ICONS[node.section]" />{{ node.role }}<AppIcon name="chevron" />
            </button>
            <p class="purpose">{{ node.purpose }}</p>
            <dl>
              <div><dt>输入</dt><dd>{{ node.input }}</dd></div>
              <div><dt>输出</dt><dd>{{ node.output || '未记录' }}{{ node.phase ? ' · ' + node.phase : '' }}</dd></div>
              <div v-if="node.section !== 'compliance'"><dt>受审</dt><dd>{{ node.reviewed || reviewMissing }}</dd></div>
              <div v-else><dt>判断</dt><dd>{{ verdict }}</dd></div>
            </dl>
          </li>
        </ol>
        <div class="scope">
          <span>各段显示最近一次执行，受审版本以当前核验快照为准。</span>
          <span v-if="current && data?.review?.rules_version != null">规则快照 v{{ data.review.rules_version }}</span>
        </div>

        <div class="decisions">
          <section>
            <h3><AppIcon name="user" />人工复核</h3>
            <strong>{{ humanStatus }}</strong>
            <p>{{ humanDetail }}</p>
            <button type="button" v-if="canLocate" @click="emit('locate')">定位待处理风险 <AppIcon name="arrow" /></button>
            <button v-else type="button" @click="emit('inspect', 'compliance')">查看合规明细 <AppIcon name="arrow" /></button>
          </section>
          <section :data-release="release.state">
            <h3><AppIcon name="shield" />当前版导出</h3>
            <strong>{{ release.label }}</strong>
            <p>{{ release.reason || '导出前服务端会再次核对正文版本和风险状态。' }}</p>
            <button type="button" @click="emit('records', true)">查看判断依据 <AppIcon name="arrow" /></button>
          </section>
        </div>
        <p class="disclaimer"><AppIcon name="info" /> 这里展示的是报告内部核验结果，不代表平台审核通过。</p>
      </div>
    </div>
  </dialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import AppIcon from '@/components/common/AppIcon.vue'
import { reviewLabels, type ReportExecution } from '@/api/endpoints/reportExecution'
import type { Task, TaskSection } from '@/api/endpoints/tasks'
import { isPendingComplianceRisk } from '@/data/complianceRisk'
import { STAGE_ICONS, STAGE_LABELS, hasCurrentReview } from '@/data/reportWorkflow'
import { agentTrace } from './agentTrace'
import type { ReportRelease } from './reportRelease'

const props = defineProps<{
  task: Task; data?: ReportExecution; release: ReportRelease; pending: number; loading: boolean; error: string
}>()
const emit = defineEmits<{ close: []; records: [decision?: boolean]; locate: []; inspect: [section: TaskSection] }>()
const panel = ref<HTMLDialogElement>()
onMounted(() => panel.value?.showModal())
onBeforeUnmount(() => panel.value?.close())

const nodes = computed(() => agentTrace(props.task, props.data))
const current = computed(() => hasCurrentReview(props.task.compliance_review))
const reviewMissing = computed(() => props.task.compliance_review?.state === 'stale' ? '已失效' : '待核验')
const provenance = computed(() => {
  if (props.task.demo || props.data?.review?.demo || nodes.value.some(row => row.demo)) {
    return nodes.value.some(row => row.demo === false) || props.data?.calls?.length
      ? '含演示记录，详见各段执行明细' : '演示数据 · 非模型生成'
  }
  return props.data?.calls?.length ? '有模型调用记录' : '模型调用未记录'
})
const verdict = computed(() => {
  if (!current.value) return reviewMissing.value
  if (props.loading) return '读取中'
  const status = props.data?.review?.overall_status
  return !props.error && status && Object.prototype.hasOwnProperty.call(reviewLabels, status) ? reviewLabels[status] : '未取得'
})
const risk = computed(() => props.task.compliance_rows.find(isPendingComplianceRisk))
const mismatch = computed(() => props.data?.review?.pending_count != null && props.data.review.pending_count !== props.pending)
const canLocate = computed(() => current.value && !mismatch.value && props.pending > 0 && !!risk.value)
const humanStatus = computed(() => {
  if (!current.value) return reviewMissing.value
  if (mismatch.value) return '风险状态需刷新'
  return props.pending ? props.pending + ' 项红黄风险待处理' : '没有待处理的红黄风险'
})
const humanDetail = computed(() => {
  if (!current.value) return '核对最新正文后，再按风险清单逐项复核。'
  if (mismatch.value) return '当前报告与执行记录中的待处理数量不一致。'
  if (canLocate.value) return '首项：' + [risk.value?.item, risk.value?.action].filter(Boolean).join('。')
  const decision = props.task.compliance_rows.find(row => ['已确认', '已整改', '不适用'].includes(row.action_status))
  return decision ? decision.action_status + '：' + decision.item : '未记录人工处理结论。'
})
</script>

<style scoped>
.trace-panel {
  width: min(1080px, calc(100vw - 32px)); max-width: none; max-height: calc(100dvh - 32px);
  padding: 0; margin: auto; border: 0; border-radius: 22px; background: var(--glacier-page);
  color: var(--glacier-ink); box-shadow: 0 30px 100px #04274440; overscroll-behavior: contain;
  font-size: 14px; line-height: 1.5; overflow-wrap: anywhere; font-variant-numeric: tabular-nums;
}
.trace-panel::backdrop { background: rgb(6 33 58 / 53%); backdrop-filter: blur(4px); }
.trace-frame { container-type: inline-size; }
.trace-panel :is(p, h2, h3, ol, dl, dd) { margin: 0; }
.trace-head, .trace-head h2, .trace-panel h3, .node-head, .scope, .section-line, .disclaimer {
  display: flex; align-items: center; gap: 8px;
}
.trace-panel button {
  border: 0; padding: 3px 0; font: inherit; font-weight: 650; font-size: 14px; color: var(--c-primary);
  background: transparent; display: inline-flex; align-items: center; gap: 5px; cursor: pointer; border-radius: 6px;
}
.trace-panel button:hover { text-decoration: underline; }
.trace-panel button:focus-visible { outline: 2px solid currentColor; outline-offset: 2px; }
.trace-head {
  position: sticky; top: 0; z-index: 2; padding: 13px 26px; background: var(--surface-night);
  color: var(--c-white); gap: 14px;
}
.trace-head h2 { font-size: 22px; color: inherit; }
.trace-head h2 .app-icon { color: var(--glacier-light); }
.trace-head span { font-size: 13px; border-inline-start: 1px solid var(--c-night-line); padding-inline-start: 14px; }
.trace-head button { margin-left: auto; justify-content: center; width: 40px; height: 40px; color: inherit; font-size: 18px; }
.trace-head button:hover { background: #ffffff24; }
.trace-content { padding: 20px 26px 16px; }
.trace-panel h3 { font-size: 16px; line-height: 1.4; color: var(--c-rail); }
.facts { display: flex; gap: 24px; align-items: center; border-bottom: 1px solid var(--glacier-line); padding-bottom: 16px; }
.facts h3 { flex: none; }
.facts > div { padding-inline-start: 24px; border-inline-start: 1px solid var(--c-selected-line); min-width: 0; }
.facts strong { font-size: 18px; margin-inline-end: 12px; }
.facts span, .facts p, .scope, .disclaimer, .decisions p { color: var(--c-ink-2); }
.facts p, .decisions p { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }

.section-line, .scope, .node-head { justify-content: space-between; flex-wrap: wrap; }
.section-line { margin: 13px 0 9px; }
.notice { color: var(--c-yellow); padding-bottom: 8px; }
.trace-map, .decisions { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); list-style: none; gap: 20px; padding: 0; }
.trace-map > li, .decisions section {
  position: relative; background: var(--c-white); border: 1px solid var(--glacier-line); border-radius: 14px; padding: 14px;
}
.trace-map > li:last-child { background: var(--glacier-wash); border-color: #a6d3e7; }
.trace-map > li:not(:last-child)::after {
  position: absolute; content: ''; width: 8px; height: 8px; border-block-start: 2px solid var(--glacier-deep);
  border-inline-end: 2px solid var(--glacier-deep); right: -14px; top: 50%; transform: rotate(45deg);
}
.node-head { color: var(--c-ink-2); font-size: 12px; gap: 2px 4px; }
.node-head span { font-family: ui-monospace, monospace; }
.node-head b { font-weight: 600; }
.node-head [data-state="completed"] { color: var(--c-green); }
.node-head :is([data-state="failed"], [data-state="interrupted"]) { color: var(--c-red); }
.trace-map button { color: var(--glacier-ink); font-size: 17px; margin-top: 5px; }
.trace-map .purpose { color: var(--c-ink-2); font-size: 13px; margin: 0 0 10px; }
.trace-map dl { border-block-start: 1px solid var(--glacier-line); padding-block-start: 9px; }
.trace-map button .app-icon { color: var(--c-primary); }
.trace-map button .app-icon:last-child { width: 15px; }
.trace-map dl { display: grid; gap: 5px; font-size: 13px; }
.trace-map dl > div { display: flex; align-items: baseline; gap: 8px; }
.trace-map dt { color: var(--c-ink-2); flex: none; }
.scope { margin: 8px 0 15px; font-size: 13px; }
.decisions { grid-template-columns: 1fr 1fr; }
.decisions section { display: flex; flex-direction: column; align-items: flex-start; padding: 14px 18px; }
.decisions strong { display: block; margin: 6px 0 2px; font-size: 19px; }
.decisions [data-release="ready"] strong { color: var(--c-green); }
.decisions :is([data-release="review"], [data-release="blocked"]) strong { color: var(--c-yellow); }
.decisions button { margin-top: auto; padding-top: 7px; }
.disclaimer { font-size: 13px; padding-top: 12px; }
@container (max-width: 910px) {
  .trace-content { padding: 16px; }
  .trace-map { grid-template-columns: 1fr 1fr; row-gap: 12px; }
  .trace-map > li { padding: 10px 12px; }
  .trace-map dl { gap: 2px; padding-top: 6px; }
  .trace-map .purpose { margin-bottom: 6px; }
  .decisions section { padding: 10px 12px; }
  .scope { margin: 6px 0 10px; }
  .trace-map > li:nth-child(2)::after { display: none; }
}
@container (max-width: 565px) {
  .trace-head { padding: 10px 13px; display: grid; grid-template-columns: 1fr auto; gap: 0 8px; }
  .trace-head h2 { font-size: 19px; }
  .trace-head span { grid-column: 1; border: 0; padding: 0; }
  .trace-head button { grid-row: 1 / 3; grid-column: 2; }
  .facts { display: grid; gap: 5px; padding-bottom: 10px; }
  .facts > div { border: 0; padding: 0; }
  .facts strong, .decisions strong { font-size: 16px; }
  .trace-panel h3 { font-size: 14px; }
  .section-line { margin-block: 8px; }
  .trace-map, .decisions { grid-template-columns: minmax(0, 1fr); gap: 10px; }
  .trace-map > li:not(:last-child)::after { display: none; }
  .trace-map button { margin: 0; min-height: 40px; font-size: 16px; }
  .decisions button, .section-line button { min-height: 40px; }
}
</style>
