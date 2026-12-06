<template>
  <section class="admin-panel bento-card" aria-labelledby="admin-panel-title">
    <header class="panel-heading">
      <div><h2 id="admin-panel-title" ref="panelTitle" tabindex="-1">{{ sectionInfo[section].title }}</h2><p>{{ sectionInfo[section].description }}</p></div>
      <button type="button" class="action-button" :disabled="loading" @click="load(cursor)">
        <AppIcon name="refresh" /> 刷新
      </button>
    </header>
    <form v-if="searchable && (loaded || searching)" class="admin-search" @submit.prevent="search">
      <label for="admin-query">{{ section === 'audit' ? '搜索操作记录' : '搜索账号' }}</label>
      <input id="admin-query" v-model="query" class="field-control" type="search" maxlength="100"
        :placeholder="section === 'audit' ? '操作者、操作类型或目标编号' : '用户名或账号编号'" />
      <button class="action-button action-button--primary" type="submit" :disabled="loading"><AppIcon name="search" /> 搜索</button>
    </form>
    <p v-if="notice" class="panel-notice" role="status">{{ notice }}</p>
    <LoadingState v-if="loading" text="正在读取管理数据…" />
    <ErrorState v-else-if="error" :message="error" @retry="retry" />
    <template v-else-if="overview">
      <dl class="admin-metrics">
        <div v-for="card in metrics" :key="card.key" class="bento-inset">
          <dt>{{ card.label }}</dt><dd>{{ overview[card.key].toLocaleString('zh-CN') }}</dd>
        </div>
      </dl>
      <p>更新于 {{ formatTime(overview.updated_at) }}</p>
    </template>
    <template v-else-if="loaded && section !== 'overview'">
      <EmptyState v-if="!rows.length" title="暂无记录" :desc="appliedQuery ? '可以更换搜索关键词。' : undefined" />
      <div v-else class="table-container" tabindex="0" role="region" :aria-label="sectionInfo[section].title + '列表'">
        <table>
          <thead><tr><th v-for="heading in columns[section]" :key="heading" scope="col">{{ heading }}</th>
            <th v-if="editable" scope="col">操作</th></tr></thead>
          <tbody>
            <tr v-for="row in rows" :key="row.id">
              <th scope="row">{{ row.cells[0] }}</th>
              <td v-for="(cell, index) in row.cells.slice(1)" :key="index">{{ cell }}</td>
              <td v-if="editable" class="row-actions">
                <button v-for="action in row.actions" :key="action.kind" type="button" class="action-button"
                  :aria-label="action.label + ' ' + row.cells[0]" @click="confirm(row, action)">{{ action.label }}</button>
                <span v-if="!row.actions?.length">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="history.length || nextCursor" class="admin-pagination" aria-label="分页">
        <button class="action-button" type="button" :disabled="!history.length || loading" @click="previousPage">上一页</button>
        <span>第 {{ history.length + 1 }} 页</span>
        <button class="action-button" type="button" :disabled="!nextCursor || loading" @click="nextPage">下一页</button>
      </div>
    </template>

    <Teleport to="body">
      <Transition name="dialog-layer">
        <div v-if="selected" class="admin-dialog-layer" @click.self="close">
          <section ref="dialog" class="admin-dialog bento-card dialog-layer-panel" role="dialog" aria-modal="true" aria-labelledby="admin-action-title">
            <h2 id="admin-action-title">{{ selected.action.label }} {{ selected.row.cells[0] }}</h2>
            <p>{{ actionEffects[selected.action.kind] }}</p>
            <form class="action-form" @submit.prevent="save">
              <div v-if="selected.action.kind === 'grant' || selected.action.kind === 'extend'" class="duration-field">
                <label for="admin-duration">有效期</label>
                <FieldSelect v-model="duration" input-id="admin-duration" label="有效期" :options="durationOptions" :disabled="saving" />
              </div>
              <div class="reason-field">
                <label for="admin-reason">操作原因</label>
                <textarea id="admin-reason" v-model.trim="reason" rows="3" required
                  aria-describedby="admin-reason-hint" :aria-invalid="hasReasonError || undefined" />
                <p id="admin-reason-hint" class="reason-hint" :class="{ 'panel-error': hasReasonError }">{{ reasonHint }}</p>
              </div>
              <p v-if="saveError" class="panel-error" role="alert">{{ saveError }}</p>
              <div class="admin-pagination">
                <button type="button" class="action-button" :disabled="saving" @click="close">取消</button>
                <button v-if="outdated" type="button" class="action-button action-button--primary" @click="refreshAfterConflict">刷新列表</button>
                <button v-else type="submit" class="action-button action-button--primary" :disabled="saving || !reasonValid">
                  {{ saving ? '提交中…' : '确认提交' }}
                </button>
              </div>
            </form>
          </section>
        </div>
      </Transition>
    </Teleport>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ApiError } from '@/api/client'
