<template>
  <section class="rule-library">
    <header class="workspace-header">
      <div class="workspace-intro">
        <span class="workspace-emblem"><AppIcon name="shield" /></span>
        <div class="workspace-heading">
          <h1>合规规则库</h1>
          <p>维护合规体检使用的词条、认证要求和类目风险。</p>
        </div>
      </div>
      <a class="action-button" href="#/settings"><AppIcon name="settings" /> 返回设置</a>
    </header>

    <div class="rules-layout">
      <section class="rules-panel bento-card" aria-labelledby="rules-title" :aria-busy="loading">
        <header class="panel-heading">
          <h2 id="rules-title">规则 <small v-if="loaded">{{ filtered.length }} / {{ rules.length }}</small></h2>
          <button v-if="loaded && canEdit" class="rule-button rule-button--primary" type="button" :disabled="busy || dirty" @click="openEditor(null)">
            <AppIcon name="plus" /> 新增规则
          </button>
        </header>
        <p v-if="loading" role="status">正在读取规则库…</p>
        <div v-if="loadError" class="feedback" role="alert">
          {{ loadError }}
          <button v-if="!loading" class="rule-button" type="button" @click="load">重试</button>
        </div>
        <template v-if="loaded">
          <p v-if="!canEdit" class="muted">当前账户拥有查看权限。</p>
          <div class="rules-filters">
            <label>搜索规则<input v-model.trim="search" type="search" placeholder="关键词、平台、市场或类目" /></label>
            <div class="rule-field">
              <label for="rule-kind-filter">规则类型</label>
              <FieldSelect v-model="kindFilter" input-id="rule-kind-filter" label="规则类型筛选" :options="kindFilterOptions" />
            </div>
            <div class="rule-field">
              <label for="rule-status-filter">状态</label>
              <FieldSelect v-model="statusFilter" input-id="rule-status-filter" label="状态筛选" :options="statusOptions" />
            </div>
          </div>
          <p v-if="!filtered.length" class="muted">{{ rules.length ? '没有符合筛选条件的规则。' : '规则库暂无记录。' }}</p>
          <ul v-else class="rule-list">
            <li v-for="rule in filtered" :key="rule.id" class="rule-row" :class="{ selected: editing?.id === rule.id }">
              <div>
                <strong>{{ rule.value }}</strong>
                <p>{{ [KIND_LABELS[rule.kind], rule.platform, rule.market, rule.category].filter(Boolean).join(' · ') }}</p>
              </div>
              <span class="rule-status" :data-enabled="rule.enabled">{{ rule.enabled ? '已启用' : '已停用' }}</span>
              <button
                v-if="canEdit" class="rule-button" type="button" :disabled="busy || dirty"
                :aria-label="'编辑 ' + rule.value" @click="openEditor(rule)"
              >编辑</button>
            </li>
          </ul>
        </template>
      </section>

      <section v-if="draft && canEdit" class="rules-panel rule-editor bento-card" aria-labelledby="editor-title">
        <h2 id="editor-title" ref="editorHeading" tabindex="-1">{{ editing ? '编辑规则' : '新增规则' }}</h2>
        <form @submit.prevent="save">
          <fieldset :disabled="busy">
            <div class="rule-field">
              <label for="rule-kind">规则类型</label>
              <FieldSelect v-model="draft.kind" input-id="rule-kind" label="规则类型" :options="kindOptions" :disabled="busy" />
            </div>
            <label>{{ VALUE_LABELS[draft.kind] }}
              <input v-model.trim="draft.value" required maxlength="120" />
            </label>
            <div v-if="wordRule" class="rule-field">
              <label for="rule-platform">平台</label>
              <FieldSuggestions :model-value="draft.platform ?? ''" input-id="rule-platform" label="平台" :options="platformOptions"
                required :maxlength="100" @update:model-value="draft.platform = $event" />
            </div>
            <div v-if="draft.kind === 'certification'" class="rule-field">
              <label for="rule-market">市场</label>
              <FieldSuggestions :model-value="draft.market ?? ''" input-id="rule-market" label="市场" :options="marketOptions"
                required :maxlength="100" @update:model-value="draft.market = $event" />
            </div>
            <div v-if="!wordRule" class="rule-field">
              <label for="rule-category">类目{{ draft.kind === 'certification' ? '（留空为通用认证）' : '' }}</label>
              <FieldSuggestions :model-value="draft.category ?? ''" input-id="rule-category" label="类目" :options="categoryOptions"
                :required="draft.kind === 'category_risk'" :maxlength="100" @update:model-value="draft.category = $event" />
            </div>
            <label class="enable-rule"><input v-model="draft.enabled" type="checkbox" /> 启用此规则</label>
            <p class="muted">保存后，新生成的报告或重新体检会使用更新后的规则。</p>
            <p v-if="editError" class="feedback" role="alert">{{ editError }}</p>
            <div class="editor-actions">
              <button class="rule-button" type="button" @click="closeEditor">取消</button>
              <button class="rule-button rule-button--primary" type="submit" :disabled="!dirty">{{ busy ? '保存中…' : '保存规则' }}</button>
            </div>
          </fieldset>
        </form>
      </section>
    </div>
    <p v-if="notice" class="saved-notice" role="status">{{ notice }}</p>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onBeforeUnmount, ref } from 'vue'
