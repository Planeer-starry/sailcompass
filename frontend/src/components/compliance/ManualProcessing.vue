<template>
  <section class="manual-record" aria-label="人工处理记录">
    <header class="record-header">
      <div><h3>人工处理记录</h3><p class="context">记录人员、处理结论和历次修改。</p></div>
      <span v-if="loaded" class="state" :data-state="current?.status || '待处理'">{{ current?.status || '待处理' }}</span>
    </header>
    <p v-if="loading" class="context" role="status">正在读取人工处理记录…</p>
    <div v-if="loadError" class="message" role="alert">{{ loadError }} <button class="action-button" type="button" @click="load">重试</button></div>
    <template v-if="loaded">
      <dl class="record-fields">
        <div><dt>处理人</dt><dd>{{ current?.handler_name || '未分配' }}</dd></div>
        <div><dt>处理时间</dt><dd>{{ current ? formatted(current.processing_time) : '未处理' }}</dd></div>
        <div v-if="current"><dt>处理结论</dt><dd>{{ current.conclusion || '未填写' }}</dd></div>
        <div v-if="current"><dt>处理说明</dt><dd>{{ current.notes || '未填写' }}</dd></div>
      </dl>
      <div class="record-actions">
        <button v-if="current" type="button" class="action-button" @click="open('detail')">查看详情</button>
        <button v-if="loaded.can_edit" type="button" class="action-button action-button--primary" :disabled="disabled" @click="open('edit')">
          {{ current ? '编辑记录' : '填写处理记录' }}
        </button>
        <button v-if="current" type="button" class="action-button" @click="open('history')">查看历史记录</button>
        <span v-if="!session.user" class="context">登录后可管理自己报告中的处理记录。</span>
      </div>
      <p v-if="notice" class="saved" role="status">{{ notice }}</p>
    </template>

    <Teleport to="body">
      <dialog ref="dialog" class="processing-dialog" :aria-label="dialogTitle" @cancel.prevent="close">
        <header class="record-header dialog-head">
          <div><h2>{{ dialogTitle }}</h2><p class="context">{{ rowName }}</p></div>
          <button type="button" class="action-button close-button" aria-label="关闭人工处理记录" :disabled="saving" @click="close"><AppIcon name="close" /></button>
        </header>
        <form v-if="mode === 'edit' && loaded" class="processing-form" @submit.prevent="save">
          <div class="dialog-body">
            <div class="form-grid">
              <label>处理人 <input v-model.trim="draft.handler_name" required maxlength="100" class="field-control" :readonly="Boolean(draft.handler_id && loaded.can_assign) || assignedByAdmin" /></label>
              <label>处理时间（北京时间） <input v-model="draft.time" type="datetime-local" required class="field-control" :readonly="!loaded.can_backdate" /></label>
            </div>
            <div v-if="loaded.can_assign" class="assign-control">
              <label>查找处理人账号 <input v-model.trim="userSearch" type="search" class="field-control" maxlength="80" placeholder="输入账号名" @input="lookup" @focus="lookup" /></label>
              <label>分配处理人 <select class="field-control" :value="draft.handler_id || ''" @change="assign(($event.target as HTMLSelectElement).value)">
                <option value="">手动填写姓名</option>
                <option v-if="draft.handler_id && !users.some(user => user.id === draft.handler_id)" :value="draft.handler_id">{{ draft.handler_name }}</option>
                <option v-for="user in users" :key="user.id" :value="user.id">{{ user.username }}</option>
              </select></label>
              <small v-if="userError" role="status">{{ userError }}</small>
            </div>
            <p class="context">{{ loaded.can_backdate ? '可补录历史处理时间。' : '处理时间来自服务器。' }}每次保存会额外记录提交时间和操作账号。</p>
            <label>处理状态 <select v-model="draft.status" required class="field-control">
              <option value="" disabled>请选择本次处理状态</option><option v-for="status in statuses" :key="status">{{ status }}</option>
            </select></label>
            <label>处理结论 <textarea v-model.trim="draft.conclusion" class="field-control" rows="2" maxlength="2000"
              :required="draft.status === '已处理' || draft.status === '需进一步复核'" placeholder="请填写本次人工处理的结论……" /></label>
            <label>处理说明 <textarea v-model.trim="draft.notes" class="field-control" rows="4" maxlength="8000" placeholder="补充处理过程、核验依据及其他说明……" /></label>
            <label v-if="revision">修改说明 <textarea v-model.trim="draft.change_reason" class="field-control" rows="2" required maxlength="500" placeholder="说明本次修改的原因……" /></label>
            <p v-if="dialogError" class="message" role="alert">{{ dialogError }}</p>
            <button v-if="conflict" type="button" class="action-button" @click="prepare">放弃本次修改并载入最新版本</button>
          </div>
          <footer class="dialog-actions"><button type="button" class="action-button" :disabled="saving" @click="close">取消</button>
            <button type="submit" class="action-button action-button--primary" :disabled="saving || conflict || preparing">{{ saving ? '正在保存…' : '保存处理记录' }}</button></footer>
        </form>
        <div v-else class="dialog-body">
          <p v-if="dialogError" class="message" role="alert">{{ dialogError }}</p>
          <dl v-if="mode === 'detail' && current" class="record-fields">
            <div><dt>处理状态</dt><dd>{{ current.status }}</dd></div><div><dt>处理人</dt><dd>{{ current.handler_name }}</dd></div>
            <div><dt>处理时间</dt><dd>{{ formatted(current.processing_time) }}</dd></div>
            <div><dt>提交时间</dt><dd>{{ formatted(current.submitted_at, true) }}</dd></div>
            <div><dt>操作人</dt><dd>{{ current.operator_name }}</dd></div><div><dt>版本</dt><dd>第 {{ current.revision }} 版</dd></div>
            <div class="wide"><dt>处理结论</dt><dd>{{ current.conclusion || '未填写' }}</dd></div>
            <div class="wide"><dt>处理说明</dt><dd>{{ current.notes || '未填写' }}</dd></div>
          </dl>
          <template v-if="mode === 'history'">
            <p v-if="readingHistory" role="status" class="context">正在读取历史版本…</p>
            <ol v-if="versions.length" class="timeline">
              <li v-for="version in versions" :key="version.revision">
                <div class="record-header"><strong>第 {{ version.revision }} 版 · {{ version.operator_name }}</strong><span>{{ formatted(version.submitted_at, true) }}</span></div>
                <p>{{ version.previous_status }} → <strong>{{ version.status }}</strong> · 处理人 {{ version.handler_name }}</p>
                <p v-if="version.conclusion">结论 · {{ version.conclusion }}</p>
                <p v-if="version.notes">处理说明 · {{ version.notes }}</p>
                <p v-if="version.change_reason">修改说明 · {{ version.change_reason }}</p>
              </li>
            </ol>
            <button v-if="nextBefore || dialogError" class="action-button" type="button" :disabled="readingHistory" @click="loadHistory(nextBefore)">{{ dialogError ? '重试' : '加载更早的版本' }}</button>
          </template>
        </div>
      </dialog>
    </Teleport>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError, newRequestId } from '@/api/client'