import {
  changeAdminMembership, getAdminOverview, listAdmin, setAdminUserStatus,
  type AdminList, type AdminOverview, type MembershipAction,
} from '@/api/endpoints/admin'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import { useFocusTrap } from '@/composables/useFocusTrap'

type Section = AdminList | 'overview'
type Action = { kind: 'active' | 'disabled' | MembershipAction; label: string }
type Row = { id: string; cells: string[]; version?: number; actions?: Action[] }
const props = defineProps<{ section: Section }>()
const sectionInfo = {
  overview: { title: '运营概览', description: '查看平台规模与最近 24 小时任务状态。' },
  users: { title: '账号管理', description: '查询账号，并启用或停用普通账号。' },
  memberships: { title: '专业版权益', description: '查看有效期，手动开通、续期或撤销普通账号权益。' },
  models: { title: '平台模型', description: '查看平台提供的模型能力和可用状态。' },
  audit: { title: '审计日志', description: '查看管理员操作、目标与请求编号。' },
}
const columns = {
  users: ['用户名', '账号编号', '角色', '状态', '创建时间'],
  memberships: ['用户名', '账号编号', '账号状态', '权益状态', '到期时间'],
  models: ['模型', '服务商', '能力', '状态'],
  audit: ['操作者', '操作', '目标编号', '结果', '时间', '请求编号'],
}
const metrics = [
  { key: 'accounts', label: '账号总数' }, { key: 'active_pro', label: '有效专业版' },
  { key: 'tasks_24h', label: '近 24 小时任务' }, { key: 'failed_tasks_24h', label: '近 24 小时失败任务' },
] as const
const memberLabels = { none: '未开通', active: '生效中', expired: '已到期', revoked: '已撤销' }
const modelLabels = { available: '可用', unavailable: '不可用', unknown: '待确认' }
const capabilities = { text: '文本', vision: '识图', image: '生图' }
const actionEffects = {
  active: '账号可重新登录，原有资料会恢复可访问。',
  disabled: '立即撤销该账号的登录会话，保留原有资料。',
  grant: '从提交成功时起计算专业版有效期。',
  extend: '在当前到期时间之后追加有效期。',
  revoke: '立即停止该账号使用专业版权益。',
}
const auditLabels: Record<string, string> = {
  'user.enable': '启用账号',
  'user.disable': '停用账号',
  'membership.grant': '开通专业版',
  'membership.extend': '续期专业版',
  'membership.revoke': '撤销专业版',
  'compliance_rule.create': '新建合规规则',
  'compliance_rule.update': '更新合规规则',
}
const timeFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Shanghai' })

const query = ref('')
const panelTitle = ref<HTMLElement>()
const appliedQuery = ref('')
const searching = ref(false)
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const notice = ref('')
const overview = ref<AdminOverview>()
const rows = ref<Row[]>([])
const cursor = ref<string | null>(null)
const nextCursor = ref<string | null>(null)
const history = ref<(string | null)[]>([])
let request: AbortController | undefined
let mutation: AbortController | undefined
let attemptedPage = { cursor: null as string | null, history: [] as (string | null)[] }
const searchable = computed(() => ['users', 'memberships', 'audit'].includes(props.section))
const editable = computed(() => props.section === 'users' || props.section === 'memberships')

function formatTime(value: string | null): string {
  const time = Date.parse(value ?? '')
  return Number.isFinite(time) ? timeFormat.format(time) : '—'
}

function message(cause: unknown, writing = false): string {
  const status = cause instanceof ApiError ? cause.status : 0
  if (status === 401) return '登录已失效，请重新登录。'
  if (status === 403) return '当前账号没有执行此操作的权限。'
  if (status === 404) return writing ? '目标记录或写入接口暂不可用，请刷新列表。' : '后台接口尚未接通，请稍后刷新。'
  if (status === 501) return '后台接口尚未接通，请稍后刷新。'
  if (status === 409) return '记录已变化或当前状态无法执行此操作，请刷新后再试。'
  if (status === 429) return '请求过于频繁，请稍后重试。'
  if (status === 400 || status === 422) {
    const field = (cause instanceof ApiError ? cause.details : null) as { field?: string } | null
    if (field?.field === 'duration_days') return '有效期请选择 30 天或 90 天。'
    if (field?.field === 'reason') return '请按提示填写操作原因。'
    if (field?.field === 'expected_version') return '列表版本不正确，请重新加载。'
    return '请检查输入内容后重试。'
  }
  return '后台服务暂时无法完成请求，请稍后重试。'
}

