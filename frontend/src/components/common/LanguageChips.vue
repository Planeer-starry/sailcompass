<template>
  <ul class="lang-chips">
    <li v-for="language in languages" :key="language.value">
      <button type="button" class="lang-chip" :value="language.value"
        :class="{ active: selected.includes(language.value) }"
        :aria-pressed="selected.includes(language.value)"
        :disabled="selected.length >= limit && !selected.includes(language.value)"
        @click="$emit('toggle', language.value)">{{ language.zh }}</button>
    </li>
  </ul>
</template>

<script setup lang="ts">
import type { CatalogLanguage } from '@/api/endpoints/catalog'

defineProps<{ languages: CatalogLanguage[]; selected: string[]; limit: number }>()
defineEmits<{ toggle: [value: string] }>()
</script>

<style scoped>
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
  border: 1px solid #94aecf;
  border-radius: 999px;
  background: #f8fbff;
  color: var(--c-ink);
  font: inherit;
  line-height: 1.35;
  cursor: pointer;
}
.lang-chip:enabled:hover { background: var(--c-selected); border-color: #608abb; }
.lang-chip[aria-pressed="true"] { background: var(--c-selected); border-color: var(--c-primary); color: var(--c-primary); }
.lang-chip:disabled { background: var(--c-disabled); border-color: var(--c-line); color: var(--c-ink-2); cursor: default; }
.lang-chip:focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
