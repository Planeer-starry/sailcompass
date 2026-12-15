<template>
  <section v-if="busy || result || issue" class="inquiry" ref="panel" tabindex="-1">
    <strong role="status">{{ busy ? '正在请求模型' : result ? modes[result.mode] || '未知模式' : '工具查询' }}</strong>
    <p>{{ submitted }}</p>
    <p v-if="issue" role="alert">{{ issue }}</p>
    <template v-if="result">
      <p v-if="!result.available">当前环境未启用原生工具调用，请使用任务计划。</p>
      <p v-else-if="!result.tool_calls.length">没有工具执行记录</p>
      <details v-for="call in result.tool_calls" :key="call.tool_call_id" open>
        <summary>{{ tools[call.tool_name] || '未识别工具' }} · {{ status[call.status] || '状态未知' }}</summary>
        <small>{{ call.tool_name }} <span v-if="call.duration_ms != null"> · {{ call.duration_ms }} ms</span></small>
        <p v-if="call.error_code" role="alert">{{ call.error_code }}</p>
        <p v-if="call.arguments?.query">关键词 · {{ call.arguments.query }}</p>
        <template v-if="call.status === 'completed' && call.result">
          <p v-if="call.tool_name === 'inventory_coverage'">在库 {{ call.arguments.on_hand }} 件，日销 {{ call.arguments.daily_sales }} 件<br>
            {{ call.result.coverage_days == null ? '数据不足，无法计算覆盖期' : '可售 ' + call.result.coverage_days + ' 天' }}</p>
          <p v-if="call.tool_name === 'read_product_context'">{{ [call.result.product, call.result.market, call.result.platform].filter(Boolean).join(' · ') }}</p>
          <p v-if="call.tool_name === 'compliance_risk_query'">{{ call.result.review_state === 'stale' ? '正文已更新，请重新审查' :
            call.result.audit_status && call.result.review_state === 'current' ? call.result.audit_status + ' · 发现 ' + (call.result.findings_count ?? '未知') + ' 项' : '尚无有效审查记录' }}</p>
          <p v-if="call.result.result_reference">{{ call.result.result_reference }}</p>
          <p v-if="call.tool_name === 'evidence_read' && !call.result.citations?.length">没有匹配依据</p>
          <p v-for="source in call.result.citations" :key="source.chunk_id">{{ source.name }} · {{ source.excerpt }}</p>
        </template>
      </details>
      <p v-if="result.final_text && result.available && result.tool_calls.every(c => c.status === 'completed' && c.tool_name !== 'compliance_risk_query')">
        模型解读，非核验结论<br>{{ result.final_text }}</p>
      <p v-else-if="result.available && !result.final_text">未收到完整模型答复，请核对上方记录。</p>
    </template>
  </section>
</template>
<script setup lang="ts">
import { nextTick, onUnmounted, ref } from 'vue'
import { askTools, type ToolResponse } from '@/api/endpoints/planner'
const props = defineProps<{ projectId: string; product: string; intent: string }>()
const modes: Record<string,string> = { native_tool_calling:'原生模型调用', structured_fallback:'兼容模式', deterministic_planner:'确定性规划' }
const status: Record<string,string> = { completed:'已执行', failed:'失败', rejected:'已拒绝' }
const tools: Record<string,string> = { inventory_coverage:'计算库存覆盖', read_product_context:'读取商品资料', evidence_read:'检索依据', compliance_risk_query:'查询风险', listing_generate:'生成 Listing', compliance_review:'独立审查' }
const result = ref<ToolResponse>()
const panel = ref<HTMLElement>()
const issue = ref('')
const submitted = ref('')
const busy = ref(false)
const abort = new AbortController()
function clear() { if (!busy.value) { result.value = undefined; issue.value = '' } }
async function query() {
  if (busy.value || !props.intent || !props.product) return
  if (!window.confirm('查询「' + props.product + '」：' + props.intent + '\n将向配置的模型发送问题和所需商品资料，可能产生调用费用。仅允许读取和计算，确认继续？')) return
  clear()
  submitted.value = props.intent
  busy.value = true
  void nextTick(() => panel.value?.focus())
  const controller = new AbortController()
  const stop = () => controller.abort()
  abort.signal.addEventListener('abort', stop)
  const deadline = setTimeout(stop, 90000)
  try {
    const data = await askTools(props.projectId, submitted.value, Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-'), controller.signal)
    if (data.project_id && data.project_id !== props.projectId) throw new Error()
    result.value = data
  } catch {
    issue.value = '未能确认模型查询结果，未自动重试。请检查模型配置与连接。'
  } finally {
    clearTimeout(deadline)
    abort.signal.removeEventListener('abort', stop)
    busy.value = false
  }
}
onUnmounted(() => abort.abort())
defineExpose({ busy, query, clear })
</script>
<style scoped>
.inquiry { padding: 12px; background: white; border: 1px solid #dceaf1; border-radius: 12px; overflow-wrap: anywhere; font-size: 14px; }
details { border-top: 1px solid #dceaf1; padding: 8px 0; }
summary { color: #286f9c; cursor: pointer; }
p { margin: 6px 0; white-space: pre-wrap; }
[role=alert] { color: #a83843; }
</style>
