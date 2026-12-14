<script setup lang="ts">
/** 风险总览仪表盘：数值全部来自 GET /compliance/risks/statistics（不自行计算比率）。 */
import { computed } from 'vue'
import type { RiskStatistics } from '@/api/endpoints/complianceWorkflow'
import { PROCESSING_STATUSES, RISK_LEVELS } from '@/config/complianceStatus'
import { formatPercent, percentWidth } from '@/utils/complianceFormatter'

const props = defineProps<{ stats: RiskStatistics | null; loading: boolean; error: string }>()
const emit = defineEmits<{ retry: [] }>()

const stat = (key: string): number => {
  const s = props.stats as Record<string, unknown> | null
  const value = s ? s[key] : 0
  return typeof value === 'number' ? value : 0
}

const levelRows = computed(() => RISK_LEVELS.map((level) => ({
  ...level,
  count: props.stats?.by_level?.[level.value] ?? stat(level.statKey),
})))
const levelTotal = computed(() => levelRows.value.reduce((sum, row) => sum + row.count, 0))

const statusRows = computed(() => PROCESSING_STATUSES.map((meta) => ({
  ...meta,
  count: props.stats?.by_status?.[meta.value] ?? stat(meta.value),
})))
const statusTotal = computed(() => statusRows.value.reduce((sum, row) => sum + row.count, 0))

const levelStyle = (count: number) => ({ width: `${levelTotal.value ? (count / levelTotal.value) * 100 : 0}%` })
const statusStyle = (count: number) => ({ width: `${statusTotal.value ? Math.round((count / statusTotal.value) * 100) : 0}%` })
</script>

<template>
  <section class="cw-card cw-overview" aria-label="风险总览">
    <header class="cw-card-head">
      <div>
        <h3>风险总览</h3>
        <p>实时统计口径 · 处理率与复核通过率取自后端 statistics 接口</p>
      </div>
      <button type="button" class="cw-btn cw-btn--ghost" :disabled="loading" @click="emit('retry')">
        {{ loading ? '正在刷新…' : '刷新统计' }}
      </button>
    </header>

    <p v-if="loading && !stats" class="cw-state" role="status">正在读取风险统计…</p>
    <div v-else-if="error && !stats" class="cw-state cw-state--error" role="alert">
      <span>风险统计加载失败：{{ error }}</span>
      <button type="button" class="cw-btn cw-btn--ghost" @click="emit('retry')">重试</button>
    </div>
    <template v-else-if="stats">
      <p v-if="error" class="cw-inline-error" role="alert">刷新失败：{{ error }}（显示上次数据）</p>
      <div class="cw-kpis">
        <div class="cw-kpi cw-kpi--total">
          <span class="cw-kpi-label">风险总数</span>
          <strong class="cw-kpi-value">{{ stats.total }}</strong>
          <span class="cw-kpi-hint">本任务合规风险条目</span>
        </div>
        <div v-for="level in levelRows" :key="level.value" class="cw-kpi" :data-tone="level.tone">
          <span class="cw-kpi-label">{{ level.label }} <em>{{ level.value }}</em></span>
          <strong class="cw-kpi-value">{{ level.count }}</strong>
          <span class="cw-kpi-hint">统计字段 {{ level.statKey }}</span>
        </div>
      </div>

      <div class="cw-rates">
        <div class="cw-rate">
          <div class="cw-rate-head">
            <span>整改处理率 <small>processing_rate</small></span>
            <strong>{{ formatPercent(stats.processing_rate) }}</strong>
          </div>
          <div class="cw-bar" role="progressbar" :aria-valuenow="Math.round(percentWidth(stats.processing_rate))" aria-valuemin="0" aria-valuemax="100" aria-label="整改处理率">
            <i class="cw-bar-fill cw-bar-fill--blue" :style="{ width: percentWidth(stats.processing_rate) + '%' }" />
          </div>
        </div>
        <div class="cw-rate">
          <div class="cw-rate-head">
            <span>人工复核通过率 <small>review_pass_rate</small></span>
            <strong>{{ formatPercent(stats.review_pass_rate) }}</strong>
          </div>
          <div class="cw-bar" role="progressbar" :aria-valuenow="Math.round(percentWidth(stats.review_pass_rate))" aria-valuemin="0" aria-valuemax="100" aria-label="人工复核通过率">
            <i class="cw-bar-fill cw-bar-fill--green" :style="{ width: percentWidth(stats.review_pass_rate) + '%' }" />
          </div>
        </div>
      </div>

      <div class="cw-charts">
        <div class="cw-chart">
          <h4>风险等级分布</h4>
          <div class="cw-stack" role="img" :aria-label="`风险等级分布：红 ${levelRows[0]?.count ?? 0}，黄 ${levelRows[1]?.count ?? 0}，绿 ${levelRows[2]?.count ?? 0}`">
            <i v-for="level in levelRows" :key="level.value" class="cw-stack-seg" :data-tone="level.tone" :style="levelStyle(level.count)" :title="`${level.label} ${level.count}`" />
            <span v-if="!levelTotal" class="cw-stack-empty">暂无数据</span>
          </div>
          <ul class="cw-legend">
            <li v-for="level in levelRows" :key="level.value">
              <i :data-tone="level.tone" />{{ level.label }}（{{ level.value }}）<strong>{{ level.count }}</strong>
            </li>
          </ul>
        </div>
        <div class="cw-chart">
          <h4>风险状态分布</h4>
          <ul class="cw-status-bars">
            <li v-for="row in statusRows" :key="row.value">
              <span class="cw-status-name"><i :data-tone="row.tone" />{{ row.label }}</span>
              <span class="cw-status-track"><i :data-tone="row.tone" :style="statusStyle(row.count)" /></span>
              <strong class="cw-status-count">{{ row.count }}</strong>
            </li>
          </ul>
        </div>
      </div>

      <ul class="cw-status-chips" aria-label="七状态计数">
        <li v-for="row in statusRows" :key="row.value" :data-tone="row.tone">
          <span>{{ row.label }}</span><strong>{{ row.count }}</strong>
        </li>
      </ul>
    </template>
    <p v-else class="cw-state">暂无统计数据。</p>
  </section>
</template>
