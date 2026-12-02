<template>
  <section class="draft-box">
    <header class="heading">
      <div>
        <h1><AppIcon name="draft" /> 草稿箱</h1>
        <p>{{ scope === 'guest' ? '访客草稿保存在当前浏览器。' : '继续编辑未完成的报告资料。草稿保存在当前浏览器。' }}</p>
      </div>
      <RouterLink class="button primary" to="/report"><AppIcon name="plus" /> 新建报告</RouterLink>
    </header>

    <p v-if="checking" class="panel" role="status">正在确认账号…</p>
    <template v-else>
      <p v-if="notice" class="panel" role="status">{{ notice }}</p>
      <p v-if="!items.length && !notice" class="panel empty">草稿箱还是空的。编辑报告资料时会自动保存。</p>
      <ul v-if="items.length" class="items">
        <li v-for="draft in items" :key="draft.id" class="panel row">
          <AppIcon class="item-icon" name="report" />
          <div class="summary">
            <h2>{{ draft.info.product.trim() || '未命名草稿' }}</h2>
            <p>{{ description(draft) }}</p>
            <time :datetime="new Date(draft.updatedAt).toISOString()">{{ dateFormat.format(draft.updatedAt) }}</time>
          </div>
          <div v-if="pendingDelete !== draft" class="actions">
            <RouterLink class="button" :to="{ name: 'Workbench', query: { draft: draft.id } }">继续编辑</RouterLink>
            <button class="button danger" type="button" @click="pendingDelete = draft">删除</button>
          </div>
          <div v-else class="actions">
            <span>删除这份草稿？</span>
            <button class="button" type="button" @click="pendingDelete = null">取消</button>
            <button class="button danger" type="button" @click="confirmDelete(draft)">确认删除</button>
          </div>
        </li>
      </ul>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import { useReportDraftScope } from '@/composables/useReportDraftScope'
import { draftPrefix, listReportDrafts, removeReportDraft, type ReportDraft } from '@/data/reportDrafts'

const { scope, checking } = useReportDraftScope()
const items = shallowRef<ReportDraft[]>([])
const pendingDelete = shallowRef<ReportDraft | null>(null)
const notice = ref('')
const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })

function description(draft: ReportDraft): string {
  const { market, platform, category, selling_points, params } = draft.info
  return [market, platform, category].filter(Boolean).join(' · ')
    || (selling_points.trim() || params.trim()).slice(0, 100) || '产品资料待完善'
}

function load(): void {
  pendingDelete.value = null
  notice.value = ''
  items.value = []
  if (!scope.value) return
  try {
    items.value = listReportDrafts(scope.value)
  } catch {
    notice.value = '浏览器暂时无法读取草稿。'
  }
}

function confirmDelete(draft: ReportDraft): void {
  if (!scope.value || pendingDelete.value !== draft) return
  try {
    const removed = removeReportDraft(scope.value, draft)
    load()
    if (!removed) notice.value = '这份草稿已在其他页面更新，请重新确认。'
  } catch {
    notice.value = '删除未完成，请重试。'
  }
}

function onStorage(event: StorageEvent): void {
  if (scope.value && (event.key === null || event.key.startsWith(draftPrefix(scope.value)))) load()
}

watch(scope, load, { immediate: true })
window.addEventListener('storage', onStorage)
onBeforeUnmount(() => window.removeEventListener('storage', onStorage))
</script>

<style scoped>
.draft-box, .items { display: grid; gap: var(--sp-4); width: 100%; max-width: 980px; }
.items { padding: 0; list-style: none; }
.heading, .row, .actions { display: flex; flex-wrap: wrap; align-items: center; gap: var(--sp-3); }
.heading { justify-content: space-between; padding: clamp(20px, 4vw, 32px); border-radius: var(--r-card); background: var(--surface-night); color: var(--c-card); }
h1, h2, p, ul { margin: 0; overflow-wrap: anywhere; }
h1 { font-size: var(--fs-title); line-height: var(--lh-title); }
h1 .app-icon { color: var(--c-brass); }
.heading p { margin-top: var(--sp-1); color: var(--c-night-muted); }
.panel { padding: var(--sp-4); border: 1px solid var(--c-line); border-radius: var(--r-card); background: var(--c-card); }
.empty { padding: var(--sp-8); text-align: center; color: var(--c-ink-2); }
.summary { flex: 1 1 230px; min-width: 0; }
.summary h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
.summary p, time { color: var(--c-ink-2); }
.item-icon { color: var(--c-primary); font-size: 24px; }
.button { display: inline-flex; align-items: center; gap: var(--sp-1); min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); font: inherit; font-weight: 650; text-decoration: none; cursor: pointer; }
.button:hover { background: var(--c-selected); }
.button:focus-visible { outline: 2px solid var(--c-primary); outline-offset: 2px; }
.primary { border-color: var(--c-brass); background: var(--c-brass); color: var(--c-rail); }
.primary:hover { background: var(--c-brass-hover); }
.primary:focus-visible { outline-color: var(--c-brass); }
.danger { color: var(--c-red); }
@media (max-width: 620px) { .actions { width: 100%; } }
</style>
