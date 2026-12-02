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
      <li v-for="item in items" :key="item.source" class="bento-inset">
        <div class="check-heading">
          <AppIcon :name="STAGE_ICONS[item.source]" />
          <h3>{{ STAGE_LABELS[item.source] }}</h3>
          <span class="check-badge" :data-status="item.check?.status">
            {{ item.check ? statusLabels[item.check.status] : review?.state === 'stale' ? '待重新核验' : '待核验' }}
          </span>
        </div>
        <p>{{ item.check?.summary ?? scope[item.source] }}</p>
        <small v-if="item.check">核验第 {{ item.check.version }} 版</small>
      </li>
    </ol>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { ComplianceReview } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import { hasCurrentReview, REVIEW_SOURCES, STAGE_ICONS, STAGE_LABELS } from '@/data/reportWorkflow'

const props = defineProps<{ review?: ComplianceReview; running: boolean }>()
const scope = {
  product: '核对规格、卖点和认证是否有资料依据。',
  insight: '核对市场范围、数据来源和结论。',
  listing: '核对文案承诺、平台规则和风险用词。',
}
const statusLabels = { pass: '未发现风险', risk: '发现风险', manual_review: '需人工核验' }
const current = computed(() => hasCurrentReview(props.review))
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
.compliance-review { display: grid; gap: var(--sp-4); padding: var(--bento-padding); --bento-surface: var(--surface-glass); }
header, .check-heading { display: flex; align-items: center; gap: var(--sp-2); }
header { gap: var(--sp-3); }
h2, h3, p { margin: 0; overflow-wrap: anywhere; }
h2 { color: var(--c-ink); font-size: var(--fs-section); }
h3 { color: var(--c-ink); font-size: 14px; }
p, small { color: var(--c-ink-2); }
.review-emblem { display: grid; place-items: center; flex: none; width: 42px; aspect-ratio: 1; border-radius: var(--r-control); background: var(--c-selected); color: var(--c-primary); font-size: 19px; }
.review-checks { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); gap: var(--sp-2); list-style: none; margin: 0; padding: 0; }
li { display: grid; align-content: start; min-width: 0; gap: var(--sp-2); padding: var(--sp-3); }
.check-heading { flex-wrap: wrap; }
.check-heading .app-icon { color: var(--c-primary); }
.check-badge { padding: 2px 7px; border-radius: 99px; background: var(--c-selected); color: var(--c-primary); font-size: 12px; }
.check-badge[data-status="pass"] { background: var(--c-green-bg); color: var(--c-green); }
.check-badge[data-status="risk"], .check-badge[data-status="manual_review"] { background: var(--c-yellow-bg); color: var(--c-yellow); }
</style>
