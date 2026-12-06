<template>
  <section class="skills-page">
    <header class="workspace-header">
      <div class="workspace-intro">
        <span class="workspace-emblem"><AppIcon name="book" /></span>
        <div class="workspace-heading">
          <h1>项目 Skill</h1>
          <p>查看项目内置 Skill 的来源和用途，或导入自己的 Skill。</p>
        </div>
      </div>
      <div class="skills-actions">
        <RouterLink class="action-button" :to="{ name: 'Settings' }"><AppIcon name="settings" /> 返回设置</RouterLink>
        <RouterLink class="action-button" :to="{ name: 'ComplianceWatch' }"><AppIcon name="shield" /> 合规变化 Agent</RouterLink>
        <button type="button" class="action-button action-button--primary" :aria-expanded="showImport"
          aria-controls="skill-import-panel" @click="toggleImport">
          <AppIcon :name="showImport ? 'close' : 'upload'" /> {{ showImport ? '收起导入' : '导入 Skill' }}
        </button>
      </div>
    </header>

    <div id="skill-import-panel" :hidden="!showImport">
      <SkillImport v-if="showImport" :key="session.user?.id ?? 'guest'" :owner="session.user?.id" />
    </div>

    <LoadingState v-if="loading" text="正在读取 Skill 清单…" />
    <ErrorState v-else-if="error" message="暂时无法读取 Skill 清单。" @retry="load" />
    <EmptyState v-else-if="catalog && !catalog.skills.length" title="暂无可展示的 Skill"
      desc="服务端发布清单后会自动显示。">
      <button class="action-button" type="button" @click="load"><AppIcon name="refresh" /> 重新加载</button>
    </EmptyState>

    <template v-else-if="catalog">
      <div class="catalog-controls bento-card">
        <div class="category-filters" role="group" aria-label="按功能筛选 Skill">
          <button v-for="filter in filters" :key="filter.id" class="action-button nav-underlined"
            type="button" :aria-pressed="scope === filter.id" @click="setScope(filter.id)">
            <span class="nav-underline">{{ filter.label }}</span>
          </button>
        </div>
        <label class="catalog-search field-control">
          <AppIcon name="search" />
          <span class="visually-hidden">搜索 Skill</span>
          <input v-model="query" type="search" data-field-part placeholder="搜索名称、来源或功能" />
        </label>
      </div>

      <div class="catalog-meta">
        <p class="catalog-count" role="status">显示 {{ visible.length }} / {{ catalog.total }} 个 Skill</p>
        <span v-if="updatedAt" class="catalog-date">清单更新于 {{ updatedAt }}</span>
        <button v-if="session.isAdmin" type="button" class="action-button" @click="load"><AppIcon name="refresh" /> 刷新清单</button>
        <span v-if="session.isAdmin && catalog.can_manage === undefined" class="muted">Skill 状态管理服务尚未接入。</span>
      </div>
      <EmptyState v-if="!visible.length" title="未找到匹配的 Skill" desc="可以更换关键词或筛选条件。">
        <button class="action-button" type="button" @click="clearFilters">清除筛选</button>
      </EmptyState>
      <div v-else class="skill-grid">
        <article v-for="skill in visible" :key="skill.name" class="skill-card bento-card">
          <header class="skill-heading">
            <span class="skill-icon"><AppIcon :name="skill.icon" /></span>
            <div>
              <h2>{{ skill.name }}</h2>
              <p class="muted">{{ skill.source }}</p>
            </div>
          </header>
          <p class="description">{{ skill.description }}</p>
          <SkillStatusControl v-if="skill.lifecycle" :key="skill.lifecycle.id" :skill="skill.lifecycle"
            :name="skill.name" scope="project" :can-manage="catalog.can_manage" @updated="updateLifecycle" />
          <div v-if="skill.used_in.length" class="skill-usage">
            <ul class="features" aria-label="应用场景">
              <li v-for="item in skill.used_in" :key="item.feature + item.prompt + item.endpoint">{{ item.feature }}</li>
            </ul>
            <details class="bento-inset skill-details">
              <summary>查看应用详情</summary>
              <ul class="connections">
                <li v-for="item in skill.connections" :key="item.endpoint + item.prompt">
                  <code>{{ item.endpoint }}</code>
                  <code>{{ item.prompt }}</code>
                  <RouterLink v-if="item.tool" :to="item.tool.to" class="action-button">
                    {{ item.tool.label }} <AppIcon name="arrow" />
                  </RouterLink>
                </li>
              </ul>
            </details>
          </div>
          <p v-else class="muted">暂无已记录的应用场景。</p>
        </article>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { getSkills, type SkillLifecycle } from '@/api/endpoints/skills'
import AppIcon from '@/components/common/AppIcon.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import LoadingState from '@/components/common/LoadingState.vue'
import SkillImport from '@/components/settings/SkillImport.vue'
import SkillStatusControl from '@/components/settings/SkillStatusControl.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { useSessionStore } from '@/stores/session'

