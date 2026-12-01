<template>
  <div class="glossary-tip" :class="{ 'glossary-tip--open': open }">
    <button
      type="button"
      class="glossary-term"
      :aria-expanded="open"
      @click="open = !open"
    >
      <span class="glossary-mark" aria-hidden="true">?</span>
      <span class="glossary-name">{{ entry.term }}</span>
    </button>
    <p v-if="open" class="glossary-tip-text">{{ entry.tip }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { findGlossaryTerm } from '@/data/glossary'

const props = defineProps<{ term: string; tip?: string }>()

/** 显式 tip 优先（Help 直接传入），否则按术语查 glossary。 */
const entry = computed(() => ({
  term: props.term,
  tip: props.tip ?? findGlossaryTerm(props.term)?.tip ?? '',
}))

const open = ref(false)
</script>

<style scoped>
.glossary-tip {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  max-width: 100%;
}

.glossary-tip--open {
  flex-basis: 100%;
}

.glossary-term {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-1);
  max-width: 100%;
  padding: var(--sp-1) var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-family: var(--font-stack);
  font-size: var(--fs-body-m);
  line-height: var(--lh-body-m);
  text-align: left;
  cursor: pointer;
}

.glossary-term:hover {
  background: var(--c-selected);
}

.glossary-term:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.glossary-mark {
  flex: none;
  color: var(--c-primary);
}

.glossary-name {
  overflow-wrap: anywhere;
}

.glossary-tip-text {
  margin: 0;
  padding: 0 var(--sp-2) var(--sp-1);
  color: var(--c-ink-2);
  font-size: var(--fs-body-m);
  line-height: var(--lh-body-m);
  overflow-wrap: anywhere;
}
</style>