<template>
  <section class="admin-panel bento-card" aria-labelledby="admin-panel-title">
    <header class="panel-heading">
      <div><h2 id="admin-panel-title" ref="panelTitle" tabindex="-1">{{ sectionInfo[section].title }}</h2><p>{{ sectionInfo[section].description }}</p></div>
      <button type="button" class="action-button" :disabled="loading" @click="refresh">
        <AppIcon name="refresh" /> 刷新
      </button>
    </header>
    <div v-if="section === 'memberships'" class="membership-summary">
      <span class="admin-mark"><AppIcon name="star" /></span>
      <div><strong>专业版</strong><p>为普通账号开通和续期，可选 30 天或 90 天。</p></div>
      <div><small>生效会员</small><strong :class="{ 'summary-number': !countsLoading && isAdminCount(counts?.active_pro) }">
        {{ countsLoading ? '正在读取' : isAdminCount(counts?.active_pro) ? counts.active_pro.toLocaleString('zh-CN') : '暂不可用' }}
      </strong></div>
    </div>
    <details v-if="section === 'memberships'" class="admin-catalog">
      <summary>查看已发布的套餐</summary>
      <Skeleton v-if="plansLoading" height="60px" />
      <ErrorState v-else-if="plansError" message="无法读取已发布的套餐。" @retry="loadPlans" />
      <div v-else-if="planCatalog?.plans.length" class="plan-grid">
        <article v-for="plan in planCatalog.plans" :key="plan.id" class="bento-inset">
          <header class="panel-heading"><h3>{{ plan.name }}</h3><strong v-if="plan.price_label">{{ plan.price_label }}</strong></header>
          <p>{{ plan.description }}</p>
          <ul><li v-for="feature in plan.features" :key="feature">{{ feature }}</li></ul>
        </article>
      </div>
      <p v-else>暂无已发布的套餐。</p>
    </details>
    <p v-if="section === 'users'" class="account-count">平台账号总数
      <strong>{{ countsLoading ? '正在读取' : isAdminCount(counts?.accounts) ? counts.accounts.toLocaleString('zh-CN') : '暂不可用' }}</strong>
    </p>
    <form v-if="section !== 'audit' && (loaded || searching)" class="admin-search" @submit.prevent="search">
      <label for="admin-query">{{ section === 'models' ? '搜索模型' : '搜索账号' }}</label>
      <input id="admin-query" v-model="query" class="field-control" type="search" maxlength="100"
        :placeholder="section === 'models' ? '模型名称或服务商' : '用户名或账号编号'" />
      <button class="action-button action-button--primary" type="submit" :disabled="loading" aria-label="搜索"><AppIcon name="search" /><span>搜索</span></button>
    </form>
    <div v-if="loaded && section !== 'audit'" class="local-filters">
      <template v-if="section === 'users'">
        <label><span>账号状态</span><select v-model="accountStatus" class="field-control" @change="load(null, [])">
          <option value="">全部</option><option value="active">启用</option><option value="disabled">停用</option>
        </select></label>
        <label><span>会员套餐</span><select v-model="accountPlan" class="field-control" @change="load(null, [])">
          <option value="">全部</option><option value="basic">基础版</option><option value="pro">专业版</option>
        </select></label>
      </template>
      <label v-else><span>{{ section === 'models' ? '模型能力' : '权益状态' }}</span>
        <select v-model="facet" class="field-control"><option value="">全部</option><option v-for="option in facetOptions" :key="option">{{ option }}</option></select>
      </label>
      <small v-if="section === 'memberships'">筛选当前页 · {{ visibleRows.length }} 条</small>
    </div>
    <form v-if="section === 'audit' && loaded" class="local-filters" @submit.prevent="search">
      <label><span>搜索操作记录</span><input v-model="query" class="field-control" type="search" maxlength="100"
        placeholder="操作者、动作或目标编号" /></label>
      <label><span>管理员</span><input v-model.trim="actor" class="field-control" placeholder="输入完整账号名" maxlength="100" /></label>
      <label><span>操作类型</span><select v-model="actionType" class="field-control"><option value="">全部</option>
        <option v-for="[key, label] in adminActionOptions" :key="key" :value="key">{{ label }}</option></select>
      </label>
      <label><span>起始日期</span><input v-model="since" class="field-control" type="date" /></label>
      <label><span>截止日期</span><input v-model="until" class="field-control" :min="since || undefined" type="date" /></label>
      <button type="submit" class="action-button action-button--primary" :disabled="loading"><AppIcon name="search" /> 搜索</button>
    </form>
    <p v-if="notice" class="panel-notice" role="status">{{ notice }}</p>
    <div v-if="loading" class="table-skeleton" role="status" aria-label="正在读取管理数据">
      <Skeleton height="32px" /><Skeleton :count="4" height="48px" />
    </div>
    <ErrorState v-else-if="error" :message="error" @retry="retry" />
    <template v-else-if="loaded">
      <EmptyState v-if="!visibleRows.length" title="未找到匹配的记录" :desc="facet || actor || actionType || since || until || accountStatus || accountPlan ? '可以调整筛选条件。' : appliedQuery ? '可以更换搜索关键词。' : '有记录后会显示在这里。'" />
      <div v-else class="table-container" tabindex="0" role="region" :aria-label="sectionInfo[section].title + '列表'">
        <table>
          <thead><tr><th v-for="heading in columns[section]" :key="heading" scope="col">{{ heading }}</th>
            <th scope="col">操作</th></tr></thead>
          <tbody>
            <tr v-for="row in visibleRows" :key="row.id">
              <th scope="row">{{ row.cells[0] }}</th>
              <td v-for="(cell, index) in row.cells.slice(1)" :key="index">
                <span v-if="index === 2" class="admin-badge" :data-tone="statusTone(cell)">{{ cell }}</span>
                <template v-else>
                  <span class="compact-label" aria-hidden="true">{{ columns[section][index + 1] }}</span>
                  <span>{{ cell }}</span>
                </template>
              </td>
              <td><div class="row-actions">
                <button type="button" class="action-button" :aria-label="'查看详情 ' + row.cells[0]" @click="inspected = row">详情</button>
                <button v-for="action in row.actions" :key="action.kind" type="button" class="action-button"
                  :aria-label="action.label + ' ' + row.cells[0]" @click="confirm(row, action)">{{ action.label }}</button>
              </div>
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
      <Transition name="dialog-layer">
        <div v-if="inspected" class="admin-dialog-layer" @click.self="inspected = undefined">
          <section ref="detailDialog" class="admin-dialog bento-card dialog-layer-panel" role="dialog" aria-modal="true" aria-labelledby="admin-detail-title">
            <header class="panel-heading"><h2 id="admin-detail-title">{{ sectionInfo[section].title }}详情</h2>
              <button type="button" class="action-button" aria-label="关闭详情" @click="inspected = undefined"><AppIcon name="close" /></button>
            </header>
            <dl class="details-list">
              <div v-for="(cell, index) in inspected.cells" :key="columns[section][index]"><dt>{{ columns[section][index] }}</dt><dd>{{ cell }}</dd></div>
            </dl>
            <RouterLink v-if="section === 'users' && inspected.cells[2] === '普通账号'" class="action-button"
              :to="{ name: 'AdminConsole', query: { section: 'memberships', q: inspected.id } }">查看该账号的专业版权益 <AppIcon name="arrow" /></RouterLink>
          </section>
        </div>
      </Transition>
    </Teleport>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ApiError } from '@/api/client'
