<template>
  <section class="memory">
    <h2>商品记忆</h2>
    <p>资料随商品更新。手动保存的偏好与决策仅属于当前项目。</p>
    <p role="alert" v-if="error">{{ error }} <button type="button" class="action-button" :disabled="busy" @click="update()">重新读取</button></p>
    <p v-if="busy" role="status">正在同步商品记忆…</p>
    <p v-else-if="notice" role="status">{{ notice }}</p>
    <template v-if="snapshot">
      <details :open="!!editable.length">
        <summary>查看来源与记录（{{ snapshot.entries.length }}）</summary>
        <article v-for="entry in snapshot.entries" :key="entry.memory_id">
          <strong>{{ entry.label || entry.key }}</strong>
          <small>{{ sources[entry.source] || '来源未知' }} · {{ entry.recorded_at ? new Date(entry.recorded_at * 1000).toLocaleDateString() : '日期未知' }}</small>
          <p>{{ entry.text }}</p>
          <strong v-if="entry.stale || entry.status !== 'active'" class="warning">需复核，不作当前依据</strong>
          <button v-if="entry.editable" type="button" class="action-button" :disabled="busy" @click="remove(entry)">删除记忆</button>
        </article>
      </details>
      <form @submit.prevent="save">
        <select class="field-control" aria-label="记忆类型" v-model="kind">
          <option value="preference">偏好</option><option value="fact">事实</option>
          <option value="constraint">限制</option><option value="decision">决策</option>
        </select>
        <input class="field-control" v-model.trim="key" required aria-label="记忆名称" placeholder="名称，如包装要求" maxlength="40" />
        <textarea class="field-control" v-model.trim="text" required aria-label="记忆内容" placeholder="填写已确认的信息" :maxlength="snapshot.limits.max_text" />
        <button class="action-button" :disabled="busy || !key || !text">{{ duplicate ? '更新同名记忆' : '保存至项目' }}</button>
      </form>
    </template>
  </section>
</template>
<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import { get, post, del } from '@/api/client'
interface Entry {
  memory_id: string; label: string; kind: string; key: string; text: string; editable: boolean
  stale: boolean; status: string; source: string; recorded_at: number
}
interface Snapshot { project_id: string; entries: Entry[]; limits: { max_text: number } }
const props = defineProps<{ id: string }>()
const path = '/api/v1/projects/' + encodeURIComponent(props.id) + '/memory'
const sources: Record<string,string> = { user_input:'商品资料', user_confirmed:'人工确认', audit_repair:'审查修订' }
const snapshot = ref<Snapshot>()
const editable = computed(() => snapshot.value?.entries.filter(e => e.editable) || [])
const key = ref('')
const text = ref('')
const kind = ref('preference')
const duplicate = computed(() => editable.value.some(e => e.kind === kind.value && e.key === key.value))
const busy = ref(false)
const error = ref('')
const notice = ref('')
const request = new AbortController()
onUnmounted(() => request.abort())
async function update(action: 'load' | 'save' | 'delete' = 'load', id = '') {
  if (busy.value) return
  busy.value = true
  notice.value = error.value = ''
  const options = { signal: request.signal }
  try {
    const data = action === 'load' ? await get<Snapshot>(path, options)
      : action === 'delete' ? (await del<{ snapshot: Snapshot }>(path + '/' + encodeURIComponent(id), options)).snapshot
      : (await post<{ snapshot: Snapshot }>(path, { key:key.value, kind:kind.value, text:text.value }, options)).snapshot
    if (data.project_id !== props.id || !Array.isArray(data.entries)) throw new Error()
    snapshot.value = data
    if (action === 'save') { key.value = text.value = ''; notice.value = '项目记忆已保存' }
    if (action === 'delete') notice.value = '记忆已删除'
  } catch {
    error.value = '未确认同步结果，请重新读取后再操作。'
  } finally { busy.value = false }
}
function save() {
  if (!/^[a-zA-Z0-9_\u4e00-\u9fff-]{1,40}$/.test(key.value)) { error.value = '名称请使用中文、字母、数字、下划线或短横线。'; return }
  if (!duplicate.value || window.confirm('确认替换同类型的同名记忆？')) void update('save')
}
function remove(e: Entry) {
  if (e.editable && window.confirm('确认删除「' + e.key + '」？')) void update('delete', e.memory_id)
}
void update()
</script>
<style scoped>
.memory { margin-block: 16px; overflow-wrap:anywhere; }
form { display:grid; grid-template-columns: minmax(86px,1fr) minmax(0,3fr); gap: 8px; margin-top: 12px; }
form > * { min-width:0; }
textarea, button { grid-column:1/-1; }
button { justify-self: start; }
article { padding-block: 10px; border-bottom: 1px solid #dceaf1; }
summary { cursor:pointer; color:#286f9c; }
small { margin-left: 8px; color:#516e80; }
.warning, [role=alert] { color:#924015; }
</style>
