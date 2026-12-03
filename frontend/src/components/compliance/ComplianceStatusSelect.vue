<template>
  <FieldSelect :model-value="row.action_status" :options="options" :disabled="disabled"
    :label="`处理状态：${row.item || '未命名风险项'}`" :data-row-key="row.row_key"
    @update:model-value="changeStatus" />
</template>

<script setup lang="ts">
import type { ComplianceStatus } from '@/api/endpoints/compliance'
import type { ComplianceRow } from '@/api/endpoints/tasks'
import FieldSelect from '@/components/common/FieldSelect.vue'

const props = defineProps<{ row: ComplianceRow; disabled?: boolean }>()
const emit = defineEmits<{ 'change-status': [rowKey: string, status: ComplianceStatus] }>()
const statuses: readonly ComplianceStatus[] = ['待处理', '已整改', '不适用', '已确认']
const options = statuses.map((value) => ({ value, label: value }))

function changeStatus(value: string): void {
  const status = statuses.find((status) => status === value)
  if (status) emit('change-status', props.row.row_key, status)
}
</script>
