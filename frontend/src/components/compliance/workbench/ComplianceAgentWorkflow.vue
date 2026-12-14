<script setup lang="ts">
/** 四 Agent 协作流程 + Agent 4 独立审查抽屉 + 重新审查。数据：/agents、/audit、/recheck。 */
import { computed, ref } from 'vue'
import { ApiError } from '@/api/client'
import {
  recheckComplianceTask,
  type AgentsResponse,
  type AuditResponse,
  type AgentAuditRecord,
} from '@/api/endpoints/complianceWorkflow'
import { formatDateTime, errorText } from '@/utils/complianceFormatter'

const props = defineProps<{
  taskId: string
  taskStatus?: string
  agents: AgentsResponse | null
  audit: AuditResponse | null
  loading: boolean
  error: string
}>()
const emit = defineEmits<{ rechecked: []; retry: [] }>()

const STAGES = [
  { section: 'product', agentNo: 'Agent 1', label: '产品分析', hint: '产品事实、卖点与参数核验' },
  { section: 'insight', agentNo: 'Agent 2', label: '市场调研', hint: '市场机会、竞品与定价洞察' },
  { section: 'listing', agentNo: 'Agent 3', label: 'Listing 优化', hint: '标题、五点与描述优化' },
  { section: 'compliance', agentNo: 'Agent 4', label: '独立质量与合规审查', hint: '独立核验前三段输出并识别合规风险' },
] as const

const CHECK_LABELS: Record<string, string> = { pass: '核验通过', risk: '发现风险', manual_review: '需人工核验' }
const AUDIT_LABELS: Record<string, string> = {
  PASS: '当前核验通过', WARNING: '有合规提示', BLOCKED: '禁止发布', NEEDS_REVIEW: '需人工复核',
}
const STATE_LABELS: Record<string, string> = { current: '当前', stale: '已过期', pending: '待核验' }

const drawerOpen = ref(false)
const rechecking = ref(false)
const notice = ref('')
const recheckError = ref('')

const latestAudit = computed<AgentAuditRecord | null>(() => {
  const list = props.audit?.agent_audits?.length ? props.audit.agent_audits : props.agents?.agent_audits ?? []
  return list.length ? list[list.length - 1] : null
})
const reviewState = computed(() => props.audit?.compliance_review?.state || props.agents?.compliance_review?.state || '')
const reviewChecks = computed(() => props.audit?.compliance_review?.checks || props.agents?.compliance_review?.checks || {})
const hasAudit = computed(() => Boolean(latestAudit.value) || Object.keys(reviewChecks.value).length > 0)
const taskRunning = computed(() => props.taskStatus === 'running')

const stages = computed(() => STAGES.map((stage, index) => {
  const info = props.agents?.sections?.find((item) => item.section === stage.section)
  const check = reviewChecks.value[stage.section]
  const agentKey = `agent_${index + 1}`
  const agentResult = latestAudit.value?.agent_results?.[agentKey]
  let resultLabel = '暂无审查记录'
  let resultTone = 'muted'
  let summary = ''
  if (stage.section === 'compliance') {
    if (latestAudit.value) {
      resultLabel = AUDIT_LABELS[latestAudit.value.overall_status] || latestAudit.value.overall_status || '已审查'
      resultTone = latestAudit.value.overall_status === 'PASS' ? 'good'
        : latestAudit.value.overall_status === 'WARNING' ? 'warn'
          : latestAudit.value.overall_status === 'BLOCKED' ? 'danger' : 'accent'
      summary = latestAudit.value.summary || ''
    }
  } else if (check?.status) {
    resultLabel = CHECK_LABELS[check.status] || check.status
    resultTone = check.status === 'pass' ? 'good' : check.status === 'risk' ? 'danger' : 'accent'
    summary = check.summary || ''
  } else if (agentResult) {
    resultLabel = AUDIT_LABELS[agentResult] || agentResult
    resultTone = agentResult === 'PASS' ? 'good' : agentResult === 'WARNING' ? 'warn' : agentResult === 'BLOCKED' ? 'danger' : 'accent'
  }
  return {
    ...stage,
    hasContent: Boolean(info?.has_content),
    contentLength: info?.content_length ?? 0,
    version: info?.version ?? null,
    exists: Boolean(info),
    badge: info?.has_content ? '已生成' : (info ? '无输出' : '暂无记录'),
    badgeTone: info?.has_content ? 'good' : 'muted',
    resultLabel,
    resultTone,
    summary,
  }
}))

