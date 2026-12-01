<template>
  <section class="revision-history">
    <header class="rh-head">
      <h2 class="rh-title">版本历史</h2>
      <span v-if="state" class="rh-count">{{ state.history.length }} / {{ state.limit }} 版</span>
    </header>

    <p v-if="loading" class="rh-hint" role="status" aria-live="polite">正在载入版本…</p>
    <p v-else-if="localError" class="rh-error" role="alert">{{ localError }}</p>
    <p v-else-if="!rows.length" class="rh-hint">暂无历史版本。</p>

    <ol v-else class="rh-list">
      <li
        v-for="row in rows"
        :key="`${row.version}-${row.isCurrent}`"
        class="rh-item"
        :class="{ 'rh-item--preview': previewVersion === row.version }"
      >
        <div class="rh-meta">
          <span class="rh-version">第 {{ row.version }} 版</span>
          <span v-if="row.isCurrent" class="rh-current">当前</span>
          <span v-if="previewVersion === row.version" class="rh-preview">预览中</span>
          <span class="rh-time">{{ formatTime(row.time) }}</span>
        </div>
        <p class="rh-instruction">{{ row.isCurrent ? '当前版本' : row.instruction || '初始生成' }}</p>
        <div class="rh-actions">
          <button
            v-if="!row.isCurrent"
            type="button"
            class="rh-btn"
            @click="preview(row)"
          >
            预览
          </button>
          <button
            v-if="!row.isCurrent"
            type="button"
            class="rh-btn"
            @click="restore(row)"
          >
            回退
          </button>
          <button type="button" class="rh-btn" @click="emit('export-version', row.content)">
            导出本版
          </button>
          <button
            v-if="!row.isCurrent"
            type="button"
            class="rh-btn rh-btn--danger"
            @click="askDelete(row.version)"
          >
            删除
          </button>
        </div>
      </li>
    </ol>

    <p v-if="limitReached" class="rh-limit" role="status">
      已达 {{ state?.limit }} 版上限，请先删除历史
    </p>

    <div v-if="deleteVersion !== null" class="rh-modal-backdrop" @click.self="cancelDelete">
      <div ref="rhModalEl" class="rh-modal" role="dialog" aria-modal="true" aria-labelledby="rh-modal-title">
        <h3 id="rh-modal-title" class="rh-modal-title">删除版本</h3>
        <p class="rh-modal-text">确认删除第 {{ deleteVersion }} 版？删除后不可恢复。</p>
        <div class="rh-modal-actions">
          <button type="button" class="rh-btn" @click="cancelDelete">取消</button>
          <button
            type="button"
            class="rh-btn rh-btn--danger"
            :disabled="deleting"
            @click="confirmDelete"
          >
            {{ deleting ? '删除中…' : '确认删除' }}
          </button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { TaskSection } from '@/api/endpoints/tasks'
import type { RevisionSection } from '@/api/endpoints/sections'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { useTaskStore } from '@/stores/task'

const props = defineProps<{ taskId: string; section: TaskSection }>()
const emit = defineEmits<{ (e: 'export-version', content: string): void }>()

interface RevisionRow {
  version: number
  content: string
  instruction: string
  time: number
  isCurrent: boolean
}

const store = useTaskStore()

const loading = ref(false)
const deleting = ref(false)
const deleteVersion = ref<number | null>(null)
const localError = ref('')
const rhModalEl = ref<HTMLElement | null>(null)

useFocusTrap(rhModalEl, computed(() => deleteVersion.value !== null), cancelDelete)

const revSection = computed(() => props.section as RevisionSection)
const state = computed(() => store.revisions[props.section])
const previewVersion = computed(() => {
  const preview = store.previewVersion
  return preview && preview.section === props.section ? preview.version : null
})

