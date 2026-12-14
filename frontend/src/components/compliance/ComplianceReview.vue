<template>
  <section class="compliance-review bento-card" aria-labelledby="compliance-review-title">
    <header>
      <span class="review-emblem"><AppIcon name="shield" /></span>
      <div>
        <h2 id="compliance-review-title">前三步核验</h2>
        <p role="status">{{ message }}</p>
      </div>
    </header>
    <ol class="review-checks">
      <li v-for="item in items" :key="item.source">
        <h3>
          <button type="button" :aria-label="'查看' + STAGE_LABELS[item.source] + '正文'" @click="emit('inspect', item.source)">
            <AppIcon :name="STAGE_ICONS[item.source]" /> {{ STAGE_LABELS[item.source] }} <AppIcon name="chevron" />
          </button>
          <small v-if="item.check">核验第 {{ item.check.version }} 版</small>
        </h3>
        <span class="check-badge" :data-status="item.check?.status">
          {{ item.check ? statusLabels[item.check.status] : review?.state === 'stale' ? '待重新核验' : '待核验' }}
        </span>
        <p>{{ item.check?.summary ?? scope[item.source] }}</p>
      </li>
    </ol>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { ComplianceReview, ReviewSource } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import { hasCurrentReview, REVIEW_SOURCES, STAGE_ICONS, STAGE_LABELS } from '@/data/reportWorkflow'

const props = defineProps<{ review?: ComplianceReview; running: boolean }>()
const emit = defineEmits<{ inspect: [source: ReviewSource] }>()
const scope = {
  product: '核对规格、卖点和认证是否有资料依据。',
  insight: '核对市场范围、数据来源和结论。',
  listing: '核对文案承诺、平台规则和风险用词。',
}
const statusLabels = { pass: '未发现风险', risk: '发现风险', manual_review: '需人工核验' }
const current = computed(() => !props.running && hasCurrentReview(props.review))
const items = computed(() => REVIEW_SOURCES.map((source) => ({
  source, check: current.value ? props.review?.checks[source] : undefined,
})))
const message = computed(() => {
  if (props.running) return '正在核验前三步产出的内容。'
  if (current.value) return '已核验本报告的三份产出。'
  if (props.review?.state === 'stale') return '上游内容已更新，当前版本需要重新核验。'
  return '核验结果会在合规检测完成后显示。'
})
</script>

<style scoped>
.compliance-review {
  display: grid;
  min-width: 0;
  padding: 16px 20px 6px;
  --bento-surface: var(--surface-glass);
  container-type: inline-size;
}
header { display: flex; gap: 10px; align-items: center; padding-bottom: 12px; }
header > div { display: flex; align-items: baseline; flex-wrap: wrap; gap: 2px 10px; }
h2, h3, p { margin: 0; overflow-wrap: anywhere; }
h2 { color: var(--c-ink); font-size: 17px; }
h3 { display: grid; justify-items: start; gap: 1px; color: var(--c-ink); font-size: 14px; }
p, small { font-size: 13px; line-height: 1.65; color: var(--c-ink-2); }
small { font-weight: 400; font-size: 12px; padding-inline-start: 19px; }
.review-emblem { display: grid; place-items: center; flex: none; width: 34px; aspect-ratio: 1; border-radius: 10px; background: var(--c-selected); color: var(--c-primary); font-size: 18px; }
.review-checks { display: grid; list-style: none; margin: 0; padding: 0; }
li {
  display: grid;
  grid-template-columns: 126px auto minmax(0, 1fr);
  align-items: center;
  gap: 8px 14px;
  padding: 9px 0;
  border-top: 1px solid var(--c-line);
}
button {
  display: inline-flex;
  gap: 5px;
  align-items: center;
  padding: 3px 0;
  border: 0;
  border-radius: 5px;
  background: none;
  color: var(--c-primary);
  font: inherit;
  cursor: pointer;
}
button:hover { text-decoration: underline; }
button:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.check-badge { padding: 2px 7px; border-radius: 7px; background: var(--c-selected); color: var(--c-primary); font-size: 12px; justify-self: start; }
.check-badge[data-status="pass"] { background: var(--c-green-bg); color: var(--c-green); }
.check-badge[data-status="risk"] { background: var(--c-red-bg); color: var(--c-red); }
.check-badge[data-status="manual_review"] { background: var(--c-yellow-bg); color: var(--c-yellow); }
@container (max-width: 495px) {
  li { grid-template-columns: minmax(0, 1fr) auto; gap: 4px; }
  li > p { grid-column: 1 / -1; }
  h3 { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 5px; }
  small { padding-inline-start: 0; }
}
@media (max-width: 767px) {
  .compliance-review { padding-inline: 14px; }
}
</style>