const findings = computed(() => latestAudit.value?.findings ?? [])
const audits = computed(() => {
  const list = props.audit?.agent_audits?.length ? props.audit.agent_audits : props.agents?.agent_audits ?? []
  return [...list].sort((a, b) => (b.audit_version || 0) - (a.audit_version || 0))
})
const recheckHistory = computed(() => props.audit?.recheck_history ?? [])
const needsReview = computed(() => props.audit?.needs_review ?? [])
const SECTION_NAMES: Record<string, string> = { product: '产品分析', insight: '市场洞察', listing: 'Listing 优化', compliance: '合规核验' }

function closeDrawer() { drawerOpen.value = false }

defineExpose({ runRecheck })

async function runRecheck(): Promise<void> {
  if (rechecking.value) return
  notice.value = ''
  recheckError.value = ''
  if (taskRunning.value) {
    recheckError.value = '任务正在执行中，请等待执行结束后再重新审查。'
    return
  }
  rechecking.value = true
  try {
    await recheckComplianceTask(props.taskId)
    notice.value = '已重新完成合规审查，风险与统计已刷新。'
    emit('rechecked')
  } catch (cause) {
    if (cause instanceof ApiError) {
      if (cause.status === 409) recheckError.value = '任务正在执行中（409 冲突），请等待执行结束后再试。'
      else if (cause.status === 503) recheckError.value = '模型不可用，无法执行重新审查。请检查模型配置后再试。'
      else if (cause.status === 401) recheckError.value = '登录已失效，请重新登录后再操作。'
      else if (cause.status === 403) recheckError.value = '当前账号无权重新审查该任务。'
      else if (cause.status === 404) recheckError.value = '任务不存在，或无权访问。'
      else recheckError.value = cause.message || errorText(cause, '重新审查失败')
    } else {
      recheckError.value = errorText(cause, '重新审查失败')
    }
  } finally {
    rechecking.value = false
  }
}
</script>