import {
  changeAdminMembership, getAdminOverview, getAdminPlans, listAccountDirectory, listAdmin, listAuditRecords, setAdminUserStatus,
  type AdminList, type MembershipAction,
} from '@/api/endpoints/admin'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { adminActionLabel, adminActionOptions, adminTime as formatTime } from './adminDisplay'
import { isAdminCount } from './adminOverview'

type Action = { kind: 'active' | 'disabled' | MembershipAction; label: string }
type Row = { id: string; cells: string[]; version?: number; actions?: Action[] }
const props = defineProps<{ section: AdminList; initialQuery?: string }>()
const sectionInfo = {
  users: { title: '账号管理', description: '查询账号，并启用或停用普通账号。' },
  memberships: { title: '专业版权益', description: '查看有效期，手动开通、续期或撤销普通账号权益。' },
  models: { title: '平台模型', description: '查看部署配置中的服务商、模型能力与可用配置。' },
  audit: { title: '审计日志', description: '查看管理员操作、目标与请求编号。' },
}
const columns = {
  users: ['用户名', '账号编号', '角色', '状态', '会员套餐', '注册时间'],
  memberships: ['用户名', '账号编号', '账号状态', '权益状态', '到期时间'],
  models: ['模型', '服务商', '能力', '状态'],
  audit: ['操作者', '操作', '目标编号', '结果', '时间', '请求编号'],
}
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
const query = ref(props.initialQuery ?? '')
const panelTitle = ref<HTMLElement>()
const appliedQuery = ref(query.value.trim())
const searching = ref(false)
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const notice = ref('')
const rows = ref<Row[]>([])
const { data: counts, loading: countsLoading, load: loadCounts } = useDashboardResource(signal => getAdminOverview(signal))
const { data: planCatalog, loading: plansLoading, error: plansError, load: loadPlans } = useDashboardResource(signal => getAdminPlans(signal))
const cursor = ref<string | null>(null)
const nextCursor = ref<string | null>(null)
const history = ref<(string | null)[]>([])
let request: AbortController | undefined
let mutation: AbortController | undefined
let attemptedPage = { cursor: null as string | null, history: [] as (string | null)[] }
const facetColumn = computed(() => ({ users: 3, memberships: 3, models: 2, audit: 1 })[props.section])
const facet = ref('')
const accountStatus = ref('')
const accountPlan = ref('')
const actor = ref('')
const actionType = ref('')
const since = ref('')
const until = ref('')
const appliedAuditFilters = ref({ actor: '', action: '', from: '', to: '' })
const facetOptions = computed(() => [...new Set(rows.value.map(row => row.cells[facetColumn.value]))])
const visibleRows = computed(() => rows.value.filter(row => {
  if (facet.value && row.cells[facetColumn.value] !== facet.value) return false
  if (props.section === 'models' && appliedQuery.value) {
    return row.cells.slice(0, 2).some(cell => cell.toLowerCase().includes(appliedQuery.value.toLowerCase()))
  }
  return true
}))

