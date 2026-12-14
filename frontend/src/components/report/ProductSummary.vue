<template>
  <ReportInfoCard title="产品摘要" icon="box" class="product-summary" @header-click="open = !open">
    <template #subtitle>
      <p class="summary-product">{{ info.product || '未命名产品' }}</p>
      <p v-if="summaryMeta" class="summary-meta">{{ summaryMeta }}</p>
    </template>
    <template #action>
      <button type="button" class="summary-toggle action-button" :aria-expanded="open" :aria-controls="detailsId" @click.stop="open = !open">
        {{ open ? '收起资料' : '展开资料' }} <AppIcon name="chevron" />
      </button>
    </template>
    <ReportDisclosure :id="detailsId" :open="open">
      <dl class="summary-fields bento-inset">
        <div v-for="field in fields" :key="field.key" class="summary-field" :data-wide="field.wide || undefined">
          <dt>{{ field.label }}</dt>
          <dd>{{ field.value || '—' }}</dd>
        </div>
      </dl>
    </ReportDisclosure>
  </ReportInfoCard>
</template>

<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import type { TaskInfo } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import ReportDisclosure from './ReportDisclosure.vue'
import ReportInfoCard from './ReportInfoCard.vue'

const props = defineProps<{ info: TaskInfo }>()

const open = ref(false)
const detailsId = useId()

const fields = computed<{ key: keyof TaskInfo; label: string; value: string; wide?: boolean }[]>(() => [
  { key: 'product', label: '产品名', value: props.info.product },
  { key: 'selling_points', label: '核心卖点', value: props.info.selling_points, wide: true },
  { key: 'params', label: '产品参数', value: props.info.params, wide: true },
  { key: 'category', label: '产品种类', value: props.info.category },
  { key: 'platform', label: '目标平台', value: props.info.platform },
  { key: 'market', label: '目标站点 / 市场', value: props.info.market },
  { key: 'languages', label: '目标语言', value: props.info.languages.join('、') },
])

const summaryMeta = computed(() => [props.info.category, props.info.platform, props.info.market, props.info.languages.join('、')]
  .map((part) => part.trim()).filter(Boolean).join(' · '))
</script>

<style scoped>
.summary-product,
.summary-meta {
  margin: var(--sp-1) 0 0;
  overflow-wrap: anywhere;
}

.summary-product { color: var(--c-ink); font-weight: 650; }
.summary-meta { color: var(--c-ink-2); font-size: var(--fs-body-m); }

.product-summary :deep(.info-heading) { cursor: pointer; }
.summary-toggle.action-button {
  flex: none;
  white-space: nowrap;
  scale: none;
  filter: none;
}
.summary-toggle .app-icon { rotate: 90deg; }
.summary-toggle[aria-expanded="true"] { background: var(--c-selected); border-color: var(--c-primary); }
.summary-toggle[aria-expanded="true"] .app-icon { rotate: -90deg; }

.summary-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--sp-3) var(--sp-4);
  margin: var(--sp-4) 0 0;
  padding: var(--sp-3) var(--sp-4);
  overflow-wrap: anywhere;
}

.summary-field[data-wide] { grid-column: 1 / -1; }
.summary-fields dt { color: var(--c-ink-2); font-size: var(--fs-body-m); }
.summary-fields dd { margin: var(--sp-1) 0 0; color: var(--c-ink); white-space: pre-wrap; }

@media (prefers-reduced-motion: no-preference) {
  .summary-toggle.action-button {
    transition: background-color var(--motion-fast), border-color var(--motion-fast);
  }
  .summary-toggle .app-icon { transition: rotate 255ms var(--ease-arrive); }
}
</style>
