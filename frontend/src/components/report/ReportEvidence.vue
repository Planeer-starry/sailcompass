<template>
  <div class="evidence">
    <p v-if="!findings.length && !sources.length">本报告未提供可追溯的来源记录。</p>
    <ul v-if="findings.length" class="evidence-list">
      <li v-for="(finding, index) in findings" :key="index">
        <strong>{{ labels[finding.dimension] || finding.dimension }}</strong>
        <span class="source-type">{{ findingType(finding) }}</span>
        <p>判断依据 · {{ finding.basis || '未记录' }}</p>
        <blockquote v-if="finding.quote">{{ finding.quote }}</blockquote>
        <p v-if="finding.action">复核建议 · {{ finding.action }}</p>
        <p v-if="showMissingSource">原始数据来源、获取时间及计算口径未提供。</p>
      </li>
    </ul>
    <ul v-if="sources.length" class="evidence-list" aria-label="规则来源">
      <li v-for="source in sources" :key="source.rule_id">
        <strong>{{ source.value }}</strong><span class="source-type">规则库核验引用</span>
        <p>
          <a v-if="evidenceUrl(source.source_url)" :href="evidenceUrl(source.source_url)" target="_blank" rel="noopener noreferrer">
            {{ source.source || '查看原始规则' }}
          </a>
          <span v-else>{{ source.source || '来源未记录' }}</span>
        </p>
        <p>来源核验时间 · {{ evidenceTime(source.collected_at) }}</p>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import { evidenceTime, evidenceUrl, type ReportFinding, type RuleEvidence } from '@/api/endpoints/reportExecution'

withDefaults(defineProps<{ findings?: ReportFinding[]; sources?: RuleEvidence[]; showMissingSource?: boolean }>(),
  { findings: () => [], sources: () => [] })

function findingType(finding: ReportFinding): string {
  if (finding.origin === 'rule' || finding.data_type === 'RULE_CHECK') return '规则对照'
  if (finding.origin === 'model') return '模型观察 · 待核实'
  return finding.data_type === 'AI_INFERENCE' ? 'AI 推断' : finding.data_type || '类型未标注'
}

const labels: Record<string, string> = {
  legal: '法规证据', platform: '平台政策', intellectual_property: '知识产权',
  content: '商品内容', data_reliability: '数据可信度', ai_safety: 'AI 输出安全',
}
</script>

<style scoped>
.evidence { font-size: var(--fs-body); color: var(--c-ink-2); overflow-wrap: anywhere; }
.evidence-list { display: grid; gap: 8px; margin: 8px 0 0; padding: 0; list-style: none; }
.evidence-list li { padding: 9px 12px; border: 1px solid var(--c-line); border-radius: var(--r-control); }
.evidence-list strong { color: var(--c-ink); }
.source-type { display: inline-block; margin-inline-start: 8px; font-size: 12px; color: var(--c-primary); }
.evidence p, blockquote { margin: 5px 0; }
blockquote { padding-inline-start: 9px; border-inline-start: 2px solid var(--c-primary); color: var(--c-ink); }
</style>

