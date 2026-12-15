<template>
  <section class="audit-center" aria-labelledby="agent-audit-heading">
    <header class="audit-header">
      <div>
        <h3 id="agent-audit-heading">独立审查与修订记录</h3>
        <p v-if="data.repair_limit != null">自动修订 {{ repairs.length }} / {{ data.repair_limit }} 轮</p>
      </div>
      <button v-if="taskStatus === 'done'" class="action-button" type="button" :disabled="busy"
        @click="emit('recheck')">重新提交审查</button>
    </header>

    <ol v-if="repairs.length" class="repair-list" aria-label="定向修订记录">
      <li v-for="repair in repairs" :key="repair.attempt">
        <strong>第 {{ repair.attempt }} 轮 · {{ repairLabels[repair.state] }}</strong>
        <span>独立审查 → {{ repair.sections.map(section => STAGE_LABELS[section]).join(' → ') }}</span>
        <span v-if="repair.followup_audit_id"> → 再次独立审查</span>
        <details v-for="change in repair.changes" :key="change.section" class="repair-change">
          <summary>{{ STAGE_LABELS[change.section] }} · v{{ change.from_version }} → v{{ change.to_version }} · 首处改动</summary>
          <div><strong>修订前</strong><p>{{ change.before }}</p></div>
          <div><strong>修订后</strong><p>{{ change.after }}</p></div>
        </details>
      </li>
    </ol>

    <details v-for="audit in audits" :key="audit.audit_id" class="audit-round"
      :open="audit.audit_id === audits[0]?.audit_id">
      <summary>
        <strong>第 {{ audit.audit_version }} 次 · {{ phaseLabels[audit.phase] }}</strong>
        <span v-if="audit.audit_id !== audits[0]?.audit_id || reviewState !== 'current'">
          {{ reviewState === 'stale' ? '旧版 · 需重审' : '审查快照' }} · {{ audit.overall_status === 'PASS' ? '当时通过' : reviewLabels[audit.overall_status] }}
        </span>
        <span v-else :data-verdict="audit.overall_status">{{ reviewLabels[audit.overall_status] }}</span>
      </summary>
      <p class="audit-meta">{{ evidenceTime(audit.reviewed_at) }} · {{ audit.summary }}</p>
      <ul class="version-list" aria-label="各段受审版本">
        <li v-for="(version, source) in audit.source_versions" :key="source">
          {{ STAGE_LABELS[source] }} v{{ version }} · {{ audit.agent_results[agentIds[source]] === 'PASS' ? '该版通过' : reviewLabels[audit.agent_results[agentIds[source]]] }}
        </li>
      </ul>
      <details v-if="audit.lineage?.length" class="audit-finding">
        <summary>受审内容与来源</summary>
        <p class="audit-meta">商品资料提交于 {{ evidenceTime(audit.lineage[0].submitted_at) }}。正文摘录不能替代外部证据。</p>
        <dl v-for="entry in audit.lineage" :key="entry.section">
          <dt>{{ STAGE_LABELS[entry.section] }} v{{ entry.version }} · {{ entry.data_type === 'AI_INFERENCE' ? 'AI 推断' : '报告修订版' }} · {{ evidenceTime(entry.recorded_at) }}</dt>
          <dd v-if="entry.excerpt">{{ entry.excerpt }}</dd>
        </dl>
      </details>
      <p v-if="!audit.findings.length">本次审查未记录风险项。</p>
      <details v-for="finding in audit.findings" :key="finding.finding_id" class="audit-finding">
        <summary>
          <strong>{{ finding.basis }}</strong>
          <span>{{ severityLabels[finding.severity] }} · {{ confidenceLabels[finding.confidence] }}</span>
        </summary>
        <dl>
          <div><dt>来源</dt><dd>{{ sectionLabel(finding.source) }}
            <template v-if="sourceVersion(audit.source_versions, finding.source) != null">v{{ sourceVersion(audit.source_versions, finding.source) }}</template>
            · {{ fieldLabels[finding.field] || finding.field }}</dd></div>
          <div v-if="finding.origin"><dt>发现方式</dt><dd>{{ finding.origin === 'rule' ? '规则对照' : '模型观察 · 待核实' }}</dd></div>
          <div><dt>审查分类</dt><dd>{{ categoryLabels[finding.category] }}</dd></div>
          <div v-if="finding.quote"><dt>原文</dt><dd><blockquote>{{ finding.quote }}</blockquote></dd></div>
          <div><dt>修订建议</dt><dd>{{ finding.action }}</dd></div>
        </dl>
        <ul v-if="finding.evidence.length" class="finding-evidence">
          <li v-for="(item, index) in finding.evidence" :key="index">
            {{ evidenceLabels[item.data_type] || item.data_type }} · {{ item.source }} · {{ item.value }}
            <span v-if="item.formula"> · {{ item.formula }}</span>
          </li>
        </ul>
        <p v-if="finding.requires_human_review">处理后须再次审查。</p>
        <ul v-if="recorded(audit.audit_id, finding.finding_id).length" class="finding-evidence" aria-label="人工记录">
          <li v-for="event in recorded(audit.audit_id, finding.finding_id)" :key="event.submission_id">
            <strong>{{ actionLabels[event.action] }}</strong> · {{ evidenceTime(event.created_at) }} · {{ event.actor }}
            <span v-if="event.verification_status === 'unverified'"> · 证据待核实</span>
            <p>{{ event.note }}</p>
          </li>
        </ul>
        <div v-if="audit.audit_id === audits[0]?.audit_id && taskStatus === 'done'" class="finding-actions">
          <button type="button" class="action-button" :disabled="busy" @click="start(finding.finding_id)">添加人工记录</button>
          <button v-if="isSource(finding.source)" type="button" class="action-button" :disabled="busy"
            @click="emit('edit', finding.source)">修改对应段落</button>
        </div>
        <form v-if="selected === finding.finding_id && audit.audit_id === audits[0]?.audit_id" class="action-form"
          @submit.prevent="save(audit.audit_id, finding.finding_id)">
          <label>处理类型
            <select v-model="action" :disabled="saving">
              <option value="acknowledge">确认风险</option>
              <option value="provide_evidence">补充证据</option>
              <option value="escalate">转专业复核</option>
            </select>
          </label>
          <label>{{ action === 'provide_evidence' ? '证据说明或来源链接' : '处理意见' }}
            <textarea v-model="note" rows="3" maxlength="1800" :disabled="saving" required></textarea>
          </label>
          <p v-if="error" role="alert">{{ error }}</p>
          <button type="submit" class="action-button" :disabled="saving || !note.trim()" aria-live="polite">
            {{ saving ? '保存中…' : '保存记录' }}
          </button>
          <button type="button" class="action-button" :disabled="saving" @click="selected = ''">取消</button>
        </form>
      </details>
      <p class="audit-recommendation">{{ audit.final_recommendation }}</p>
    </details>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { ApiError, newRequestId } from '@/api/client'
