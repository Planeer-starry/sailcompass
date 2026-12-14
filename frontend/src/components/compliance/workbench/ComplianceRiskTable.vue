<script setup lang="ts">
/**
 * 风险列表：搜索 / 等级筛选 / 状态筛选 / 排序 / 分页 / 批量操作 / CSV 导出。
 * 数据：GET /compliance/risks（真实分页参数 page/page_size；为支持全量搜索一次取 page_size=100 后前端筛选分页）。
 * 处理人 / 更新时间：后端列表不返回 → 通过时间线与整改记录读取真实值（enrichRiskRow）。
 */
import { computed, ref, watch } from 'vue'
import { ApiError } from '@/api/client'
import {
  batchAssign,
  batchStatus,
  batchSubmit,
  enrichRiskRow,
  exportRisksCsv,
  listHandlerOptions,
  listRisks,
  type BatchItemResult,
  type BatchStatusRow,
  type HandlerOption,
  type RiskEnrichment,
  type RiskItem,
} from '@/api/endpoints/complianceWorkflow'
import { PROCESSING_STATUSES, RISK_LEVELS, statusMeta } from '@/config/complianceStatus'
import { errorText, formatDateTime, saveBlob } from '@/utils/complianceFormatter'

const props = defineProps<{ taskId: string; isAdmin: boolean; currentUserId: string; currentUsername: string; refreshTick: number }>()
const emit = defineEmits<{ open: [risk: RiskItem]; changed: [] }>()

const PAGE_SIZE = 20
const rows = ref<RiskItem[]>([])
const total = ref(0)
const loading = ref(false)
const error = ref('')
const notice = ref('')
const actionError = ref('')

const search = ref('')
const levelFilter = ref('')
const statusFilter = ref('')
const sortKey = ref('default')
const page = ref(1)
const selected = ref<string[]>([])
const enrichment = ref<Record<string, RiskEnrichment>>({})
const userNames = ref<Record<string, string>>({})

let controller: AbortController | undefined

const levelWeight: Record<string, number> = { 红: 3, 黄: 2, 绿: 1 }
const statusWeight: Record<string, number> = { pending: 0, processing: 1, awaiting_review: 2, rejected: 3, further_review: 4, verified: 5, no_action_required: 6 }

const filtered = computed(() => {
  let list = rows.value
  if (levelFilter.value) list = list.filter((row) => row.risk_level === levelFilter.value)
  if (statusFilter.value) list = list.filter((row) => (row.processing_status || 'pending') === statusFilter.value)
  const term = search.value.trim().toLowerCase()
  if (term) {
    list = list.filter((row) => `${row.item || ''} ${row.basis || ''}`.toLowerCase().includes(term))
  }
  const sorted = [...list]
  if (sortKey.value === 'level-desc') sorted.sort((a, b) => (levelWeight[b.risk_level] || 0) - (levelWeight[a.risk_level] || 0))
  else if (sortKey.value === 'level-asc') sorted.sort((a, b) => (levelWeight[a.risk_level] || 0) - (levelWeight[b.risk_level] || 0))
  else if (sortKey.value === 'status') sorted.sort((a, b) => (statusWeight[a.processing_status] || 0) - (statusWeight[b.processing_status] || 0))
  else if (sortKey.value === 'updated-desc') sorted.sort((a, b) => (enrichment.value[b.risk_id]?.updated_at || '').localeCompare(enrichment.value[a.risk_id]?.updated_at || ''))
  else if (sortKey.value === 'name') sorted.sort((a, b) => (a.item || '').localeCompare(b.item || '', 'zh-CN'))
  return sorted
})
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))
const paged = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))
const pageIds = computed(() => paged.value.map((row) => row.risk_id))
const allPageSelected = computed(() => pageIds.value.length > 0 && pageIds.value.every((id) => selected.value.includes(id)))

watch([search, levelFilter, statusFilter, sortKey], () => { page.value = 1 })
watch(pageCount, (count) => { if (page.value > count) page.value = count })
watch(() => props.taskId, () => { resetState(); void load() })
watch(() => props.refreshTick, () => { void load() })

function resetState(): void {
  rows.value = []; total.value = 0; selected.value = []; enrichment.value = {}
  search.value = ''; levelFilter.value = ''; statusFilter.value = ''; sortKey.value = 'default'; page.value = 1
}