function page<T>(response: { items: T[]; next_cursor: string | null }, map: (item: T) => Row) {
  if (!Array.isArray(response?.items) || !(response.next_cursor === null || typeof response.next_cursor === 'string')) {
    throw new Error('Invalid admin page')
  }
  return { rows: response.items.map(map), next: response.next_cursor }
}

async function readRows(section: AdminList, target: string | null, signal: AbortSignal) {
  const q = appliedQuery.value
  switch (section) {
    case 'users':
      return page(await listAdmin(section, q, target, signal), (item) => ({
        id: item.id, version: item.version,
        cells: [item.username, item.id, item.role === 'admin' ? '管理员' : '普通账号',
          item.status === 'active' ? '启用' : '停用', formatTime(item.created_at)],
        actions: item.role !== 'user' ? [] : item.status === 'active'
          ? [{ kind: 'disabled', label: '停用' }] : [{ kind: 'active', label: '启用' }],
      }))
    case 'memberships':
      return page(await listAdmin(section, q, target, signal), (item) => ({
        id: item.user_id, version: item.version,
        cells: [item.username, item.user_id, item.account_status === 'active' ? '启用' : '停用',
          memberLabels[item.status], formatTime(item.expires_at)],
        actions: item.status === 'active'
          ? [...(item.account_status === 'active' ? [{ kind: 'extend' as const, label: '续期' }] : []), { kind: 'revoke', label: '撤销' }]
          : item.account_status === 'active' ? [{ kind: 'grant', label: '开通' }] : [],
      }))
    case 'models':
      return page(await listAdmin(section, '', target, signal), (item) => ({
        id: item.id, cells: [item.label, item.provider_label, capabilities[item.capability], modelLabels[item.status]],
      }))
    case 'audit':
      return page(await listAdmin(section, q, target, signal), (item) => ({
        id: item.id, cells: [item.actor, auditLabels[item.action] ?? item.action, item.target_id, item.outcome === 'success' ? '成功' : '已拒绝',
          formatTime(item.occurred_at), item.request_id],
      }))
  }
}

async function load(target: string | null = null, path = history.value): Promise<void> {
  request?.abort()
  const current = new AbortController()
  request = current
  attemptedPage = { cursor: target, history: path }
  loading.value = true
  error.value = ''
  try {
    if (props.section === 'overview') {
      const result = await getAdminOverview(current.signal)
      if (!metrics.every(({ key }) => Number.isSafeInteger(result?.[key]) && result[key] >= 0)) throw new Error('Invalid admin overview')
      if (!current.signal.aborted) overview.value = result
    } else {
      const result = await readRows(props.section, target, current.signal)
      if (current.signal.aborted) return
      rows.value = result.rows
      nextCursor.value = result.next
    }
    if (current.signal.aborted) return
    cursor.value = target
    history.value = path
    loaded.value = true
  } catch (cause) {
    if (!current.signal.aborted) error.value = message(cause)
  } finally {
    if (!current.signal.aborted) loading.value = false
  }
}

function retry(): void { void load(attemptedPage.cursor, attemptedPage.history) }

function search(): void {
  notice.value = ''
  searching.value = true
  appliedQuery.value = query.value.trim()
  cursor.value = null
  history.value = []
  void load()
}
function nextPage(): void { if (nextCursor.value) void load(nextCursor.value, [...history.value, cursor.value]) }
function previousPage(): void {
  if (history.value.length) void load(history.value[history.value.length - 1], history.value.slice(0, -1))
}

const selected = ref<{ row: Row; action: Action }>()
const dialog = ref<HTMLElement | null>(null)
const saving = ref(false)
const reason = ref('')
const minReasonLength = computed(() => props.section === 'memberships' ? 2 : 5)
const maxReasonLength = 300
const reasonLength = computed(() => Array.from(reason.value.trim()).length)
const reasonValid = computed(() => reasonLength.value >= minReasonLength.value && reasonLength.value <= maxReasonLength)
const hasReasonError = computed(() => reasonLength.value > 0 && !reasonValid.value)
const reasonHint = computed(() => {
  const length = reasonLength.value
  if (length > maxReasonLength) return `最多 ${maxReasonLength} 个字，请删去 ${length - maxReasonLength} 个字。`
  if (length > 0 && length < minReasonLength.value) return `至少填写 ${minReasonLength.value} 个字，还差 ${minReasonLength.value - length} 个字。`
  return `请填写 ${minReasonLength.value}–${maxReasonLength} 个字。`
})
const duration = ref(30)
const durationOptions = [30, 90].map((value) => ({ value, label: `${value} 天` }))
const saveError = ref('')
const outdated = ref(false)
useFocusTrap(dialog, computed(() => Boolean(selected.value)), close)