import { listAdmin } from '@/api/endpoints/admin'
import { getProcessing, processingHistory, putProcessing, type ProcessingRecord, type ProcessingStatus, type ProcessingVersion } from '@/api/endpoints/manualProcessing'
import AppIcon from '@/components/common/AppIcon.vue'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ taskId: string; rowKey: string; rowName: string; disabled?: boolean }>()
const emit = defineEmits<{ saved: [version: ProcessingVersion] }>()
const session = useSessionStore()
const statuses: ProcessingStatus[] = ['待处理', '处理中', '已处理', '需进一步复核']
const loaded = shallowRef<ProcessingRecord>()
const current = computed(() => loaded.value?.current)
const loading = ref(false)
const loadError = ref('')
const notice = ref('')
const dialog = ref<HTMLDialogElement>()
const mode = ref<'detail' | 'edit' | 'history'>('detail')
const dialogTitle = computed(() => mode.value === 'history' ? '人工处理历史' : mode.value === 'detail' ? '处理记录详情' : current.value ? '编辑人工处理记录' : '填写处理记录')
const draft = reactive({ handler_id: null as string | null, handler_name: '', time: '', status: '' as '' | ProcessingStatus, conclusion: '', notes: '', change_reason: '' })
const revision = ref(0)
const initialTime = ref('')
const preparing = ref(false)
const saving = ref(false)
const conflict = ref(false)
const dialogError = ref('')
const versions = shallowRef<ProcessingVersion[]>([])
const nextBefore = ref<number | null>(null)
const readingHistory = ref(false)
const userSearch = ref('')
const users = shallowRef<{ id: string; username: string }[]>([])
const userError = ref('')
const assignedByAdmin = computed(() => Boolean(current.value?.handler_id && current.value.handler_id !== session.user?.id && !loaded.value?.can_assign))
let reader: AbortController | undefined
let modalRequest: AbortController | undefined
let userRequest: AbortController | undefined
let userTimer: ReturnType<typeof setTimeout> | undefined
let attempt: { signature: string; id: string } | undefined