import { ApiError } from '@/api/client'
import { getRules, saveRule, type ComplianceRule, type RuleFields, type RuleKind } from '@/api/endpoints/complianceRules'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import FieldSuggestions from '@/components/common/FieldSuggestions.vue'
import { useCatalogStore } from '@/stores/catalog'

const KIND_LABELS: Record<RuleKind, string> = {
  banned_word: '禁用词', risky_word: '风险词', certification: '认证要求', category_risk: '类目风险',
}
const VALUE_LABELS: Record<RuleKind, string> = {
  banned_word: '禁用词条', risky_word: '风险词条', certification: '认证名称', category_risk: '风险事项',
}
const BLANK: RuleFields = { kind: 'banned_word', value: '', platform: null, market: null, category: null, enabled: true }
const kindOptions = (Object.keys(KIND_LABELS) as RuleKind[]).map((value) => ({ value, label: KIND_LABELS[value] }))
const kindFilterOptions = [{ value: '', label: '全部类型' }, ...kindOptions]
const statusOptions = [
  { value: '', label: '全部状态' },
  { value: 'enabled', label: '已启用' },
  { value: 'disabled', label: '已停用' },
]

const catalog = useCatalogStore()
const rules = ref<ComplianceRule[]>([])
const loaded = ref(false)
const loading = ref(false)
const busy = ref(false)
const canEdit = ref(false)
const loadError = ref('')
const editError = ref('')
const notice = ref('')
const search = ref('')
const kindFilter = ref<RuleKind | ''>('')
const statusFilter = ref('')
const editing = ref<ComplianceRule | null>(null)
const draft = ref<RuleFields | null>(null)
const initial = ref('')
const editorHeading = ref<HTMLElement>()
const cleanups = new AbortController()

const wordRule = computed(() => draft.value?.kind === 'banned_word' || draft.value?.kind === 'risky_word')
const dirty = computed(() => draft.value !== null && JSON.stringify(draft.value) !== initial.value)
const platformOptions = computed(() => [...new Set([...catalog.platforms.flatMap(group => group.items), ...rules.value.flatMap(rule => rule.platform ? [rule.platform] : [])])])
const marketOptions = computed(() => [...new Set([...catalog.markets.flatMap(group => group.items), ...rules.value.flatMap(rule => rule.market ? [rule.market] : [])])])
const categoryOptions = computed(() => [...new Set([...catalog.categories, ...rules.value.flatMap(rule => rule.category ? [rule.category] : [])])])
const filtered = computed(() => {
  const needle = search.value.toLocaleLowerCase()
  return rules.value.filter(rule => {
    if (kindFilter.value && rule.kind !== kindFilter.value) return false
    if (statusFilter.value && rule.enabled !== (statusFilter.value === 'enabled')) return false
    return [rule.value, rule.platform, rule.market, rule.category].join(' ').toLocaleLowerCase().includes(needle)
  })
})

async function load(): Promise<void> {
  if (loading.value) return
  loading.value = true
  loadError.value = ''
  try {
    const response = await getRules(cleanups.signal)
    if (cleanups.signal.aborted) return
    if (!Array.isArray(response?.rules)) throw new Error('Invalid rule library')
    rules.value = response.rules
    canEdit.value = response.can_edit === true
    loaded.value = true
  } catch (error) {
    if (cleanups.signal.aborted) return
    loadError.value = error instanceof ApiError && [404, 501].includes(error.status)
      ? '当前服务尚未提供合规规则库接口。'
      : '规则库读取失败，请重试。'
  } finally {
    loading.value = false
  }
}

function openEditor(rule: ComplianceRule | null): void {
  editing.value = rule
  draft.value = rule ? { ...rule } : { ...BLANK }
  initial.value = JSON.stringify(draft.value)
  editError.value = ''
  notice.value = ''
  void nextTick(() => editorHeading.value?.focus())
}

function closeEditor(): void {
  draft.value = null
  editing.value = null
  editError.value = ''
}

