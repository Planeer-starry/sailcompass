<template>
  <section class="product-summary">
    <button type="button" class="summary-toggle" :aria-expanded="open" @click="open = !open">
      <span class="summary-head">
        <span class="summary-kicker">产品摘要</span>
        <span class="summary-product">{{ info.product || '未命名产品' }}</span>
      </span>
      <span class="summary-action">{{ open ? '收起' : '展开完整资料' }}</span>
    </button>

    <p v-if="!open" class="summary-line">{{ collapsedLine }}</p>

    <dl v-else class="summary-fields">
      <template v-for="field in fields" :key="field.key">
        <dt>{{ field.label }}</dt>
        <dd>{{ field.value || '—' }}</dd>
      </template>
    </dl>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { TaskInfo } from '@/api/endpoints/tasks'

const props = defineProps<{ info: TaskInfo }>()

const open = ref(false)

const fields = computed<{ key: keyof TaskInfo; label: string; value: string }[]>(() => [
  { key: 'product', label: '产品名', value: props.info.product },
  { key: 'selling_points', label: '核心卖点', value: props.info.selling_points },
  { key: 'params', label: '产品参数', value: props.info.params },
  { key: 'category', label: '产品种类', value: props.info.category },
  { key: 'platform', label: '目标平台', value: props.info.platform },
  { key: 'market', label: '目标站点 / 市场', value: props.info.market },
  { key: 'languages', label: '目标语言', value: props.info.languages.join('、') },
])

const collapsedLine = computed(() => {
  const parts = [props.info.category, props.info.platform, props.info.market, props.info.languages.join('、')]
    .map((part) => part.trim())
    .filter(Boolean)
  return parts.length ? parts.join(' · ') : '点击展开查看 7 项产品资料'
})
</script>

<style scoped>
.product-summary {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-3) var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.summary-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  min-height: var(--h-control);
  padding: 0;
  border: none;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.summary-toggle:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.summary-head {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  min-width: 0;
}

.summary-kicker {
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.summary-product {
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
  overflow-wrap: anywhere;
}

.summary-action {
  flex: 0 0 auto;
  color: var(--c-primary);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.summary-line {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.summary-fields {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: var(--sp-2) var(--sp-4);
  margin: 0;
  padding-top: var(--sp-2);
  border-top: 1px solid var(--c-line);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.summary-fields dt {
  color: var(--c-ink-2);
}

.summary-fields dd {
  margin: 0;
  color: var(--c-ink);
  overflow-wrap: anywhere;
}

@media (max-width: 767px) {
  .summary-fields {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--sp-1);
  }

  .summary-fields dd {
    margin-bottom: var(--sp-2);
  }
}
</style>