async function load(): Promise<void> {
  controller?.abort()
  const request = controller = new AbortController()
  loading.value = true
  error.value = ''
  try {
    const [res] = await Promise.all([
      listRisks({ task_id: props.taskId, page: 1, page_size: 100 }, request.signal),
      props.isAdmin ? listHandlerOptions('', request.signal).then((users) => {
        const map: Record<string, string> = {}
        users.forEach((user) => { map[user.id] = user.username })
        userNames.value = map
      }).catch(() => {}) : Promise.resolve(),
    ])
    if (request.signal.aborted) return
    rows.value = res.items || []
    total.value = res.total ?? rows.value.length
    const gone = selected.value.filter((id) => !rows.value.some((row) => row.risk_id === id))
    if (gone.length !== selected.value.length) selected.value = selected.value.filter((id) => !gone.includes(id))
    void loadEnrichment(rows.value, request.signal)
  } catch (cause) {
    if (request.signal.aborted) return
    error.value = apiMessage(cause, '风险列表加载失败')
  } finally {
    if (controller === request) loading.value = false
  }
}

async function loadEnrichment(list: RiskItem[], signal: AbortSignal): Promise<void> {
  const targets = list.filter((row) => (row.processing_status || 'pending') !== 'pending')
  if (!targets.length) return
  const next: Record<string, RiskEnrichment> = { ...enrichment.value }
  await Promise.all(targets.map(async (row) => {
    try { next[row.risk_id] = await enrichRiskRow(props.taskId, row.risk_id, signal) } catch { /* 富化失败不阻断列表 */ }
  }))
  if (!signal.aborted) enrichment.value = { ...next }
}

function apiMessage(cause: unknown, fallback: string): string {
  if (cause instanceof ApiError) {
    if (cause.status === 401) return '登录已失效，请重新登录后再试。'
    if (cause.status === 403) return '当前账号无权执行该操作。'
    if (cause.status === 404) return '数据不存在或无权访问。'
    if (cause.status === 409) return '任务正在执行中，请稍后再试。'
    if (cause.status === 503) return '模型暂不可用，请稍后再试。'
    return cause.message || fallback
  }
  return errorText(cause, fallback)
}

function toggleRow(riskId: string): void {
  selected.value = selected.value.includes(riskId) ? selected.value.filter((id) => id !== riskId) : [...selected.value, riskId]
}
function togglePage(): void {
  if (allPageSelected.value) selected.value = selected.value.filter((id) => !pageIds.value.includes(id))
  else selected.value = [...new Set([...selected.value, ...pageIds.value])]
}
function clearSelection(): void { selected.value = [] }

function handlerLabel(risk: RiskItem): string {
  const value = enrichment.value[risk.risk_id]?.handler
  if (!value) return '—'
  return userNames.value[value] || value
}
function updatedLabel(risk: RiskItem): string {
  return formatDateTime(enrichment.value[risk.risk_id]?.updated_at)
}
function riskState(risk: RiskItem) { return statusMeta(risk.processing_status) }

/* ------------------------------ 批量操作 ------------------------------ */

const batchMode = ref<'' | 'assign' | 'submit' | 'status'>('')
const batchBusy = ref(false)
const batchError = ref('')
const batchResult = ref<{ kind: 'assign' | 'submit' | 'status'; total: number; success: number; failed: number; items: (BatchItemResult | BatchStatusRow)[] } | null>(null)
const batchHandlerId = ref('')
const handlerOptions = ref<HandlerOption[]>([])
const handlerLoading = ref(false)
const batchAction = ref('')
const batchNotes = ref('')
const batchAttachments = ref('')

function openBatch(mode: 'assign' | 'submit' | 'status'): void {
  if (!selected.value.length) return
  batchMode.value = mode
  batchError.value = ''
  batchResult.value = null
  if (mode === 'assign' && props.isAdmin && !handlerOptions.value.length) void loadHandlers()
  if (mode === 'assign') batchHandlerId.value = props.currentUserId
}
async function loadHandlers(): Promise<void> {
  handlerLoading.value = true
  try { handlerOptions.value = await listHandlerOptions('') } catch { handlerOptions.value = [] } finally { handlerLoading.value = false }
}
function closeBatch(): void { if (batchBusy.value) return; batchMode.value = ''; batchResult.value = null; batchError.value = '' }

function parseAttachments(): string[] {
  return batchAttachments.value.split(/[,，\s]+/).map((item) => item.trim()).filter(Boolean)
}

