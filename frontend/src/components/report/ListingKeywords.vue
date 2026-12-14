<template>
  <details v-if="groups.length" class="listing-keywords bento-card">
    <summary>Listing 关键词</summary>
    <div v-for="(group, index) in groups" :key="index" class="keyword-group">
      <h3>{{ group.label }}</h3>
      <ul><li v-for="keyword in group.keywords" :key="keyword">{{ keyword }}</li></ul>
    </div>
  </details>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { lexer } from 'marked'

const props = defineProps<{ content: string }>()

const groups = computed(() => {
  const parsed: { label: string; keywords: string[] }[] = []
  let listing = '目标语言'
  let translation = false
  let block: { label: string; keywords: string[] } | undefined

  for (const token of lexer(props.content)) {
    if (token.type === 'heading') {
      const heading = token.text.trim()
      block = undefined
      if (token.depth <= 2) {
        listing = heading
        translation = false
      }
      if (heading === '中文对照') translation = true
      if (token.depth >= 3 && heading === '后台关键词') {
        block = { label: translation ? `${listing} · 中文对照` : listing, keywords: [] }
        parsed.push(block)
      }
      continue
    }
    if (block && token.type === 'paragraph') {
      const keywords = token.text.split(/[、,，\n]/).map((term: string) => term.trim()).filter(Boolean)
      block.keywords = Array.from(new Set([...block.keywords, ...keywords]))
    }
  }
  return parsed.filter(({ keywords }) => keywords.length)
})
</script>

<style scoped>
.listing-keywords { padding: var(--bento-padding); background: var(--c-card); }
summary { cursor: pointer; font-weight: 650; }
.keyword-group h3 { color: var(--c-ink-2); margin: 10px 0 6px; font-size: 13px; }
.keyword-group ul { display: flex; flex-wrap: wrap; gap: 6px; margin: 0; padding: 0; list-style: none; }
.keyword-group li { max-width: 100%; overflow-wrap: anywhere; padding: 4px 8px; border: 1px solid var(--c-line);
  background: var(--c-selected); border-radius: var(--r-control); color: var(--c-ink); font-size: 13px; }
</style>
