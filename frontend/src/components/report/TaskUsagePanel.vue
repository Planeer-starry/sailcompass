<template>
  <details class="usage-panel" @toggle="open = ($event.currentTarget as HTMLDetailsElement).open">
    <summary><AppIcon name="cost" /> 模型成本统计</summary>
    <div class="usage-body" :aria-busy="loading">
      <p v-if="loading && !usage" role="status">正在读取统计…</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <template v-if="usage">
        <p v-if="usage.demo" class="usage-notice">演示模式 · 无真实模型计费</p>
        <dl class="usage-totals">
          <div><dt>模型调用</dt><dd>{{ usage.totals.calls }} 次</dd></div>
          <div><dt>输入 Token</dt><dd>{{ numberLabel(usage.totals.input_tokens) }}</dd></div>
          <div><dt>输出 Token</dt><dd>{{ numberLabel(usage.totals.output_tokens) }}</dd></div>
          <div><dt>已核算费用</dt><dd>{{ costLabel(usage.totals.costs) }}</dd></div>
        </dl>
        <p v-if="usage.totals.unpriced_calls" class="usage-notice">{{ usage.totals.unpriced_calls }} 次调用缺少可核算费用。</p>
        <ul v-if="usage.breakdown.length" class="usage-breakdown" aria-label="各段调用和费用">
          <li v-for="row in usage.breakdown" :key="row.section ?? 'other'">
            <strong>{{ row.section ? SECTION_LABELS[row.section] : '其他调用' }}</strong>
            <span>{{ row.calls }} 次 · {{ costLabel(row.costs) }}</span>
          </li>
        </ul>
      </template>
      <button v-if="!loading" type="button" class="usage-refresh" @click="load">{{ error ? '重新读取' : '刷新统计' }}</button>
    </div>
  </details>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { ApiError } from '@/api/client'
import { getTaskUsage, type CostAmount, type TaskUsage } from '@/api/endpoints/taskUsage'
import AppIcon from '@/components/common/AppIcon.vue'
import { SECTION_LABELS } from '@/composables/useTaskStream'

const props = defineProps<{ taskId: string; taskStatus: string }>()
const open = ref(false)
const loading = ref(false)
const error = ref('')
const usage = ref<TaskUsage | null>(null)
let controller: AbortController | undefined

const integerFormat = new Intl.NumberFormat('zh-CN')
const costFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 6, minimumFractionDigits: 2 })
const numberLabel = (value: number | null): string => value === null ? '未上报' : integerFormat.format(value)

function costLabel(costs: CostAmount[]): string {
  return costs.map(({ currency, amount_micros }) => `${currency} ${costFormat.format(amount_micros / 1_000_000)}`).join(' / ') || '暂无金额'
}

async function load(): Promise<void> {
  controller?.abort()
  const request = new AbortController()
  controller = request
  loading.value = true
  error.value = ''
  try {
    const response = await getTaskUsage(props.taskId, request.signal)
    if (controller !== request) return
    if (!response?.totals || !Array.isArray(response.totals.costs) || !Array.isArray(response.breakdown)) {
      throw new Error('Invalid usage')
    }
    usage.value = response
  } catch (cause) {
    if (controller !== request) return
    error.value = cause instanceof ApiError && [404, 501].includes(cause.status)
      ? '当前服务暂未提供这份报告的成本统计。'
      : '成本统计读取失败，请重试。'
  } finally {
    if (controller === request) loading.value = false
  }
}

watch([open, () => props.taskStatus], ([visible]) => {
  if (visible) void load()
})
onBeforeUnmount(() => { controller?.abort(); controller = undefined })
</script>

<style scoped>
.usage-panel {
  min-width: 0;
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
}

summary {
  margin: var(--sp-1);
  padding: 0 var(--sp-3);
  line-height: var(--h-control);
  cursor: pointer;
  font-weight: 700;
  border-radius: var(--r-control);
}

summary .app-icon { margin-inline: var(--sp-1); color: var(--c-primary); }
.usage-body { display: grid; gap: var(--sp-3); padding: 0 var(--sp-4) var(--sp-4); }
.usage-body p { margin: 0; color: var(--c-ink-2); }
.usage-body [role="alert"] { color: var(--c-red); }
.usage-totals { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(132px, 100%), 1fr)); gap: var(--sp-2); margin: 0; }
.usage-totals > div { min-width: 0; padding: var(--sp-2) var(--sp-3); background: var(--c-bg); border-radius: var(--r-control); }
.usage-totals dt { color: var(--c-ink-2); }
.usage-totals dd { margin: 0; font-weight: 700; overflow-wrap: anywhere; }
.usage-breakdown { display: grid; gap: var(--sp-1); padding: 0; margin: 0; list-style: none; }
.usage-breakdown li { display: flex; flex-wrap: wrap; justify-content: space-between; gap: var(--sp-2); padding: var(--sp-2) 0; border-bottom: 1px solid var(--c-line); }
.usage-breakdown span { min-width: 0; overflow-wrap: anywhere; color: var(--c-ink-2); }
.usage-refresh { justify-self: start; min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-primary); font: inherit; cursor: pointer; }
summary:focus-visible, .usage-refresh:focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