import { evidenceTime, reviewLabels, saveAuditAction, type AuditAction, type ReportExecution } from '@/api/endpoints/reportExecution'
import type { ReviewSource } from '@/api/endpoints/tasks'
import { STAGE_LABELS } from '@/data/reportWorkflow'

const props = defineProps<{ taskId: string; taskStatus: string; data: ReportExecution; busy?: boolean; reviewState?: string }>()
function sourceVersion(versions: Record<ReviewSource, number>, source: string) {
  return source === 'listing' || source === 'insight' || source === 'product' ? versions[source] : null
}
const emit = defineEmits<{ recheck: []; edit: [source: ReviewSource] }>()
const audits = computed(() => [...(props.data.audits ?? [])].reverse())
const repairs = computed(() => props.data.repairs ?? [])
const localActions = ref<AuditAction[]>([])
const actions = computed(() => new Map([...(props.data.human_actions ?? []), ...localActions.value]
  .map((item) => [item.submission_id, item])))
const selected = ref('')
const action = ref<AuditAction['action']>('acknowledge')
const note = ref('')
const error = ref('')
const saving = ref(false)
let submission: { signature: string; key: string } | undefined

const agentIds = { product: 'agent_1', insight: 'agent_2', listing: 'agent_3' }
const phaseLabels = { initial: '工作流审查', 're-audit': '修订后复审', 'human-recheck': '人工发起复审' }
const repairLabels = { running: '修订中', reviewed: '已复审', unchanged: '未产生修改', failed: '修订失败', interrupted: '修订中断' }
const categoryLabels = { FACTUAL: '事实准确性', LOGIC: '逻辑一致性', COMPLIANCE: '合规', QUALITY: '内容质量' }
const severityLabels = { HIGH: '高风险', MEDIUM: '中风险', LOW: '低风险' }
const confidenceLabels = { CONFIRMED: '已定位冲突', SUSPECTED: '疑似问题', UNVERIFIED: '证据待核实' }
const actionLabels = { acknowledge: '已确认风险', provide_evidence: '已补交证据', escalate: '已标记专业复核' }
const evidenceLabels: Record<string, string> = { VERIFIED_DATA: '已核验资料', CALCULATED_DATA: '计算数据',
  AI_INFERENCE: 'AI 推断', USER_INPUT: '用户提交资料', RULE_CHECK: '规则对照' }