/** 当前版视为首项，历史按 time 倒序（后端 history 为升序）。 */
const rows = computed<RevisionRow[]>(() => {
  const revision = state.value
  if (!revision) return []
  const list: RevisionRow[] = [
    {
      version: revision.current_version,
      content: revision.current,
      instruction: '',
      time: revision.current_time,
      isCurrent: true,
    },
  ]
  const history = [...revision.history].sort((a, b) => b.time - a.time)
  for (const item of history) {
    if (item.version === revision.current_version) continue
    list.push({ ...item, isCurrent: false })
  }
  return list
})

const limitReached = computed(() => {
  const revision = state.value
  return revision ? revision.history.length >= revision.limit : false
})

function formatTime(time: number): string {
  if (!time) return ''
  // 后端时间戳兼容秒/毫秒两种口径。
  const date = new Date(time > 1e12 ? time : time * 1000)
  if (Number.isNaN(date.getTime())) return ''
  const month = date.getMonth() + 1
  const day = String(date.getDate()).padStart(2, '0')
  const hour = String(date.getHours()).padStart(2, '0')
  const minute = String(date.getMinutes()).padStart(2, '0')
  return `${month}-${day} ${hour}:${minute}`
}

async function load(): Promise<void> {
  loading.value = true
  localError.value = ''
  const result = await store.loadRevisions(revSection.value)
  if (result === null) localError.value = store.error || '版本历史载入失败。'
  loading.value = false
}

watch(
  () => [props.taskId, props.section],
  () => {
    void load()
  },
  { immediate: true },
)

function preview(row: RevisionRow): void {
  store.setPreview(revSection.value, row.version, row.content)
}

async function restore(row: RevisionRow): Promise<void> {
  localError.value = ''
  const ok = await store.restoreVersion(revSection.value, row.version)
  if (!ok) localError.value = store.error || '回退失败，请重试。'
}

function askDelete(version: number): void {
  deleteVersion.value = version
}

function cancelDelete(): void {
  deleteVersion.value = null
}

async function confirmDelete(): Promise<void> {
  if (deleteVersion.value === null) return
  const version = deleteVersion.value
  deleting.value = true
  localError.value = ''
  const ok = await store.deleteRevisions(revSection.value, [version])
  deleting.value = false
  if (!ok) {
    localError.value = store.error || '删除失败，请重试。'
    return
  }
  if (previewVersion.value === version) store.clearPreview()
  deleteVersion.value = null
}
</script>

<style scoped>
.revision-history {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-3) var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.rh-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.rh-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.rh-count {
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.rh-hint {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.rh-error {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.rh-list {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.rh-item {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
}

.rh-item--preview {
  border-color: var(--c-primary);
  background: var(--c-selected);
}

.rh-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.rh-version {
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.rh-current,
.rh-preview {
  padding: 0 var(--sp-2);
  border-radius: var(--r-control);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.rh-current {
  background: var(--c-green-bg);
  color: var(--c-green);
}

.rh-preview {
  background: var(--c-selected);
  color: var(--c-primary);
}

.rh-time {
  margin-left: auto;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.rh-instruction {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.rh-actions,
.rh-modal-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.rh-actions {
  justify-content: flex-end;
}

.rh-btn {
  min-height: var(--h-control);
  padding: 0 var(--sp-3);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-size: var(--fs-body);
  cursor: pointer;
}

.rh-btn:hover {
  background: var(--c-selected);
}

.rh-btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.rh-btn:disabled {
  border-color: var(--c-disabled);
  background: var(--c-disabled);
  color: var(--c-ink-2);
  cursor: not-allowed;
}

.rh-btn--danger {
  border-color: var(--c-red);
  color: var(--c-red);
}

.rh-btn--danger:hover {
  background: var(--c-red-bg);
}

.rh-limit {
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--c-yellow-bg);
  color: var(--c-yellow);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.rh-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--sp-4);
  background: rgba(16, 34, 56, 0.45);
}

.rh-modal {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  width: min(360px, 100%);
  padding: var(--sp-4);
  background: var(--c-card);
  border-radius: var(--r-card);
}

.rh-modal-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.rh-modal-text {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.rh-modal-actions {
  justify-content: flex-end;
}
</style>