const dates = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'medium' })
function formatted(value: string, seconds = false) { return seconds ? dates.format(new Date(value)) : dates.format(new Date(value)).slice(0, 16) }
const errorMessage = (cause: unknown) => cause instanceof Error ? cause.message : '处理记录暂时不可用，请重试。'

async function load() {
  reader?.abort()
  const request = reader = new AbortController()
  loading.value = true
  loadError.value = ''
  try {
    const result = await getProcessing(props.taskId, props.rowKey, request.signal)
    if (!request.signal.aborted) loaded.value = result
  } catch (cause) { if (!request.signal.aborted) loadError.value = errorMessage(cause) }
  finally { if (reader === request) loading.value = false }
}

watch(() => [props.taskId, props.rowKey, session.user?.id], () => {
  saving.value = false
  close()
  loaded.value = undefined
  notice.value = ''
  void load()
}, { immediate: true })
onBeforeUnmount(() => { reader?.abort(); saving.value = false; close() })

function close() {
  if (saving.value) return
  dialog.value?.close()
  modalRequest?.abort()
  userRequest?.abort()
  clearTimeout(userTimer)
}

function open(view: typeof mode.value) {
  mode.value = view
  dialogError.value = ''
  if (view === 'edit') void prepare()
  if (view === 'history') { versions.value = []; nextBefore.value = null; void loadHistory(null) }
  dialog.value?.showModal()
}

async function prepare() {
  modalRequest?.abort()
  const request = modalRequest = new AbortController()
  preparing.value = true
  dialogError.value = ''
  try {
    const result = await getProcessing(props.taskId, props.rowKey, request.signal)
    if (request.signal.aborted) return
    loaded.value = result
    if (!result.can_edit) throw new Error('当前风险项已归档，或账号无权编辑。')
    const record = result.current
    revision.value = record?.revision ?? 0
    initialTime.value = formatted(record?.processing_time ?? result.server_time).replace(' ', 'T')
    Object.assign(draft, { handler_id: record ? record.handler_id : session.user?.id ?? null,
      handler_name: record?.handler_name ?? session.user?.username ?? '', time: initialTime.value,
      status: record?.status ?? '', conclusion: record?.conclusion ?? '', notes: record?.notes ?? '', change_reason: '' })
    attempt = undefined
    conflict.value = false
  } catch (cause) {
    if (!request.signal.aborted) { conflict.value = true; dialogError.value = errorMessage(cause) }
  } finally { if (modalRequest === request) preparing.value = false }
}

async function loadHistory(before: number | null) {
  modalRequest?.abort()
  const request = modalRequest = new AbortController()
  readingHistory.value = true
  dialogError.value = ''
  try {
    const page = await processingHistory(props.taskId, props.rowKey, before, request.signal)
    if (request.signal.aborted) return
    versions.value = before ? [...versions.value, ...page.versions] : page.versions
    nextBefore.value = page.next_before
  } catch (cause) { if (!request.signal.aborted) dialogError.value = errorMessage(cause) }
  finally { if (modalRequest === request) readingHistory.value = false }
}

function lookup() {
  userRequest?.abort()
  clearTimeout(userTimer)
  userTimer = setTimeout(async () => {
    const request = userRequest = new AbortController()
    userError.value = ''
    try {
      const page = await listAdmin('users', userSearch.value, null, request.signal)
      if (!request.signal.aborted) users.value = page.items.filter(user => user.status === 'active')
    } catch (cause) { if (!request.signal.aborted) userError.value = errorMessage(cause) }
  }, 220)
}

