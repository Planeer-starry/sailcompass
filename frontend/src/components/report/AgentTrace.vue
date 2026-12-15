<template>
  <details class="agent-trace" @toggle="toggle">
    <summary>执行追踪与工具调用</summary>
    <p role="status" v-if="pending">正在读取执行记录…</p>
    <p v-else-if="failed" role="alert">未能获取执行追踪。</p>
    <template v-else-if="trace">
      <p>Trace ID · {{ trace.trace_id }}<br>步骤和调用标识由服务端根据执行记录归纳，不代表额外模型调用。</p>
      <p>{{ trace.review_state === 'stale' ? '正文已变更，需复审' : trace.review_state === 'current' ? '已关联当前版本审查' : '暂无当前版本审查' }}</p>
      <p v-if="!trace.steps.length && !trace.tool_calls.length">暂无执行明细</p>
      <details v-for="step in trace.steps" :key="step.step_id">
        <summary>{{ step.agent_name }} · {{ step.phase }} · {{ states[step.status] || '未知' }}</summary>
        <p>Step ID · {{ step.step_id }}<br>开始 {{ evidenceTime(step.started_at) }} · 重试 {{ step.attempt }} 次
          <span v-if="step.output_version"> · 输出 v{{ step.output_version }}</span></p>
      </details>
      <details v-for="call in trace.tool_calls" :key="call.tool_call_id">
        <summary>{{ call.tool_name }} · {{ states[call.status] || '未知' }} · {{ call.duration_ms == null ? '耗时未知' : call.duration_ms + ' ms' }}</summary>
        <p>Tool Call ID · {{ call.tool_call_id }}</p>
        <p v-if="call.result_reference">结果引用 · {{ call.result_reference }}</p>
        <p v-if="call.error_code" role="alert">{{ call.error_code }}</p>
      </details>
    </template>
    <button type="button" class="action-button" :disabled="pending" @click="load">刷新追踪</button>
  </details>
</template>
<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import { get } from '@/api/client'
import { evidenceTime } from '@/api/endpoints/reportExecution'
interface Trace {
  task_id: string; trace_id: string; review_state: string
  steps: { step_id:string; agent_name:string; phase:string; status:string; attempt:number; started_at:number; output_version?:number }[]
  tool_calls: { tool_call_id:string; tool_name:string; status:string; duration_ms?:number; result_reference?:string; error_code?:string }[]
}
const props = defineProps<{ id:string }>()
const states: Record<string,string> = { completed:'已完成', running:'执行中', failed:'失败', cancelled:'取消', rejected:'拒绝' }
const trace = ref<Trace>()
const pending = ref(false)
const failed = ref(false)
const abort = new AbortController()
function toggle(event: Event) {
  if ((event.currentTarget as HTMLDetailsElement).open) void load()
}
async function load() {
  if (pending.value) return
  pending.value = true
  failed.value = false
  try {
    const result = await get<Trace>('/api/v1/agent/tasks/' + encodeURIComponent(props.id) + '/trace', { signal:abort.signal })
    if (result.task_id !== props.id || !Array.isArray(result.steps) || !Array.isArray(result.tool_calls)) throw new Error()
    trace.value = result
  } catch { failed.value = true }
  finally { pending.value = false }
}
onUnmounted(() => abort.abort())
</script>
<style scoped>
.agent-trace { border-top:1px solid #dceaf1; padding-top:12px; overflow-wrap:anywhere; }
summary { cursor:pointer; color:#286f9c; padding:6px 0; }
details details { padding-left:12px; }
p { font-size:14px; margin:6px 0; }
</style>