function statusTone(label: string): string {
  if (['启用', '生效中', '可用', '成功'].includes(label)) return 'positive'
  return ['停用', '不可用', '已拒绝', '已撤销'].includes(label) ? 'warning' : 'neutral'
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
      return page(await listAccountDirectory(q, target, signal, accountStatus.value, accountPlan.value), (item) => ({
        id: item.id, version: item.version,
        cells: [item.username, item.id, item.role === 'admin' ? '管理员' : '普通账号',
          item.status === 'active' ? '启用' : '停用', item.plan === 'pro' ? '专业版' : item.plan === 'basic' ? '基础版' : '—',
          formatTime(item.created_at)],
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
      return page(await listAuditRecords(q, target, signal, appliedAuditFilters.value), (item) => ({
        id: item.id,
        cells: [item.actor, adminActionLabel(item.action), item.target_id, item.outcome === 'success' ? '成功' : item.outcome === 'rejected' ? '已拒绝' : '结果未知',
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
    const result = await readRows(props.section, target, current.signal)
    if (current.signal.aborted) return
    rows.value = result.rows
    nextCursor.value = result.next
    if (facet.value && !facetOptions.value.includes(facet.value)) facet.value = ''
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
  facet.value = ''
  if (props.section === 'audit') appliedAuditFilters.value = { actor: actor.value, action: actionType.value, from: since.value, to: until.value }
  if (props.section === 'models') return
  void load()
}
function nextPage(): void { if (nextCursor.value) void load(nextCursor.value, [...history.value, cursor.value]) }
function previousPage(): void {
  if (history.value.length) void load(history.value[history.value.length - 1], history.value.slice(0, -1))
}

const selected = ref<{ row: Row; action: Action }>()
const inspected = ref<Row>()
const detailDialog = ref<HTMLElement | null>(null)
useFocusTrap(detailDialog, computed(() => Boolean(inspected.value)), () => { inspected.value = undefined })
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
    if (props.section === 'memberships') void loadCounts()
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

function refresh(): void {
  void load(cursor.value)
  if (props.section === 'users' || props.section === 'memberships') void loadCounts()
  if (props.section === 'memberships') void loadPlans()
}
onMounted(refresh)
onBeforeUnmount(() => { request?.abort(); mutation?.abort() })
</script>

<style scoped>
.admin-panel { container-type: inline-size; }
.compact-label { display: none; }
.admin-panel, .admin-dialog, .action-form { display: grid; gap: var(--sp-4); min-width: 0; padding: var(--admin-panel-padding, 22px); }
.action-form { padding: 0; }
h2, p, dl, dd { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); }
p, dt { color: var(--c-ink-2); }
.panel-heading, .admin-pagination, .row-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.panel-heading { justify-content: space-between; align-items: start; }
.admin-search { display: grid; grid-template-columns: minmax(0, 22rem) auto; gap: var(--sp-2); justify-content: start; }
.admin-search label { grid-column: 1 / -1; }
.table-container { min-width: 0; overflow-x: auto; border: 1px solid var(--glacier-line); border-radius: 11px; }
table { width: 100%; min-width: 32rem; border-collapse: collapse; text-align: start; }
th, td { padding: 9px 13px; border-bottom: 1px solid var(--glacier-line); text-align: start; overflow-wrap: anywhere; }
tbody tr:last-child :is(th, td) { border-bottom: 0; }
tbody tr:hover { background: var(--glacier-page); }
thead { background: var(--glacier-page); color: var(--glacier-ink); font-size: 13px; }
.row-actions { flex-wrap: nowrap; }
.admin-panel .action-button, .admin-dialog .action-button { border-radius: 8px; }
.row-actions .action-button { min-height: 36px; padding-inline: 9px; white-space: nowrap; }
.local-filters { display: flex; flex-wrap: wrap; align-items: end; gap: 8px; }
.local-filters label { display: grid; min-width: 0; gap: 3px; font-size: 13px; }
.local-filters .field-control { min-width: 0; max-width: 100%; }
.local-filters small { color: var(--glacier-readable); padding-block: 8px; }
.table-skeleton, .details-list { display: grid; gap: 8px; }
.details-list div { display: grid; gap: 6px; grid-template-columns: minmax(5rem, .65fr) minmax(0, 1.35fr); padding: 8px 0; border-bottom: 1px solid var(--glacier-line); }
.details-list dd { overflow-wrap: anywhere; }
.admin-badge { display: inline-block; white-space: nowrap; padding: 2px 7px; border-radius: 5px; background: var(--glacier-wash); color: var(--glacier-ink); font-size: 12px; }
.admin-badge[data-tone=positive] { background: var(--c-green-bg); color: var(--c-green); }
.admin-badge[data-tone=warning] { background: var(--c-red-bg); color: var(--c-red); }
.membership-summary { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; padding: 12px; border: 1px solid var(--glacier-line); border-radius: 10px; background: var(--glacier-page); }
.membership-summary > div:last-child:not(:nth-child(2)) { margin-inline-start: auto; display: grid; }
.summary-number { font-size: 23px; }
.admin-mark { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 9px; background: var(--glacier-wash); color: var(--c-primary); }
.admin-catalog > summary { cursor: pointer; font-weight: 650; color: var(--c-primary); }
.admin-catalog[open] > :not(summary) { margin-top: 10px; }
.plan-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); gap: 10px; }
.plan-grid article { padding: 12px; }
.plan-grid h3 { margin: 0; }
.plan-grid ul { margin-bottom: 0; padding-inline-start: 17px; }
.panel-notice { color: var(--c-green); }
.panel-error { color: var(--c-red); }
.admin-dialog-layer { position: fixed; inset: 0; z-index: 60; display: grid; place-items: center; padding: var(--sp-4); background: #142f5e66; }
.admin-dialog { width: min(100%, 30rem); max-height: calc(100dvh - 32px); overflow-y: auto; --bento-surface: var(--glacier-card); color: var(--glacier-ink); }
.admin-dialog label, .duration-field, .reason-field { display: grid; gap: var(--sp-1); }
.reason-hint { font-size: 13px; }
.admin-dialog textarea { width: 100%; padding: var(--sp-2); border: 1px solid var(--c-input-line); border-radius: 8px; font: inherit; resize: vertical; }
.admin-dialog .admin-pagination { justify-content: flex-end; }
/* Keep the original table, headers and actions in a single DOM tree. At phone
   widths every field is labelled inline instead of hiding actions offscreen. */
@container (max-width: 660px) {
  .table-container { border: 0; border-radius: 0; overflow: visible; }
  .table-container table { display: block; min-width: 0; }
  thead, .admin-search label {
    position: absolute; width: 1px; height: 1px; margin: -1px; overflow: hidden;
    clip-path: inset(50%); white-space: nowrap;
  }
  tbody { display: grid; gap: 10px; }
  tbody tr {
    display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: baseline;
    gap: 6px 8px; padding: 11px; border: 1px solid var(--glacier-line); border-radius: 10px;
  }
  tbody :is(th, td) { min-width: 0; padding: 0; border: 0; }
  tbody th { grid-area: 1 / 1; }
  tbody td:nth-child(4) { grid-area: 1 / 2; }
  tbody td:not(:nth-child(4), :last-child) {
    grid-column: 1 / -1; display: grid; grid-template-columns: 4em minmax(0, 1fr);
    gap: 8px; font-size: 13px;
  }
  .compact-label { display: block; color: var(--glacier-readable); }
  tbody td:last-child { grid-column: 1 / -1; }
  .row-actions { justify-content: flex-end; flex-wrap: wrap; margin-top: 3px; }
  .row-actions .action-button { min-height: 40px; min-width: 54px; }
  .admin-panel > .panel-heading { display: grid; position: relative; }
  .admin-panel > .panel-heading h2 { padding-inline-end: 86px; min-height: 44px; display: flex; align-items: center; }
  .admin-panel > .panel-heading > .action-button { position: absolute; inset: 0 0 auto auto; }
  .admin-panel > .panel-heading p, .account-count { font-size: 13px; }
  .local-filters { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 9rem), 1fr)); }
  .local-filters .field-control { width: 100%; }
  div.local-filters { grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: center; }
  .membership-summary { display: grid; grid-template-columns: minmax(0, 1fr) auto; padding: 10px; gap: 8px; }
  .membership-summary p { font-size: 13px; }
  .membership-summary .admin-mark { display: none; }
  .membership-summary > div:last-child { text-align: end; }
}
@container (max-width: 360px) {
  .admin-search button span { display: none; }
  .admin-search button { padding: 0; min-width: 44px; }
}
@media (prefers-reduced-motion: no-preference) { .admin-panel { animation: panel-arrival var(--motion-enter); } }
</style>