function assign(id: string) {
  draft.handler_id = id || null
  const user = users.value.find(entry => entry.id === id)
  if (user) draft.handler_name = user.username
}

async function save() {
  if (!loaded.value?.can_edit || !draft.status || saving.value || preparing.value || conflict.value) return
  const payload = { expected_revision: revision.value,
    handler_id: assignedByAdmin.value || loaded.value.can_assign ? draft.handler_id : null,
    handler_name: draft.handler_name, status: draft.status, conclusion: draft.conclusion, notes: draft.notes,
    change_reason: draft.change_reason, processing_time: loaded.value.can_backdate && draft.time !== initialTime.value ? draft.time + ':00+08:00' : null }
  const signature = JSON.stringify(payload)
  if (attempt?.signature !== signature) attempt = { signature, id: newRequestId() }
  const request = modalRequest = new AbortController()
  saving.value = true
  dialogError.value = ''
  try {
    const result = await putProcessing(props.taskId, props.rowKey, { ...payload, operation_id: attempt.id }, request.signal)
    if (request.signal.aborted) return
    loaded.value = result
    if (result.current) emit('saved', result.current)
    notice.value = '人工处理记录已保存。'
    dialog.value?.close()
  } catch (cause) {
    if (request.signal.aborted) return
    dialogError.value = errorMessage(cause)
    conflict.value = cause instanceof ApiError && cause.status === 409
  } finally { if (modalRequest === request) saving.value = false }
}
</script>

<style scoped>
.manual-record { min-width: 0; display: grid; gap: 12px; padding: clamp(12px,2vw,18px); background: var(--c-card); border: 1px solid var(--c-line); border-radius: var(--r-card); }
.record-header, .record-actions, .dialog-actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.record-header { justify-content: space-between; }
h2, h3, p, dl, dd { margin: 0; }
h3 { font-size: 16px; }
.context, dt, .timeline span, small { color: var(--c-ink-2); font-size: 13px; }
.state { border-radius: 999px; padding: 4px 10px; font-weight: 650; }
.state[data-state="待处理"] { color: var(--c-yellow); background: var(--c-yellow-bg); }
.state[data-state="处理中"] { color: var(--c-primary); background: var(--c-selected); }
.state[data-state="已处理"], .saved { color: var(--c-green); background: var(--c-green-bg); }
.state[data-state="需进一步复核"], .message { color: var(--c-red); background: var(--c-red-bg); }
.saved, .message { padding: 7px 10px; border-radius: var(--r-control); }
.record-fields, .form-grid, .assign-control { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 8px 14px; }
.record-fields dd, .timeline p { white-space: pre-wrap; overflow-wrap: anywhere; }
.wide { grid-column: 1 / -1; }
.processing-dialog { width: min(650px, calc(100vw - 30px)); max-height: calc(100dvh - 30px); padding: 0; color: var(--c-ink); background: var(--c-card); border: 1px solid var(--c-line); border-radius: 18px; box-shadow: 0 28px 70px #17364a38; }
.processing-dialog[open] { animation: manual-enter .22s cubic-bezier(.2,.85,.3,1); }
.processing-dialog::backdrop { background: #17364a72; }
.dialog-head { background: var(--c-selected); padding: 16px 20px; }
.dialog-head h2 { font-size: 19px; }
.dialog-body { display: grid; gap: 12px; padding: 16px 20px; }
label { min-width: 0; display: grid; gap: 4px; font-weight: 650; }
.field-control { min-width: 0; width: 100%; }
.dialog-actions { position: sticky; bottom: 0; justify-content: flex-end; padding: 10px 20px; background: var(--c-card); border-top: 1px solid var(--c-line); }
.timeline { list-style: none; margin: 0; padding-inline-start: 13px; border-inline-start: 2px solid var(--c-selected-line); display: grid; gap: 12px; }
.timeline li { padding: 9px 10px; border-radius: var(--r-control); background: var(--c-selected); }
.timeline li > p { margin-top: 4px; }
@keyframes manual-enter { from { opacity: 0; transform: translateY(8px) scale(.985); } }
@media(max-width: 510px) { .form-grid, .assign-control, .record-fields { grid-template-columns: minmax(0,1fr); } }
@media(prefers-reduced-motion: reduce) { .processing-dialog[open] { animation: none; } }
</style>
