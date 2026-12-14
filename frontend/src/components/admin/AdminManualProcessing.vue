<template>
  <section class="bento-card panel" aria-label="人工处理记录管理">
    <header><h2>人工处理记录</h2><p>选择近期报告，或用报告编号查找其他报告。历史核验项可以回看。</p></header>
    <form class="inputs" @submit.prevent="openReport(reportId)">
      <label>近期报告 <select class="field-control" :value="selectedTask" @change="openReport(($event.target as HTMLSelectElement).value)">
        <option value="">请选择报告</option><option v-for="entry in recent" :key="entry.id" :value="entry.id">{{ entry.product || entry.id }}</option>
      </select></label>
      <label>报告编号 <input v-model.trim="reportId" class="field-control" required maxlength="100" /></label>
      <button type="submit" class="action-button" :disabled="loading">查看报告风险项</button>
    </form>
    <p v-if="loading" role="status">正在读取报告…</p>
    <p v-if="error" class="error-text" role="alert">{{ error }}</p>
    <template v-if="report">
      <h3>{{ report.product || selectedTask }}</h3>
      <label v-if="report.rows.length">风险条目 <select v-model="selectedRow" class="field-control">
        <option v-for="item in report.rows" :key="item.row_key" :value="item.row_key">{{ item.item }} · {{ item.status ?? '待处理' }}{{ item.archived ? ' · 已归档' : '' }}</option>
      </select></label>
      <p v-else>该报告暂无合规条目。</p>
      <ManualProcessing v-if="selectedRow && activeRow" :key="selectedTask + '/' + selectedRow" :task-id="selectedTask"
        :row-key="selectedRow" :row-name="activeRow.item" @saved="refreshRowStatus($event.status)" />
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { processingReport, recentProcessingReports, type ProcessingStatus } from '@/api/endpoints/manualProcessing'
import ManualProcessing from '@/components/compliance/ManualProcessing.vue'

const recent = shallowRef<Awaited<ReturnType<typeof recentProcessingReports>>>([])
const report = shallowRef<Awaited<ReturnType<typeof processingReport>>>()
const reportId = ref('')
const selectedTask = ref('')
const selectedRow = ref('')
const activeRow = computed(() => report.value?.rows.find(row => row.row_key === selectedRow.value))
const loading = ref(false)
const error = ref('')
const listRequest = new AbortController()
let reportRequest: AbortController | undefined

onMounted(async () => {
  try { recent.value = await recentProcessingReports(listRequest.signal) }
  catch (cause) { if (!listRequest.signal.aborted) error.value = cause instanceof Error ? cause.message : '暂时无法读取近期报告。' }
})
onBeforeUnmount(() => { listRequest.abort(); reportRequest?.abort() })

function refreshRowStatus(status: ProcessingStatus) {
  if (!report.value) return
  report.value = { ...report.value, rows: report.value.rows.map(row => row.row_key === selectedRow.value ? { ...row, status } : row) }
}

async function openReport(id: string) {
  reportRequest?.abort()
  report.value = undefined
  selectedTask.value = id
  selectedRow.value = ''
  error.value = ''
  loading.value = Boolean(id)
  if (!id) return
  reportId.value = id
  const request = reportRequest = new AbortController()
  try {
    const result = await processingReport(id, request.signal)
    if (request.signal.aborted) return
    report.value = result
    selectedRow.value = result.rows[0]?.row_key ?? ''
  } catch (cause) { if (!request.signal.aborted) error.value = cause instanceof Error ? cause.message : '暂时无法读取报告。' }
  finally { if (reportRequest === request) loading.value = false }
}
</script>

<style scoped>
.panel { padding: var(--bento-padding); display: grid; gap: 14px; }
h2, h3, p { margin: 0; }
header p { margin-top: 5px; color: var(--c-ink-2); }
.inputs { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)) auto; gap: 10px; align-items: end; }
label { display: grid; gap: 4px; min-width: 0; }
.field-control { width: 100%; min-width: 0; }
.error-text { color: var(--c-red); }
@media (max-width: 660px) { .inputs { grid-template-columns: minmax(0, 1fr); } }
</style>
