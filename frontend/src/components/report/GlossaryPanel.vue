<template>
  <ReportInfoCard :title="title" icon="book">
    <template #subtitle><p class="glossary-hint">点选术语查看释义。</p></template>
    <div v-for="group in displayedGroups" :key="group.label" class="term-group">
      <h3 v-if="group.label">{{ group.label }}</h3>
      <ul class="glossary-list">
        <li v-for="entry in group.entries" :key="entry.term">
          <button type="button" class="glossary-term action-button" :aria-controls="definitionId"
            :aria-expanded="open && selected?.term === entry.term" @click="select(entry)">
            {{ entry.term }}
          </button>
        </li>
      </ul>
    </div>
    <ReportDisclosure :id="definitionId" :open="open">
      <div v-if="selected" class="glossary-definition bento-inset" aria-live="polite">
        <h3>{{ selected.term }}</h3>
        <p class="glossary-tip-text">{{ selected.tip }}</p>
      </div>
    </ReportDisclosure>
  </ReportInfoCard>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, useId } from 'vue'
import type { GlossaryEntry } from '@/data/glossary'
import ReportDisclosure from './ReportDisclosure.vue'
import ReportInfoCard from './ReportInfoCard.vue'

const props = defineProps<{ title: string; entries: readonly GlossaryEntry[];
  groups?: { label: string; entries: readonly GlossaryEntry[] }[] }>()
const displayedGroups = computed(() => props.groups ?? [{ label: '', entries: props.entries }])
const definitionId = useId()
const selected = shallowRef<GlossaryEntry>()
const open = ref(false)

function select(entry: GlossaryEntry): void {
  open.value = !open.value || selected.value?.term !== entry.term
  selected.value = entry
}
</script>

<style scoped>
.glossary-hint { margin: var(--sp-1) 0 0; color: var(--c-ink-2); font-size: var(--fs-body-m); }
.glossary-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
  margin: var(--sp-3) 0 0;
  padding: 0;
  list-style: none;
}
.glossary-list li { min-width: 0; max-width: 100%; }
.glossary-term.action-button {
  min-height: 40px;
  text-align: start;
  overflow-wrap: anywhere;
  scale: none;
  filter: none;
}
.glossary-term[aria-expanded="true"] { border-color: var(--c-primary); background: var(--c-selected); }
.glossary-definition {
  min-block-size: 82px;
  margin-top: var(--sp-3);
  padding: var(--sp-3) var(--sp-4);
  overflow-wrap: anywhere;
}
.glossary-definition h3 { margin: 0 0 var(--sp-1); color: var(--c-primary); font-size: var(--fs-body); }
.glossary-tip-text { margin: 0; color: var(--c-ink-2); }
.term-group h3 { margin: 12px 0 -5px; font-size: 13px; color: var(--c-ink-2); }
</style>
