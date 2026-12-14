<script setup lang="ts">
/** AI 整改助手：POST /compliance/risks/{id}/suggest-remediation（只读建议，不改风险状态）。 */
import { ref } from 'vue'
import { ApiError } from '@/api/client'
import { suggestRemediation, type AiSuggestion } from '@/api/endpoints/complianceWorkflow'
import { copyText, errorText } from '@/utils/complianceFormatter'

const props = defineProps<{ taskId: string; riskId: string }>()
const emit = defineEmits<{ apply: [suggestion: AiSuggestion] }>()

const useAi = ref(true)
const loading = ref(false)
const error = ref('')
const notice = ref('')
const suggestion = ref<AiSuggestion | null>(null)

async function generate(): Promise<void> {
  if (loading.value) return
  loading.value = true
  error.value = ''
  notice.value = ''
  try {
    suggestion.value = await suggestRemediation(props.taskId, props.riskId, useAi.value)
  } catch (cause) {
    if (cause instanceof ApiError) {
      if (cause.status === 401) error.value = '登录已失效，请重新登录。'
      else if (cause.status === 403) error.value = '当前账号无权获取整改建议。'
      else if (cause.status === 404) error.value = '风险不存在或无权访问。'
      else if (cause.status === 503) error.value = '模型暂不可用，请稍后再试或勾选「使用规则建议回退」。'
      else error.value = cause.message || '生成整改建议失败'
    } else {
      error.value = errorText(cause, '生成整改建议失败')
    }
  } finally {
    loading.value = false
  }
}

function suggestionText(item: AiSuggestion): string {
  const lines: string[] = []
  lines.push(`风险：${item.risk_item || ''}`)
  lines.push(`风险原因：${item.root_cause || ''}`)
  lines.push('整改步骤：')
  ;(item.remediation_steps || []).forEach((step, index) => lines.push(`${index + 1}. ${step}`))
  if (item.required_documents?.length) {
    lines.push('所需文件：')
    item.required_documents.forEach((doc) => lines.push(`- ${doc}`))
  }
  if (item.suggested_listing_changes?.length) {
    lines.push('Listing 修改建议：')
    item.suggested_listing_changes.forEach((change) => lines.push(`- ${change}`))
  }
  if (item.verification_requirements?.length) {
    lines.push('复核要求：')
    item.verification_requirements.forEach((req) => lines.push(`- ${req}`))
  }
  if (item.limitations?.length) {
    lines.push('使用限制：')
    item.limitations.forEach((limit) => lines.push(`- ${limit}`))
  }
  lines.push(`来源：${item.source === 'ai' ? 'AI 生成' : '规则建议'}${item.demo ? '（demo 回退）' : ''}`)
  return lines.join('\n')
}

async function copySuggestion(): Promise<void> {
  if (!suggestion.value) return
  notice.value = (await copyText(suggestionText(suggestion.value))) ? '整改建议已复制到剪贴板。' : '复制失败，请手动选择文本复制。'
}

async function copyDocuments(): Promise<void> {
  if (!suggestion.value) return
  const docs = suggestion.value.required_documents || []
  if (!docs.length) { notice.value = '本次建议未列出所需文件。'; return }
  const text = ['资料清单（来自合规整改建议）：', ...docs.map((doc, index) => `${index + 1}. ${doc}`)].join('\n')
  notice.value = (await copyText(text)) ? '资料清单已生成并复制到剪贴板。' : '复制失败，请手动选择文本复制。'
}

function applyToRemediation(): void {
  if (suggestion.value) emit('apply', suggestion.value)
}
</script>

<template>
  <section class="cw-ai" aria-label="AI 整改助手">
    <header class="cw-ai-head">
      <div>
        <h4>AI 整改助手</h4>
        <p>根据风险依据与已有证据给出整改建议 · 仅供参考，不会自动改变风险状态</p>
      </div>
      <div class="cw-ai-actions">
        <label class="cw-check"><input v-model="useAi" type="checkbox" /> 使用 AI 模型</label>
        <button type="button" class="cw-btn cw-btn--primary" :disabled="loading" @click="generate">
          {{ loading ? '正在生成建议…' : suggestion ? '重新生成建议' : '生成整改建议' }}
        </button>
      </div>
    </header>
    <p v-if="error" class="cw-inline-error" role="alert">{{ error }}</p>
    <p v-if="notice" class="cw-inline-success" role="status">{{ notice }}</p>
    <div v-if="suggestion" class="cw-ai-body">
      <div class="cw-ai-tags">
        <span class="cw-badge" :data-tone="suggestion.source === 'ai' ? 'accent' : 'warn'">{{ suggestion.source === 'ai' ? 'AI 生成' : '规则建议' }}</span>
        <span class="cw-badge" :data-tone="suggestion.demo ? 'warn' : 'good'">{{ suggestion.demo ? 'demo · 规则回退结果' : '真实模型结果' }}</span>
        <span class="cw-muted">source={{ suggestion.source }} · demo={{ suggestion.demo }}</span>
      </div>
      <p v-if="suggestion.demo" class="cw-inline-note" role="status">当前为规则建议回退结果（demo=true，未调用模型生成）。</p>
      <dl class="cw-ai-fields">
        <div class="cw-ai-wide"><dt>风险原因</dt><dd>{{ suggestion.root_cause || '—' }}</dd></div>
        <div class="cw-ai-wide">
          <dt>整改步骤</dt>
          <dd><ol v-if="suggestion.remediation_steps?.length" class="cw-ai-steps"><li v-for="(step, index) in suggestion.remediation_steps" :key="index">{{ step }}</li></ol><span v-else>—</span></dd>
        </div>
        <div><dt>所需文件</dt><dd><ul v-if="suggestion.required_documents?.length"><li v-for="(doc, index) in suggestion.required_documents" :key="index">{{ doc }}</li></ul><span v-else>—</span></dd></div>
        <div><dt>Listing 修改建议</dt><dd><ul v-if="suggestion.suggested_listing_changes?.length"><li v-for="(change, index) in suggestion.suggested_listing_changes" :key="index">{{ change }}</li></ul><span v-else>—</span></dd></div>
        <div><dt>复核要求</dt><dd><ul v-if="suggestion.verification_requirements?.length"><li v-for="(req, index) in suggestion.verification_requirements" :key="index">{{ req }}</li></ul><span v-else>—</span></dd></div>
        <div><dt>使用限制</dt><dd><ul v-if="suggestion.limitations?.length"><li v-for="(limit, index) in suggestion.limitations" :key="index">{{ limit }}</li></ul><span v-else>—</span></dd></div>
      </dl>
      <div class="cw-ai-buttons">
        <button type="button" class="cw-btn cw-btn--ghost" @click="copySuggestion">复制建议</button>
        <button type="button" class="cw-btn cw-btn--ghost" @click="copyDocuments">生成资料清单</button>
        <button type="button" class="cw-btn cw-btn--ghost" @click="applyToRemediation">按建议创建整改任务</button>
      </div>
    </div>
    <p v-else-if="!loading" class="cw-muted">尚未生成建议。点击「生成整改建议」获取风险原因、整改步骤、所需文件与复核要求。</p>
  </section>
</template>
