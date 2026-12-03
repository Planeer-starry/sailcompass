<template>
  <section class="usage-panel bento-card" aria-labelledby="admin-usage-title">
    <header class="usage-header">
      <div>
        <h2 id="admin-usage-title">模型用量与成本</h2>
        <p>按日期、账号和能力查看平台模型调用。</p>
      </div>
      <button type="button" class="action-button" :disabled="loading" @click="load">
        <AppIcon name="refresh" /> 刷新统计
      </button>
    </header>
    <div class="usage-periods" role="group" aria-label="统计周期">
      <button v-for="period in periods" :key="period" type="button" class="action-button nav-underlined"
        :aria-pressed="days === period" @click="days = period">
        <span class="nav-underline">近 {{ period }} 天</span>
      </button>
    </div>
    <LoadingState v-if="loading" text="正在读取模型统计…" />
    <ErrorState v-else-if="error" :message="error" @retry="load" />
    <template v-else-if="usage">
      <p>统计周期 {{ usage.range.from }} 至 {{ usage.range.to }}（北京时间）</p>
      <EmptyState v-if="usage.demo" title="暂无真实计费数据" desc="有真实调用记录后，可按所选周期查看用量与成本。" />
      <template v-else>
        <dl class="usage-metrics">
          <div class="bento-inset"><dt>模型调用</dt><dd>{{ count(usage.totals.calls) }}</dd></div>
          <div class="bento-inset"><dt>输入 Token</dt><dd>{{ count(usage.totals.input_tokens) }}</dd></div>
          <div class="bento-inset"><dt>输出 Token</dt><dd>{{ count(usage.totals.output_tokens) }}</dd></div>
          <div class="bento-inset"><dt>已核算费用</dt><dd>{{ money(usage.totals.costs) }}</dd></div>
        </dl>
        <p v-if="usage.totals.unpriced_calls" class="usage-notice" role="note">
          {{ count(usage.totals.unpriced_calls) }} 次调用暂无可核算费用。
        </p>
        <details v-for="group in groups" :key="group.id" class="bento-inset usage-group" :open="group.id === 'date'">
          <summary>{{ group.title }}</summary>
          <p v-if="!group.rows.length">暂无记录</p>
          <div v-else tabindex="0" role="region" :aria-label="group.title" class="usage-table">
            <table>
              <thead><tr>
                <th scope="col">{{ group.column }}</th><th scope="col">调用次数</th>
                <th scope="col">输入 Token</th><th scope="col">输出 Token</th>
                <th v-if="group.id !== 'capability'" scope="col">已核算费用</th>
              </tr></thead>
              <tbody><tr v-for="row in group.rows" :key="row.id">
                <th scope="row">{{ row.label }}</th><td>{{ count(row.calls) }}</td>
                <td>{{ count(row.input_tokens) }}</td><td>{{ count(row.output_tokens) }}</td>
                <td v-if="'costs' in row">{{ money(row.costs) }}</td>
              </tr></tbody>
            </table>
          </div>
        </details>
      </template>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ApiError } from '@/api/client'
import { getAdminUsage, type AdminUsage, type AdminUsageDays } from '@/api/endpoints/admin'
import type { CostAmount } from '@/api/endpoints/taskUsage'
import AppIcon from '@/components/common/AppIcon.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import LoadingState from '@/components/common/LoadingState.vue'

const periods = [7, 30, 90] as const
const days = ref<AdminUsageDays>(7)
const usage = ref<AdminUsage>()
const loading = ref(false)
const error = ref('')
let controller: AbortController | undefined

const integerFormat = new Intl.NumberFormat('zh-CN')
const amountFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 6, minimumFractionDigits: 2 })
const count = (value: number | null): string => value === null ? '未上报' : integerFormat.format(value)
const money = (costs: CostAmount[]): string => costs
  .map(({ currency, amount_micros }) => currency + ' ' + amountFormat.format(amount_micros / 1_000_000))
  .join(' / ') || '暂无金额'

const labels = { text: '文本', vision: '识图', image: '生图', other: '其他' }
const groups = computed(() => [
  { id: 'date', title: '每日用量', column: '日期',
    rows: (usage.value?.by_day ?? []).map(row => ({ ...row, id: row.date, label: row.date })) },
  { id: 'user', title: '账号用量（调用前 20 名）', column: '账号',
    rows: (usage.value?.by_user ?? []).map(row => ({ ...row, id: row.user_id, label: row.username ?? row.user_id })) },
  { id: 'capability', title: '各能力用量', column: '能力',
    rows: (usage.value?.by_capability ?? []).map(row => ({ ...row, id: row.capability, label: labels[row.capability] })) },
])

async function load(): Promise<void> {
  controller?.abort()
  const request = new AbortController()
  controller = request
  loading.value = true
  error.value = ''
  try {
    const result = await getAdminUsage(days.value, request.signal)
    if (!result?.range || !Array.isArray(result.totals?.costs) || !Array.isArray(result.by_day)
      || !Array.isArray(result.by_user) || !Array.isArray(result.by_capability)) throw new Error('Invalid admin usage')
    if (!request.signal.aborted) usage.value = result
  } catch (cause) {
    if (request.signal.aborted) return
    error.value = cause instanceof ApiError && [404, 501].includes(cause.status)
      ? '平台用量接口尚未接通。' : '模型统计读取失败，请重试。'
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

watch(days, load, { immediate: true })
onBeforeUnmount(() => controller?.abort())
</script>

<style scoped>
.usage-panel { display: grid; gap: var(--sp-4); min-width: 0; padding: var(--bento-padding); }
.usage-header, .usage-periods { display: flex; flex-wrap: wrap; align-items: start; gap: var(--sp-2); }
.usage-header { justify-content: space-between; }
.usage-periods [aria-pressed="true"] { background: var(--c-selected); border-color: var(--c-primary); }
h2, p, dl, dd { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); }
p, dt { color: var(--c-ink-2); }
.usage-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 11rem), 1fr)); gap: var(--sp-3); }
.usage-metrics div, .usage-group { min-width: 0; padding: var(--sp-3); }
.usage-metrics dd { font-size: 1.2rem; font-weight: 750; font-variant-numeric: tabular-nums; }
.usage-notice { color: var(--c-ink-2); }
.usage-group summary { cursor: pointer; font-weight: 700; }
.usage-table { overflow-x: auto; margin-top: var(--sp-2); }
table { width: 100%; min-width: 28rem; border-collapse: collapse; }
th, td { padding: var(--sp-2); border-bottom: 1px solid var(--c-line); text-align: start; overflow-wrap: anywhere; }
@media (prefers-reduced-motion: no-preference) { .usage-panel { animation: panel-arrival var(--motion-enter); } }
</style>