const filters = [
  { id: 'all', label: '全部' },
  { id: 'market', label: '市场分析' },
  { id: 'intake', label: '商品资料' },
  { id: 'image', label: '商品生图' },
  { id: 'copy', label: '文案与翻译' },
] as const
type Scope = (typeof filters)[number]['id']
const tools = new Map(Object.entries({
  'GET /api/v1/dashboard/overview': { scope: 'market', label: '查看市场洞察', to: '/insights', icon: 'bars' },
  'POST /api/v1/competitors/import': { scope: 'intake', label: '打开链接填表', to: '/report?mode=link', icon: 'link' },
  'POST /api/v1/images/generate': { scope: 'image', label: '打开智能生图', to: '/image', icon: 'image' },
  'POST /api/v1/tasks': { scope: 'copy', label: '查看 Listing 优化', to: '/listing', icon: 'edit' },
  'POST /api/v1/translate': { scope: 'copy', label: '打开多语翻译', to: '/translate', icon: 'translate' },
} as const))
const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const showImport = computed(() => route.query.import === '1')
const query = ref('')
const scope = computed(() => filters.find(({ id }) => id === route.query.scope)?.id ?? 'all')
const { data: catalog, loading, error, load } = useDashboardResource(async (signal) => {
  const result = await getSkills(signal)
  if (!Array.isArray(result?.skills)) throw new Error('Invalid Skill catalog')
  return result
})

const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Shanghai' })
const updatedAt = computed(() => {
  const timestamp = Date.parse(catalog.value?.generated_at ?? '')
  return Number.isFinite(timestamp) ? dateFormat.format(timestamp) : ''
})

const visible = computed(() => {
  const needle = query.value.trim().toLocaleLowerCase()
  return (catalog.value?.skills ?? []).flatMap((skill) => {
    const connections = [...new Map(skill.used_in.map(({ endpoint, prompt }) => [
      endpoint + '\n' + prompt,
      { endpoint, prompt, tool: tools.get(endpoint) },
    ])).values()]
    if (scope.value !== 'all' && !connections.some(({ tool }) => tool?.scope === scope.value)) return []
    const searchText = [skill.name, skill.description, skill.source, ...skill.used_in.map(({ feature }) => feature)].join(' ')
    if (!searchText.toLocaleLowerCase().includes(needle)) return []
    const icon: InstanceType<typeof AppIcon>['$props']['name'] = connections.find(({ tool }) => tool)?.tool?.icon ?? 'book'
    return [{ ...skill, connections, icon }]
  })
})

function setScope(value: Scope): void {
  if (value !== scope.value) void router.replace({ query: { ...route.query, scope: value === 'all' ? undefined : value } })
}

function toggleImport(): void {
  void router.replace({ query: { ...route.query, import: showImport.value ? undefined : '1' } })
}

function clearFilters(): void {
  query.value = ''
  setScope('all')
}

function updateLifecycle(lifecycle: SkillLifecycle): void {
  if (!catalog.value) return
  catalog.value = {
    ...catalog.value,
    skills: catalog.value.skills.map((skill) => skill.lifecycle?.id === lifecycle.id ? { ...skill, lifecycle } : skill),
  }
}

onMounted(load)
</script>

<style scoped>
.catalog-date, .catalog-count, .muted { color: var(--c-ink-2); }
.skills-actions, .catalog-meta { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.catalog-meta { justify-content: space-between; font-size: 13px; }
.catalog-controls { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-3); padding: var(--bento-padding); }
.category-filters { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.category-filters [aria-pressed="true"] { background-color: var(--c-selected); border-color: var(--c-primary); }
.catalog-search { display: flex; align-items: center; gap: var(--sp-2); width: min(100%, 17rem); min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-input-line); border-radius: var(--r-control); color: var(--c-primary); }
.catalog-search:focus-within { box-shadow: var(--focus-ring); }
.catalog-search input { min-width: 0; width: 100%; padding: 0; border: 0; outline: none; background: transparent; color: var(--c-ink); font: inherit; }
.catalog-count { margin: 0; }
.skill-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 21rem), 1fr)); gap: var(--bento-gap); align-items: start; }
.skill-card { display: grid; gap: var(--sp-3); padding: var(--bento-padding); overflow-wrap: anywhere; }
.skill-heading { display: flex; align-items: flex-start; gap: var(--sp-3); }
.skill-heading h2 { margin: 0; font-size: var(--fs-section); line-height: 1.3; }
.skill-icon { display: grid; flex: none; place-items: center; width: 40px; height: 40px; border-radius: var(--r-control); background: var(--c-selected); color: var(--c-primary); font-size: 18px; }
.muted, .description { margin: 0; }
.muted { font-size: 13px; }
.skill-usage { display: grid; gap: var(--sp-3); }
.features, .connections { list-style: none; margin: 0; padding: 0; }
.features { display: flex; align-items: flex-start; flex-wrap: wrap; gap: var(--sp-1); }
.features li { padding: var(--sp-1) var(--sp-2); border-radius: var(--r-control); background: var(--bento-tint); color: var(--c-primary); font-size: 13px; }
.skill-details { --bento-surface: var(--bento-tint); }
.skill-details summary { min-height: var(--h-control); padding: 10px var(--sp-3); border-radius: var(--r-control); color: var(--c-primary); cursor: pointer; }
.skill-details summary:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.connections { padding: 0 var(--sp-3); }
.connections li { display: grid; justify-items: start; gap: var(--sp-1); padding-block: var(--sp-3); border-top: 1px solid var(--c-line); }
.connections code { font-size: 12px; color: var(--c-ink-2); }
.connections .action-button { margin-top: var(--sp-1); }
@media (max-width: 600px) {
  .catalog-search { width: 100%; }
  .category-filters .action-button { padding-inline: 10px; font-size: 13px; }
}
</style>
