<template>
  <div class="market-style bento-inset">
    <label :for="id">{{ purpose === 'copy' ? '文案风格' : '图片风格' }}</label>
    <FieldSelect :input-id="id" :label="purpose === 'copy' ? '文案风格' : '图片风格'"
      :model-value="selected.value" :options="options" :disabled="disabled" @update:model-value="choice = $event" />
    <p>{{ selected.hint }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, useId } from 'vue'
import FieldSelect from './FieldSelect.vue'
import { marketStyles, type MarketStyle } from '@/data/marketStyles'

const props = defineProps<{ market: string; purpose: 'copy' | 'image'; disabled?: boolean }>()
const choice = defineModel<MarketStyle | undefined>()
const id = useId()
const options = computed(() => marketStyles(props.market, props.purpose))
const selected = computed(() => options.value.find(({ value }) => value === choice.value) ?? options.value[0])
</script>

<style scoped>
.market-style { display: grid; gap: var(--sp-1); min-width: 0; padding: var(--sp-3); }
label { color: var(--c-ink); font-weight: 650; }
p { margin: 0; color: var(--c-ink-2); }
</style>