const fieldLabels: Record<string, string> = { capacity: '容量', weight: '重量', market: '目标市场',
  market_metric: '市场数据', certification: '认证或安全声明', audit_protocol: '审查协议', gross_margin: '毛利率',
  thermal_hot: '保温时长', thermal_cold: '保冷时长' }

function isSource(source: string): source is ReviewSource {
  return Object.prototype.hasOwnProperty.call(agentIds, source)
}
function sectionLabel(source: string): string {
  return isSource(source) ? STAGE_LABELS[source] : '独立审查'
}
function recorded(auditId: string, findingId: string): AuditAction[] {
  return [...actions.value.values()].filter(row => row.audit_id === auditId && row.finding_id === findingId)
}
function start(findingId: string): void {
  if (saving.value) return
  selected.value = findingId
  action.value = 'acknowledge'
  note.value = ''
  error.value = ''
  submission = undefined
}
async function save(auditId: string, findingId: string): Promise<void> {
  if (saving.value || props.busy || !note.value.trim()) return
  const signature = JSON.stringify([auditId, findingId, action.value, note.value.trim()])
  if (submission?.signature !== signature) submission = { signature, key: newRequestId() }
  saving.value = true
  error.value = ''
  try {
    const result = await saveAuditAction(props.taskId, auditId, {
      submission_id: submission.key, finding_id: findingId, action: action.value, note: note.value.trim(),
    })
    localActions.value.push(result.action)
    selected.value = ''
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.message : '人工记录保存失败，请重试。'
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.audit-center { min-width: 0; margin-block-start: var(--sp-4); padding-block-start: var(--sp-3); border-top: 1px solid var(--c-line); }
.audit-header { display: flex; align-items: flex-start; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
.audit-header h3 { margin: 0; font-size: 16px; }
.audit-header p, .audit-meta, .audit-recommendation { color: var(--c-ink-2); font-size: 13px; margin: 5px 0; }
.audit-round, .audit-finding { margin: 8px 0; padding: 8px 10px; border: 1px solid var(--c-line); border-radius: var(--r-control); }
.audit-round > summary, .audit-finding > summary { cursor: pointer; }
.audit-round summary span, .audit-finding summary span { margin-inline-start: 8px; font-size: 12px; color: var(--c-ink-2); }
.audit-round summary [data-verdict="BLOCKED"] { color: var(--c-red); }
.audit-round summary [data-verdict="NEEDS_REVIEW"] { color: var(--c-yellow); }
.audit-round summary [data-verdict="PASS"] { color: var(--c-green); }
.repair-list, .version-list, .finding-evidence { padding-inline-start: 19px; font-size: var(--fs-body); }
.repair-list li { margin: 5px 0; }
.repair-list strong { display: block; }
.repair-change { margin-block-start: 7px; }
.repair-change summary { cursor: pointer; color: var(--c-primary); }
.repair-change div { border-inline-start: 2px solid var(--c-line); padding-inline-start: 8px; margin-block: 8px; }
.repair-change div:last-child { border-color: var(--c-primary); }
.repair-change p { margin: 4px 0; overflow-wrap: anywhere; white-space: pre-wrap; }
.audit-finding dl { margin: 10px 0; }
.audit-finding dt { font-size: 12px; color: var(--c-ink-2); }
.audit-finding dd { margin: 2px 0 6px; overflow-wrap: anywhere; }
.audit-finding blockquote { border-inline-start: 2px solid var(--c-primary); margin: 0; padding-inline-start: 8px; }
.finding-evidence { overflow-wrap: anywhere; }
.finding-actions, .action-form { display: flex; flex-wrap: wrap; gap: 7px; margin-block-start: 8px; }
.action-form label { flex: 1 1 100%; display: grid; gap: 4px; min-width: 0; }
.action-form :is(textarea, select) { width: 100%; min-width: 0; font: inherit; padding: 8px; border: 1px solid var(--c-line);
  border-radius: var(--r-control); background: var(--c-card); color: var(--c-ink); }
.action-form textarea { resize: vertical; }
</style>