<template>
  <section id="cw-agents" class="cw-card cw-agents" aria-label="四 Agent 协作流程">
    <header class="cw-card-head">
      <div>
        <h3>四 Agent 协作流程</h3>
        <p>产品分析 → 市场调研 → Listing 优化 → 独立质量与合规审查 · 执行记录来自真实接口</p>
      </div>
      <div class="cw-head-actions">
        <button type="button" class="cw-btn cw-btn--ghost" @click="drawerOpen = true">Agent 4 详情</button>
        <button type="button" class="cw-btn cw-btn--primary" :disabled="rechecking || loading || taskRunning" @click="runRecheck">
          {{ rechecking ? '正在重新审查…' : '重新审查' }}
        </button>
      </div>
    </header>

    <p v-if="taskRunning" class="cw-inline-note" role="status">任务正在执行中，执行结束后可重新审查。</p>
    <p v-if="notice" class="cw-inline-success" role="status">{{ notice }}</p>
    <p v-if="recheckError" class="cw-inline-error" role="alert">{{ recheckError }}</p>
    <p v-if="loading && !agents" class="cw-state" role="status">正在读取 Agent 执行记录…</p>
    <div v-else-if="error && !agents" class="cw-state cw-state--error" role="alert">
      <span>Agent 执行记录加载失败：{{ error }}</span>
      <button type="button" class="cw-btn cw-btn--ghost" @click="emit('retry')">重试</button>
    </div>
    <template v-else>
      <p v-if="error" class="cw-inline-error" role="alert">刷新失败：{{ error }}（显示上次数据）</p>
      <ol class="cw-agent-flow">
        <li v-for="(stage, index) in stages" :key="stage.section" class="cw-agent" :data-section="stage.section">
          <header class="cw-agent-head">
            <span class="cw-agent-idx">{{ index + 1 }}</span>
            <div class="cw-agent-name">
              <strong>{{ stage.label }}</strong>
              <small>{{ stage.agentNo }} · {{ stage.hint }}</small>
            </div>
            <span class="cw-badge" :data-tone="stage.badgeTone">{{ stage.badge }}</span>
          </header>
          <dl class="cw-agent-meta">
            <div><dt>输出内容</dt><dd>{{ stage.exists ? (stage.hasContent ? '已生成' : '暂无输出') : '暂无记录' }}</dd></div>
            <div><dt>内容长度</dt><dd>{{ stage.exists ? `${stage.contentLength} 字` : '—' }}</dd></div>
            <div><dt>当前版本</dt><dd>{{ stage.version ? `v${stage.version}` : '—' }}</dd></div>
            <div><dt>审查结果</dt><dd><span class="cw-badge cw-badge--sm" :data-tone="stage.resultTone">{{ stage.resultLabel }}</span></dd></div>
          </dl>
          <p class="cw-agent-summary">{{ stage.summary || (stage.section === 'compliance' ? '暂无审查记录' : '暂无审查摘要') }}</p>
        </li>
      </ol>

      <div class="cw-audit-brief">
        <div>
          <span class="cw-badge" :data-tone="reviewState === 'current' ? 'good' : reviewState === 'stale' ? 'warn' : 'muted'">
            复核状态：{{ STATE_LABELS[reviewState] || reviewState || '暂无记录' }}
          </span>
          <span v-if="hasAudit" class="cw-muted">
            最新审查：{{ latestAudit ? (AUDIT_LABELS[latestAudit.overall_status] || latestAudit.overall_status) : '—' }}
            · {{ audits.length }} 条审查记录 · {{ findings.length }} 项发现
          </span>
          <span v-else class="cw-muted">暂无审查记录</span>
        </div>
        <div class="cw-audit-links">
          <span v-if="needsReview.length" class="cw-muted">需人工复核：{{ needsReview.map((s) => SECTION_NAMES[s] || s).join('、') }}</span>
          <button type="button" class="cw-link" @click="drawerOpen = true">查看 Agent 4 独立审查 →</button>
        </div>
      </div>
    </template>

    <!-- Agent 4 详情抽屉 -->
    <div v-if="drawerOpen" class="cw-drawer-overlay" @click.self="closeDrawer">
      <aside class="cw-drawer cw-agent-drawer" role="dialog" aria-modal="true" aria-label="Agent 4 独立审查详情">
        <header class="cw-drawer-head">
          <div>
            <h3>Agent 4 · 独立质量与合规审查</h3>
            <p>审查状态、检查项、问题记录、修正历史与复核状态</p>
          </div>
          <button type="button" class="cw-icon-btn" aria-label="关闭 Agent 4 详情" @click="closeDrawer">✕</button>
        </header>
        <div class="cw-drawer-body">
          <section class="cw-drawer-block">
            <h4>审查状态</h4>
            <template v-if="latestAudit">
              <p class="cw-kv"><span>整体结论</span><strong class="cw-badge" :data-tone="latestAudit.overall_status === 'PASS' ? 'good' : latestAudit.overall_status === 'WARNING' ? 'warn' : latestAudit.overall_status === 'BLOCKED' ? 'danger' : 'accent'">{{ AUDIT_LABELS[latestAudit.overall_status] || latestAudit.overall_status }}</strong></p>
              <p class="cw-kv"><span>审查版本</span><span>第 {{ latestAudit.audit_version }} 次审查 · {{ latestAudit.phase || '—' }}</span></p>
              <p class="cw-kv"><span>审查时间</span><span>{{ latestAudit.reviewed_at ? formatDateTime(latestAudit.reviewed_at) : '—' }}</span></p>
              <p class="cw-kv"><span>复核状态</span><span>{{ STATE_LABELS[reviewState] || reviewState || '暂无记录' }}</span></p>
              <p class="cw-kv"><span>需人工复核</span><span>{{ needsReview.length ? needsReview.map((s) => SECTION_NAMES[s] || s).join('、') : '无' }}</span></p>
              <p class="cw-kv"><span>摘要</span><span>{{ latestAudit.summary || '—' }}</span></p>
              <p v-if="latestAudit.final_recommendation" class="cw-kv"><span>建议</span><span>{{ latestAudit.final_recommendation }}</span></p>
            </template>
            <p v-else class="cw-muted">暂无审查记录</p>
          </section>

          <section class="cw-drawer-block">
            <h4>检查项</h4>
            <table v-if="Object.keys(reviewChecks).length" class="cw-mini-table">
              <thead><tr><th>段落</th><th>结果</th><th>核验版本</th><th>摘要</th></tr></thead>
              <tbody>
                <tr v-for="(check, section) in reviewChecks" :key="section">
                  <td>{{ SECTION_NAMES[section] || section }}</td>
                  <td><span class="cw-badge cw-badge--sm" :data-tone="check.status === 'pass' ? 'good' : check.status === 'risk' ? 'danger' : 'accent'">{{ CHECK_LABELS[check.status || ''] || check.status || '—' }}</span></td>
                  <td>{{ check.version ? `v${check.version}` : '—' }}</td>
                  <td>{{ check.summary || '—' }}</td>
                </tr>
              </tbody>
            </table>
            <p v-else class="cw-muted">暂无检查项记录</p>
          </section>

          <section class="cw-drawer-block">
            <h4>问题记录 <small>{{ findings.length }} 项</small></h4>
            <ul v-if="findings.length" class="cw-finding-list">
              <li v-for="(item, index) in findings" :key="String(item.finding_id) || index">
                <div class="cw-finding-head">
                  <span class="cw-badge cw-badge--sm" :data-tone="item.severity === 'HIGH' ? 'danger' : item.severity === 'MEDIUM' ? 'warn' : 'muted'">{{ item.severity || '—' }}</span>
                  <strong>{{ item.problem || item.reason || item.basis || '未命名发现' }}</strong>
                </div>
                <p v-if="item.recommended_fix || item.action" class="cw-muted">建议：{{ item.recommended_fix || item.action }}</p>
                <p class="cw-muted cw-finding-meta">
                  {{ item.category || '—' }} · {{ item.source_agent || '—' }}<template v-if="item.status"> · {{ item.status }}</template>
                </p>
              </li>
            </ul>
            <p v-else class="cw-muted">暂无问题记录</p>
          </section>

          <section class="cw-drawer-block">
            <h4>修正历史</h4>
            <ul v-if="audits.length" class="cw-history">
              <li v-for="item in audits" :key="item.audit_id">
                <strong>第 {{ item.audit_version }} 次审查</strong>
                <span class="cw-badge cw-badge--sm" :data-tone="item.overall_status === 'PASS' ? 'good' : item.overall_status === 'BLOCKED' ? 'danger' : 'warn'">{{ AUDIT_LABELS[item.overall_status] || item.overall_status }}</span>
                <small>{{ item.phase || '—' }} · {{ item.reviewed_at ? formatDateTime(item.reviewed_at) : '—' }}</small>
                <p class="cw-muted">{{ item.summary || '—' }}</p>
              </li>
            </ul>
            <p v-else class="cw-muted">暂无修正历史</p>
            <p v-if="recheckHistory.length" class="cw-muted">重新审查记录：{{ recheckHistory.length }} 条</p>
            <p v-else class="cw-muted">暂无重新审查记录</p>
          </section>

          <section class="cw-drawer-block">
            <h4>复核状态</h4>
            <p class="cw-kv"><span>当前核验状态</span><span>{{ STATE_LABELS[reviewState] || reviewState || '暂无记录' }}</span></p>
            <p class="cw-kv"><span>待人工复核段落</span><span>{{ needsReview.length ? needsReview.map((s) => SECTION_NAMES[s] || s).join('、') : '无' }}</span></p>
          </section>
        </div>
        <footer class="cw-drawer-foot">
          <button type="button" class="cw-btn cw-btn--ghost" @click="closeDrawer">关闭</button>
          <button type="button" class="cw-btn cw-btn--primary" :disabled="rechecking || taskRunning" @click="runRecheck">
            {{ rechecking ? '正在重新审查…' : '重新审查' }}
          </button>
        </footer>
      </aside>
    </div>
  </section>
</template>