async function runBatch(): Promise<void> {
  if (batchBusy.value || !selected.value.length) return
  batchBusy.value = true
  batchError.value = ''
  batchResult.value = null
  const ids = [...selected.value]
  const mode = batchMode.value
  try {
    if (mode === 'assign') {
      const handler = props.isAdmin ? batchHandlerId.value : props.currentUserId
      if (!handler) { batchError.value = '请选择处理人（处理人必须来自真实用户）。'; return }
      const data = await batchAssign(props.taskId, ids, handler)
      batchResult.value = { kind: 'assign', total: data.total, success: data.success, failed: data.failed, items: data.results }
    } else if (mode === 'submit') {
      if (!batchAction.value.trim()) { batchError.value = '请填写整改措施后再批量提交。'; return }
      const attachments = parseAttachments()
      if (!attachments.length) { batchError.value = '批量提交至少需要填写一个附件 ID（不跳过附件要求）。'; return }
      const data = await batchSubmit(props.taskId, ids.map((riskId) => ({
        risk_id: riskId, remediation_action: batchAction.value.trim(), remediation_notes: batchNotes.value.trim(), attachment_ids: attachments,
      })))
      batchResult.value = { kind: 'submit', total: data.total, success: data.success, failed: data.failed, items: data.results }
    } else if (mode === 'status') {
      const data = await batchStatus(props.taskId, ids)
      batchResult.value = { kind: 'status', total: data.total, success: data.results.filter((row) => row.ok).length, failed: data.results.filter((row) => !row.ok).length, items: data.results }
    }
    notice.value = batchResult.value
      ? `批量${mode === 'assign' ? '分配' : mode === 'submit' ? '提交' : '查询'}完成：成功 ${batchResult.value.success} 项${batchResult.value.failed ? `，失败 ${batchResult.value.failed} 项（见下方逐项原因）` : ''}。`
      : ''
    emit('changed')
    if (mode !== 'status') void load()
  } catch (cause) {
    batchError.value = apiMessage(cause, '批量操作失败')
  } finally {
    batchBusy.value = false
  }
}

/* ------------------------------ CSV 导出 ------------------------------ */

const exporting = ref(false)
async function exportCsv(): Promise<void> {
  if (exporting.value) return
  exporting.value = true
  notice.value = ''
  actionError.value = ''
  try {
    const { blob, filename } = await exportRisksCsv(props.taskId)
    saveBlob(blob, filename || `compliance-risks-${props.taskId.slice(0, 12)}.csv`)
    notice.value = '风险清单 CSV 已导出。'
  } catch (cause) {
    actionError.value = apiMessage(cause, 'CSV 导出失败')
  } finally {
    exporting.value = false
  }
}

function resultTitle(item: BatchItemResult | BatchStatusRow): string {
  const riskId = item.risk_id || ''
  const row = rows.value.find((entry) => entry.risk_id === riskId)
  return row ? `${row.item}` : riskId
}

void load()
</script>