function confirm(row: Row, action: Action): void {
  reason.value = ''
  duration.value = 30
  saveError.value = ''
  outdated.value = false
  selected.value = { row, action }
}
function close(): void { if (!saving.value) selected.value = undefined }
async function refreshAfterConflict(): Promise<void> {
  close()
  await load(null, [])
  await nextTick()
  panelTitle.value?.focus({ preventScroll: true })
}

async function save(): Promise<void> {
  const item = selected.value
  if (!item || saving.value || outdated.value || !reasonValid.value) return
  const version = item.row.version
  if (version === undefined || !Number.isSafeInteger(version) || version < 0) {
    saveError.value = '列表版本不正确，请重新加载。'
    outdated.value = true
    return
  }
  const current = new AbortController()
  mutation = current
  saving.value = true
  saveError.value = ''
  const input = { reason: reason.value.trim(), expected_version: version }
  const action = item.action.kind
  try {
    if (action === 'active' || action === 'disabled') {
      const result = await setAdminUserStatus(item.row.id, { ...input, status: action }, current.signal)
      if (result?.user?.id !== item.row.id || result.user.status !== action) throw new Error('Invalid account update')
    } else {
      const result = await changeAdminMembership(item.row.id, {
        ...input, action, ...(action === 'revoke' ? {} : { duration_days: duration.value }),
      }, current.signal)
      if (result?.membership?.user_id !== item.row.id || result.membership.status !== (action === 'revoke' ? 'revoked' : 'active')) {
        throw new Error('Invalid membership update')
      }
    }
    if (current.signal.aborted) return
    selected.value = undefined
    notice.value = item.action.label + '操作已完成。'
    await load(null, [])
    await nextTick()
    panelTitle.value?.focus({ preventScroll: true })
  } catch (cause) {
    if (!current.signal.aborted) {
      saveError.value = message(cause, true)
      outdated.value = cause instanceof ApiError && [404, 409].includes(cause.status)
    }
  } finally {
    if (!current.signal.aborted) saving.value = false
  }
}

onMounted(() => { void load() })
onBeforeUnmount(() => { request?.abort(); mutation?.abort() })
</script>

<style scoped>
.admin-panel, .admin-dialog, .action-form { display: grid; gap: var(--sp-4); min-width: 0; padding: var(--bento-padding); }
.action-form { padding: 0; }
h2, p, dl, dd { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); }
p, dt { color: var(--c-ink-2); }
.panel-heading, .admin-pagination, .row-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.panel-heading { justify-content: space-between; align-items: start; }
.admin-search { display: grid; grid-template-columns: minmax(0, 22rem) auto; gap: var(--sp-2); justify-content: start; }
.admin-search label { grid-column: 1 / -1; }
.admin-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 11rem), 1fr)); gap: var(--sp-3); }
.admin-metrics div { padding: var(--sp-3); }
.admin-metrics dd { font-size: 26px; font-weight: 750; font-variant-numeric: tabular-nums; }
.table-container { overflow-x: auto; }
table { width: 100%; min-width: 32rem; border-collapse: collapse; text-align: start; }
th, td { padding: var(--sp-2) var(--sp-3); border-bottom: 1px solid var(--c-line); text-align: start; overflow-wrap: anywhere; }
thead { background: var(--c-selected); color: var(--c-ink); }
.panel-notice { color: var(--c-green); }
.panel-error { color: var(--c-red); }
.admin-dialog-layer { position: fixed; inset: 0; z-index: 60; display: grid; place-items: center; padding: var(--sp-4); background: #142f5e66; }
.admin-dialog { width: min(100%, 30rem); max-height: calc(100dvh - 32px); overflow-y: auto; }
.admin-dialog label, .duration-field, .reason-field { display: grid; gap: var(--sp-1); }
.reason-hint { font-size: 13px; }
.admin-dialog textarea { width: 100%; padding: var(--sp-2); }
.admin-dialog .admin-pagination { justify-content: flex-end; }
@media (prefers-reduced-motion: no-preference) { .admin-panel { animation: panel-arrival var(--motion-enter); } }
</style>
