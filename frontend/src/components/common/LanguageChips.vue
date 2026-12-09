<template>
  <div class="lang-picker">
    <!-- M41：长列表折叠交互。短列表（≤折叠阈值）保持原有平铺行为，无搜索框与按钮 -->
    <input
      v-if="needsCollapse"
      v-model="query"
      type="search"
      class="lang-search"
      placeholder="搜索语言"
      aria-label="搜索语言"
    />
    <ul class="lang-chips">
      <li v-for="language in visibleLanguages" :key="language.value">
        <button type="button" class="lang-chip" :value="language.value"
          :class="{ active: selected.includes(language.value) }"
          :aria-pressed="selected.includes(language.value)"
          :disabled="selected.length >= limit && !selected.includes(language.value)"
          @click="$emit('toggle', language.value)">{{ language.zh }}</button>
      </li>
    </ul>
    <p v-if="query.trim() && !visibleLanguages.length" class="lang-empty">没有匹配的语言。</p>
    <button v-if="showToggle" type="button" class="lang-more" :aria-expanded="expanded"
      @click="expanded = !expanded">
      {{ expanded ? '收起语言列表' : `更多（还有 ${hiddenCount} 项）` }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { CatalogLanguage } from '@/api/endpoints/catalog'

// props/emit 契约不变：languages/selected/limit/toggle 与原有调用方（ProductForm、Translate）完全兼容。
// collapseAfter 仅控制默认可见数，不影响选择上限 limit。
const props = withDefaults(
  defineProps<{ languages: CatalogLanguage[]; selected: string[]; limit: number; collapseAfter?: number }>(),
  { collapseAfter: 6 },
)
defineEmits<{ toggle: [value: string] }>()

const expanded = ref(false)
const query = ref('')

/* 超过折叠阈值才出现搜索框与展开/收起按钮 */
const needsCollapse = computed(() => props.languages.length > props.collapseAfter)

/* 搜索按中文名与语言值过滤（大小写不敏感）；空词返回全部 */
const matched = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return props.languages
  return props.languages.filter(
    (item) => item.zh.toLowerCase().includes(q) || item.value.toLowerCase().includes(q),
  )
})

/* 折叠态：已选语言优先显示（不看折叠状态），剩余名额给未选语言；搜索或展开时显示全部匹配项 */
const visibleLanguages = computed(() => {
  if (expanded.value || query.value.trim()) return matched.value
  const chosen = matched.value.filter((item) => props.selected.includes(item.value))
  const rest = matched.value
    .filter((item) => !props.selected.includes(item.value))
    .slice(0, props.collapseAfter)
  return [...chosen, ...rest]
})

/* 折叠态下未展示的语言数（用于“更多（还有 N 项）”文案） */
const hiddenCount = computed(() => matched.value.length - visibleLanguages.value.length)

/* 展开态恒显“收起”；折叠态仅在确有隐藏项时显示“更多”；搜索中全部匹配已展示，无需按钮 */
const showToggle = computed(
  () => needsCollapse.value && !query.value.trim() && (expanded.value || hiddenCount.value > 0),
)
</script>

<style scoped>
.lang-picker {
  display: grid;
  gap: var(--sp-2);
  justify-items: start;
}
.lang-search {
  width: min(100%, 320px);
  min-height: var(--h-control);
  padding: 5px var(--sp-3);
  border: 1px solid var(--c-line-chip);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font: inherit;
}
.lang-search::placeholder { color: var(--c-placeholder); opacity: 1; }
.lang-search:focus-visible { outline: none; border-color: var(--c-primary); box-shadow: var(--focus-ring); }
.lang-chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
}
.lang-chip {
  min-height: var(--h-control);
  padding: 5px var(--sp-3);
  border: 1px solid var(--c-line-chip);
  border-radius: 999px;
  background: var(--c-card);
  color: var(--c-ink);
  font: inherit;
  line-height: 1.35;
  cursor: pointer;
}
.lang-chip:enabled:hover { background: var(--c-selected); border-color: var(--c-line-hover); }
.lang-chip[aria-pressed="true"] { background: var(--c-selected); border-color: var(--c-primary); color: var(--c-primary); }
.lang-chip:disabled { background: var(--c-disabled); border-color: var(--c-line); color: var(--c-ink-2); cursor: default; }
.lang-chip:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.lang-more {
  min-height: var(--h-control);
  padding: 5px var(--sp-3);
  border: 0;
  border-radius: var(--r-control);
  background: transparent;
  color: var(--c-primary);
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}
.lang-more:hover { text-decoration: underline; }
.lang-more:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.lang-empty { margin: 0; color: var(--c-ink-2); font: inherit; font-size: var(--fs-body); line-height: var(--lh-body); }
</style>
