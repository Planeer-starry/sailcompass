<template>
  <details ref="disclosure" name="workspace-tools" class="workspace-search" @toggle="toggle" @keydown.esc.stop="close(true)">
    <summary ref="trigger" class="action-icon" aria-label="搜索产品、类目或功能"><AppIcon name="search" /><span>搜索产品、类目或功能</span></summary>
    <div v-if="open" class="search-panel">
      <label for="workspace-query">搜索产品、类目或功能</label>
      <input id="workspace-query" ref="field" v-model="query" type="search" maxlength="60" placeholder="例如 保温杯、合规、翻译" @keydown.enter.prevent="results?.querySelector('a')?.click()" />
      <p v-if="loading" role="status">正在搜索产品和类目…</p>
      <p v-else-if="error" role="status">产品和类目搜索暂不可用，可继续搜索功能。</p>
      <p v-else-if="query.trim() && !links.length" role="status">暂无匹配的结果。</p>
      <ul v-if="links.length" ref="results">
        <li v-for="item in links" :key="item.to + item.title">
          <RouterLink class="action-card" :to="item.to" @click="close()">
            <span><strong>{{ item.title }}</strong><small>{{ item.subtitle }}</small></span>
            <AppIcon name="arrow" />
          </RouterLink>
        </li>
      </ul>
    </div>
  </details>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { searchWorkspace, type SearchMatch } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import { reportEntries } from '@/data/dashboard'
import { skillsLink } from '@/components/layout/navLinks'

const shortcuts = [
  ...reportEntries,
  { label: '报告工作台', to: '/report', keywords: '新建报告 生成资料 表单' },
  { label: '小罗盘问答', to: '/ask', keywords: '智能 问答' },
  { label: '多语翻译', to: '/translate', keywords: '文档 OCR' },
  { label: '智能生图', to: '/image', keywords: '图片 生成' },
  { label: '选品策略', to: '/strategies', keywords: '选品 验证' },
  { label: '销量预测与选品', to: '/sales-forecast', keywords: '市场 趋势 上架 试卖 热卖 预测 选品' },
  { label: '草稿箱', to: '/drafts', keywords: '报告草稿 自动保存 继续编辑' },
  { label: '近期运营动态', to: '/activity', keywords: '通知 报告 活动' },
  { label: '专业版', to: '/plans', keywords: '套餐 升级' },
  { ...skillsLink, keywords: '设置 技能 清单 导入 Skill 提示词 指数评分' },
  { label: '设置', to: '/settings', keywords: '账号 模型 API' },
]
const query = ref('')
const disclosure = ref<HTMLDetailsElement>()
const trigger = ref<HTMLElement>()
const field = ref<HTMLInputElement>()
const results = ref<HTMLUListElement>()
const open = ref(false)
const remote = ref<SearchMatch[]>([])
const loading = ref(false)
const error = ref(false)

const links = computed(() => {
  const needle = query.value.trim().toLocaleLowerCase()
  const local = (needle ? shortcuts.filter((item) => (item.label + ' ' + item.keywords).toLocaleLowerCase().includes(needle)) : shortcuts.slice(0, 5))
    .map(({ to, label }) => ({ to, title: label, subtitle: '功能' }))
  const data = remote.value.flatMap((item) => {
    if (item.kind === 'product' && item.task_id) return [{ to: `/report/${encodeURIComponent(item.task_id)}`, title: item.title, subtitle: item.subtitle || '产品报告' }]
    if (item.kind === 'category' && item.category) return [{ to: `/report?category=${encodeURIComponent(item.category)}`, title: item.title, subtitle: '商品类目' }]
    return []
  })
  return [...local, ...data]
})

function toggle(event: Event): void {
  open.value = (event.currentTarget as HTMLDetailsElement).open
  if (open.value) void nextTick(() => field.value?.focus())
}

function close(refocus = false): void {
  if (disclosure.value) disclosure.value.open = false
  open.value = false
  if (refocus) trigger.value?.focus()
}

watch([open, query], ([visible, value], _, onCleanup) => {
  remote.value = []
  error.value = false
  loading.value = false
  const needle = value.trim()
  if (!visible || !needle) return
  const request = new AbortController()
  loading.value = true
  const timer = window.setTimeout(async () => {
    try {
      const result = await searchWorkspace(needle, request.signal)
      if (!request.signal.aborted) remote.value = Array.isArray(result?.results) ? result.results : []
    } catch {
      if (!request.signal.aborted) error.value = true
    } finally {
      if (!request.signal.aborted) loading.value = false
    }
  }, 250)
  onCleanup(() => { window.clearTimeout(timer); request.abort() })
})
</script>

<style scoped>
summary { display: flex; align-items: center; gap: var(--sp-2); min-height: var(--h-control); width: clamp(240px, 24vw, 360px); padding-inline: var(--sp-4); border: 1px solid #f7fbff; border-radius: 999px; background: linear-gradient(110deg, #dcecff, #f8fbff); color: var(--c-ink-2); cursor: pointer; white-space: nowrap; list-style: none; }
summary .app-icon { color: var(--c-primary); }
summary::-webkit-details-marker { display: none; }
.search-panel { position: absolute; top: calc(100% + 6px); inset-inline-start: clamp(10px, 3vw, 48px); width: min(480px, calc(100vw - 32px)); max-height: min(70vh, 420px); overflow: auto; display: grid; gap: var(--sp-2); padding: var(--sp-3); background: var(--c-card); border: 1px solid var(--c-line); border-radius: var(--r-card); box-shadow: var(--shadow-panel); }
label { font-weight: 650; }
details[open] .search-panel { transform-origin: top left; animation: panel-arrival var(--motion-enter); }
input { width: 100%; min-height: var(--h-control); padding: 0 var(--sp-2); border: 1px solid var(--c-input-line); border-radius: var(--r-control); font: inherit; }
ul { display: grid; gap: var(--sp-1); margin: 0; padding: 0; list-style: none; }
p { margin: 0; color: var(--c-ink-2); }
a { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-2); padding: var(--sp-2); min-height: var(--h-control); border: 1px solid var(--c-line); border-radius: var(--r-control); background-color: #f5faff; color: var(--c-ink); text-decoration: none; overflow-wrap: anywhere; }
a:is(:hover, :active), summary:is(:hover, :active) { border-color: var(--c-selected-line); }
a:is(:hover, :active) { background-color: var(--c-selected); }
a .app-icon { color: var(--c-primary); }
small { display: block; color: var(--c-ink-2); }
input:focus-visible, a:focus-visible, summary:focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 920px) { summary span { display: none; } summary { justify-content: center; width: var(--h-control); padding: 0; } }
</style>