async function save(): Promise<void> {
  if (!draft.value || busy.value || !canEdit.value) return
  const { kind, value, enabled } = draft.value
  const platform = draft.value.platform?.trim() || null
  const market = draft.value.market?.trim() || null
  const category = draft.value.category?.trim() || null
  if (!value || (wordRule.value && !platform) || (kind === 'certification' && !market) || (kind === 'category_risk' && !category)) {
    editError.value = '请填写当前规则类型的必填项。'
    return
  }
  busy.value = true
  editError.value = ''
  try {
    const { rule } = await saveRule({
      kind,
      value,
      enabled,
      platform: wordRule.value ? platform : null,
      market: kind === 'certification' ? market : null,
      category: wordRule.value ? null : category || null,
    }, editing.value, cleanups.signal)
    if (cleanups.signal.aborted) return
    if (!rule?.id || !Number.isSafeInteger(rule.revision)) throw new Error('Invalid rule')
    rules.value = editing.value ? rules.value.map(item => item.id === rule.id ? rule : item) : [rule, ...rules.value]
    notice.value = `已保存「${rule.value}」。`
    closeEditor()
  } catch (error) {
    if (cleanups.signal.aborted) return
    if (error instanceof ApiError && error.status === 409 && error.code === 'RULE_REVISION_CONFLICT') {
      editError.value = '这条规则已被更新。请保留刚才的修改，再取消并重新打开规则。'
      void load()
    } else {
      editError.value = error instanceof ApiError && !error.code.startsWith('HTTP_') && error.status > 0
        ? error.message : '规则保存失败，编辑内容已保留。'
    }
  } finally {
    busy.value = false
  }
}

onMounted(() => { void load(); void catalog.load() })
onBeforeUnmount(() => cleanups.abort())
</script>

<style scoped>
h1, h2, p { margin: 0; }
h1 { font-size: var(--fs-title); line-height: var(--lh-title); }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
h2 small { margin-left: var(--sp-1); color: var(--c-ink-2); font-size: var(--fs-body); font-weight: 500; }
.muted, .rule-row p { color: var(--c-ink-2); }
.rules-layout { display: grid; align-items: start; grid-template-columns: minmax(0, 1fr); gap: var(--sp-4); }
.rules-panel { display: grid; gap: var(--sp-3); min-width: 0; padding: var(--sp-4);  }
.panel-heading { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-2); }
.rules-filters { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(150px, 100%), 1fr)); gap: var(--sp-2); }
label, .rule-field { display: grid; gap: var(--sp-1); min-width: 0; color: var(--c-ink-2); }
input:not([type="checkbox"]) { min-height: var(--h-control); min-width: 0; width: 100%; padding: 0 var(--sp-2); border: 1px solid var(--c-input-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-ink); font: inherit; }
.rule-list { display: grid; gap: var(--sp-2); max-height: 560px; overflow-y: auto; margin: 0; padding: var(--sp-1); list-style: none; }
.rule-row { display: grid; grid-template-columns: minmax(0, 1fr) auto auto; align-items: center; gap: var(--sp-2); min-width: 0; padding: var(--sp-2) var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); overflow-wrap: anywhere; }
.rule-row.selected { background: var(--c-selected); }
.rule-status { padding: 2px 7px; border-radius: var(--r-control); background: var(--c-bg); color: var(--c-ink-2); white-space: nowrap; }
.rule-status[data-enabled="true"], .saved-notice { background: var(--c-green-bg); color: var(--c-green); }
.rule-editor { grid-row: 1; }
.rule-editor fieldset { display: grid; gap: var(--sp-3); padding: 0; margin: 0; min-width: 0; border: 0; }
.enable-rule { display: flex; align-items: center; min-height: var(--h-control); cursor: pointer; }
.enable-rule input { margin: 0; accent-color: var(--c-primary); }
.editor-actions { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: var(--sp-2); }
.rule-button { min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); font: inherit; cursor: pointer; }
.rule-button:hover { background: var(--c-selected); }
.rule-button--primary { border-color: var(--c-primary); background: var(--c-primary); color: var(--c-card); }
.rule-button--primary:hover { background: var(--c-primary-hover); }
.rule-button:disabled { background: var(--c-disabled); border-color: var(--c-line); color: var(--c-ink-2); cursor: not-allowed; }
.feedback, .saved-notice { padding: var(--sp-2) var(--sp-3); border-radius: var(--r-control); }
.feedback { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); background: var(--c-red-bg); color: var(--c-red); }
.saved-notice { justify-self: start; }
input:focus-visible, .rule-button:focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (min-width: 860px) {
  .rules-layout:has(.rule-editor) { grid-template-columns: minmax(0, 1.55fr) minmax(280px, 1fr); }
  .rule-editor { grid-row: auto; }
}
</style>