<template>
  <section id="cw-risks" class="cw-card cw-risks" aria-label="风险列表">
    <header class="cw-card-head">
      <div>
        <h3>风险列表 <small>共 {{ total }} 项</small></h3>
        <p>七状态管理 · 风险详情 / 证据依据 / 整改记录 / 人工复核 / 操作历史</p>
      </div>
      <div class="cw-head-actions">
        <button type="button" class="cw-btn cw-btn--ghost" :disabled="exporting" @click="exportCsv">
          {{ exporting ? '正在导出…' : '导出风险清单 CSV' }}
        </button>
      </div>
    </header>

    <div class="cw-toolbar">
      <label class="cw-search">
        <span class="visually-hidden">搜索风险名称</span>
        <input v-model.trim="search" type="search" placeholder="搜索风险名称 / 风险依据…" maxlength="80" />
      </label>
      <label class="cw-select">
        <span class="visually-hidden">风险等级筛选</span>
        <select v-model="levelFilter">
          <option value="">全部等级</option>
          <option v-for="level in RISK_LEVELS" :key="level.value" :value="level.value">{{ level.label }}（{{ level.value }}）</option>
        </select>
      </label>
      <label class="cw-select">
        <span class="visually-hidden">处理状态筛选</span>
        <select v-model="statusFilter">
          <option value="">全部状态</option>
          <option v-for="status in PROCESSING_STATUSES" :key="status.value" :value="status.value">{{ status.label }}</option>
        </select>
      </label>
      <label class="cw-select">
        <span class="visually-hidden">排序</span>
        <select v-model="sortKey">
          <option value="default">默认排序</option>
          <option value="level-desc">等级：高 → 低</option>
          <option value="level-asc">等级：低 → 高</option>
          <option value="status">按处理状态</option>
          <option value="updated-desc">更新时间：新 → 旧</option>
          <option value="name">风险名称</option>
        </select>
      </label>
    </div>

    <p v-if="notice" class="cw-inline-success" role="status">{{ notice }}</p>
    <p v-if="actionError" class="cw-inline-error" role="alert">{{ actionError }}</p>
    <p v-if="loading" class="cw-state" role="status">正在读取风险列表…</p>
    <div v-else-if="error" class="cw-state cw-state--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" class="cw-btn cw-btn--ghost" @click="load">重试</button>
    </div>
    <template v-else>
      <div v-if="!rows.length" class="cw-state cw-state--empty">
        <strong>暂无风险条目</strong>
        <span>该任务还没有合规风险记录；可先完成四 Agent 审查后重新查看。</span>
      </div>
      <template v-else>
        <div v-if="selected.length" class="cw-batchbar" role="region" aria-label="批量操作">
          <span>已选 {{ selected.length }} 项</span>
          <button type="button" class="cw-btn cw-btn--ghost" @click="openBatch('assign')">批量分配处理人</button>
          <button type="button" class="cw-btn cw-btn--ghost" @click="openBatch('submit')">批量提交整改</button>
          <button type="button" class="cw-btn cw-btn--ghost" @click="openBatch('status')">批量查询状态</button>
          <button type="button" class="cw-link" @click="clearSelection">清空选择</button>
        </div>

        <div class="cw-table-wrap">
          <table class="cw-table">
            <thead>
              <tr>
                <th class="cw-col-check"><input type="checkbox" :checked="allPageSelected" aria-label="选择当前页全部风险" @change="togglePage" /></th>
                <th>风险项</th>
                <th>等级</th>
                <th>风险说明</th>
                <th>处理人</th>
                <th>处理状态</th>
                <th>更新时间</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="risk in paged" :key="risk.risk_id" :class="{ 'is-selected': selected.includes(risk.risk_id) }">
                <td class="cw-col-check"><input type="checkbox" :checked="selected.includes(risk.risk_id)" :aria-label="`选择风险 ${risk.item}`" @change="toggleRow(risk.risk_id)" /></td>
                <td>
                  <button type="button" class="cw-risk-name" @click="emit('open', risk)">{{ risk.item }}</button>
                  <small v-if="risk.need_verify === '是'" class="cw-need-verify">需人工核实</small>
                </td>
                <td><span class="cw-badge" :data-tone="RISK_LEVELS.find((l) => l.value === risk.risk_level)?.tone || 'muted'">{{ RISK_LEVELS.find((l) => l.value === risk.risk_level)?.label || risk.risk_level }}</span></td>
                <td class="cw-col-basis" :title="risk.basis">{{ risk.basis || '—' }}</td>
                <td>{{ handlerLabel(risk) }}</td>
                <td><span class="cw-badge" :data-tone="riskState(risk).tone">{{ riskState(risk).label }}</span></td>
                <td class="cw-col-time">{{ updatedLabel(risk) }}</td>
                <td><button type="button" class="cw-link" @click="emit('open', risk)">查看详情</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="!filtered.length" class="cw-state cw-state--empty">
          <strong>没有匹配的风险</strong><span>试试更换搜索关键字或筛选条件。</span>
        </p>

        <footer class="cw-pager">
          <span>第 {{ page }} / {{ pageCount }} 页 · 当前筛选 {{ filtered.length }} 项</span>
          <div class="cw-pager-btns">
            <button type="button" class="cw-btn cw-btn--ghost" :disabled="page <= 1" @click="page -= 1">上一页</button>
            <button type="button" class="cw-btn cw-btn--ghost" :disabled="page >= pageCount" @click="page += 1">下一页</button>
          </div>
        </footer>
      </template>
    </template>

    <!-- 批量操作弹窗 -->
    <div v-if="batchMode" class="cw-modal-overlay" @click.self="closeBatch">
      <div class="cw-modal" role="dialog" aria-modal="true" :aria-label="`批量${batchMode === 'assign' ? '分配处理人' : batchMode === 'submit' ? '提交整改' : '查询状态'}`">
        <header class="cw-modal-head">
          <h3>{{ batchMode === 'assign' ? '批量分配处理人' : batchMode === 'submit' ? '批量提交整改' : '批量查询处理状态' }} <small>已选 {{ selected.length }} 项</small></h3>
          <button type="button" class="cw-icon-btn" aria-label="关闭批量操作" :disabled="batchBusy" @click="closeBatch">✕</button>
        </header>
        <div class="cw-modal-body">
          <p v-if="batchError" class="cw-inline-error" role="alert">{{ batchError }}</p>
          <template v-if="batchMode === 'assign'">
            <template v-if="isAdmin">
              <p class="cw-muted">处理人来自现有用户列表（真实账号）。</p>
              <label class="cw-field">处理人
                <select v-model="batchHandlerId" class="cw-input">
                  <option value="" disabled>{{ handlerLoading ? '正在读取用户列表…' : '请选择处理人' }}</option>
                  <option v-for="user in handlerOptions" :key="user.id" :value="user.id">{{ user.username }}</option>
                </select>
              </label>
            </template>
            <p v-else class="cw-muted">将把所选风险分配给自己（{{ currentUsername || currentUserId }}）。其他处理人需管理员分配。</p>
            <p class="cw-muted">批量分配不会跳过整改与人工复核；分配后状态变为「处理中」。</p>
          </template>
          <template v-else-if="batchMode === 'submit'">
            <label class="cw-field">整改措施（必填）<textarea v-model="batchAction" class="cw-input" rows="3" placeholder="对所选风险统一填写的整改措施…" maxlength="2000" /></label>
            <label class="cw-field">整改说明（选填）<textarea v-model="batchNotes" class="cw-input" rows="2" placeholder="补充处理过程、核验依据…" maxlength="8000" /></label>
            <label class="cw-field">附件 ID（必填，逗号分隔）<input v-model="batchAttachments" class="cw-input" placeholder="例如 file-1,file-2" /></label>
            <p class="cw-muted">逐项提交，缺附件 / 无整改记录（需先创建整改任务）等会单项失败并显示原因；不会跳过复核直接标记为已通过。</p>
          </template>
          <template v-else>
            <p class="cw-muted">查询所选风险的最新处理状态、最近整改状态与整改数量。</p>
          </template>

          <div v-if="batchResult" class="cw-batch-result">
            <p class="cw-batch-summary">
              共 {{ batchResult.total }} 项 · 成功 <strong>{{ batchResult.success }}</strong> 项 · 失败 <strong :class="{ 'cw-danger-text': batchResult.failed > 0 }">{{ batchResult.failed }}</strong> 项
            </p>
            <ul class="cw-batch-list">
              <li v-for="(item, index) in batchResult.items" :key="`${item.risk_id}-${index}`" :data-ok="item.ok">
                <strong>{{ resultTitle(item) }}</strong>
                <template v-if="item.ok">
                  <span class="cw-badge cw-badge--sm" data-tone="good">成功</span>
                  <span v-if="'processing_status' in item && item.processing_status" class="cw-muted">状态：{{ statusMeta(item.processing_status).label }}</span>
                  <span v-if="'latest_remediation_status' in item && item.latest_remediation_status" class="cw-muted">最近整改：{{ item.latest_remediation_status }}</span>
                </template>
                <template v-else>
                  <span class="cw-badge cw-badge--sm" data-tone="danger">失败</span>
                  <span class="cw-muted">{{ item.error?.message || '未知错误' }}<template v-if="item.error?.code">（{{ item.error.code }}）</template></span>
                </template>
              </li>
            </ul>
          </div>
        </div>
        <footer class="cw-modal-foot">
          <button type="button" class="cw-btn cw-btn--ghost" :disabled="batchBusy" @click="closeBatch">{{ batchResult ? '关闭' : '取消' }}</button>
          <button type="button" class="cw-btn cw-btn--primary" :disabled="batchBusy" @click="runBatch">
            {{ batchBusy ? '正在处理…' : batchMode === 'status' ? '查询状态' : batchMode === 'assign' ? '确认分配' : '确认提交' }}
          </button>
        </footer>
      </div>
    </div>
  </section>
</template>
