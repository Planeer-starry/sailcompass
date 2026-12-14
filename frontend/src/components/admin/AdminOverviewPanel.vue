<template>
  <div class="admin-overview">
    <section class="bento-card overview-panel overview-summary" aria-labelledby="overview-admin-title">
      <header class="overview-heading">
        <div class="snapshot-heading">
          <h2 id="overview-admin-title">运营概览</h2>
          <p v-if="overview" class="snapshot-time">
            <template v-if="updatedAt">统计截至 <time :datetime="overview.updated_at">{{ updatedAt }}</time>（北京时间）</template>
            <template v-else>统计时间未提供</template>
          </p>
        </div>
        <button type="button" class="action-button overview-refresh" :aria-disabled="refreshing" @click="refresh">
          <AppIcon name="refresh" /> {{ refreshing ? '刷新中' : '刷新' }}
        </button>
      </header>
      <p class="visually-hidden" role="status">{{ refreshStatus }}</p>
      <p v-if="error && overview" class="snapshot-warning" role="alert">
        <AppIcon name="alert" /> 核心指标刷新失败，以下为上次读取的数据。
      </p>
      <p v-else-if="overview && missingMetrics" class="snapshot-warning">
        <AppIcon name="info" /> 部分指标暂不可用，已显示能读取的数据。
      </p>
      <ErrorState v-if="error && !overview" message="无法读取运营统计。" @retry="loadOverview" />
      <ul v-else class="overview-metrics" aria-label="平台核心指标" :aria-busy="loading">
        <li v-for="item in metrics" :key="item.key" :data-tone="item.key" :data-warning="item.warn">
          <dl>
            <dt><AppIcon :name="item.icon" />{{ item.label }}</dt>
            <dd>
              <Skeleton v-if="!overview" width="58px" height="32px" />
              <template v-else>{{ item.value?.toLocaleString('zh-CN') ?? '—' }}</template>
            </dd>
          </dl>
          <small v-if="overview">{{ item.note }}</small>
          <Skeleton v-else width="72%" height="12px" />
        </li>
      </ul>
    </section>

    <div class="overview-grid">
      <section class="bento-card overview-panel trend" aria-labelledby="admin-activity-title">
        <header class="overview-heading">
          <div><h2 id="admin-activity-title">平台任务趋势</h2><p>按北京时间自然日统计，不含演示任务</p></div>
          <div class="range-options" role="group" aria-label="任务统计周期">
            <button v-for="range in ranges" :key="range" type="button" :aria-pressed="days === range" @click="days = range">{{ range }} 天</button>
          </div>
        </header>
        <div v-if="seriesLoading" role="status" aria-label="正在加载任务趋势"><Skeleton height="210px" /></div>
        <ErrorState v-else-if="seriesError" message="无法读取平台任务趋势。" @retry="loadSeries" />
        <template v-else-if="activity">
          <p class="trend-summary" role="status">
            <span>近 {{ days }} 天共 <strong>{{ countLabel(activity.total) }}</strong></span>
            <span v-if="activity.total > 0">单日最高 <strong>{{ countLabel(activity.peak) }}</strong></span>
          </p>
          <AdminDailySeries v-if="activity.total > 0" :points="activity.points" :format="countLabel" whole-numbers empty="该周期暂无真实报告任务" />
          <div v-else class="trend-empty">
            <AppIcon name="bars" />
            <strong>该周期暂无真实报告任务</strong>
            <p>可以切换统计周期，查看其他日期的任务。</p>
          </div>
        </template>
      </section>

      <section class="bento-card overview-panel health" aria-labelledby="admin-health-title">
        <header class="overview-heading">
          <h2 id="admin-health-title">平台健康</h2>
          <RouterLink class="text-link" :to="{ name: 'AdminConsole', query: { section: 'models' } }">
            查看模型 <AppIcon name="arrow" />
          </RouterLink>
        </header>
        <dl class="health-list" :aria-busy="healthLoading">
          <div>
            <dt>平台 API</dt>
            <dd :data-status="health?.ok === true ? 'ok' : health?.ok === false ? 'warning' : 'unknown'">
              {{ healthLoading ? '检测中' : health?.ok === true ? '可响应' : health?.ok === false ? '响应异常' : '状态未知' }}
            </dd>
          </div>
          <div>
            <dt>AI 模型服务</dt>
            <dd>{{ healthLoading ? '检测中' : configuredModels !== null ? '已配置 ' + configuredModels + ' / 3' : '状态未知' }}</dd>
          </div>
          <div v-for="name in unmonitored" :key="name"><dt>{{ name }}</dt><dd class="not-monitored">未监控</dd></div>
        </dl>
        <p v-if="healthError" class="health-error">读取状态失败。<button type="button" class="text-link" @click="loadHealth">重试检测</button></p>
        <p v-else class="health-note"><AppIcon name="info" /> 模型配置数量不代表服务实时可用。</p>
      </section>

      <section class="bento-card overview-panel recent" aria-labelledby="admin-audit-preview">
        <header class="overview-heading">
          <h2 id="admin-audit-preview">最近管理活动</h2>
          <RouterLink class="text-link" :to="{ name: 'AdminConsole', query: { section: 'audit' } }">
            查看审计日志 <AppIcon name="arrow" />
          </RouterLink>
        </header>
        <Skeleton v-if="auditLoading" :count="3" height="29px" />
        <ErrorState v-else-if="auditError" message="无法读取最近操作。" @retry="loadAudit" />
        <EmptyState v-else-if="!audit?.items.length" title="暂无管理活动" />
        <ul v-else class="audit-preview">
          <li v-for="item in audit.items.slice(0, 5)" :key="item.id">
            <span class="metric-icon"><AppIcon name="report" /></span>
            <div><strong>{{ adminActionLabel(item.action) }}</strong><small>{{ item.actor }} · {{ item.target_id }}</small></div>
            <span class="audit-state" :data-status="item.outcome === 'success' ? 'ok' : item.outcome === 'rejected' ? 'warning' : 'unknown'">
              {{ item.outcome === 'success' ? '成功' : item.outcome === 'rejected' ? '已拒绝' : '结果未知' }}
            </span>
            <time :datetime="item.occurred_at">{{ adminTime(item.occurred_at) }}</time>
          </li>
        </ul>
      </section>

      <section class="bento-card overview-panel resources" aria-labelledby="admin-resources-title">
        <h2 id="admin-resources-title">管理资源</h2>
        <div class="resource-grid">
          <RouterLink class="resource-card" to="/settings/compliance-rules">
            <span class="metric-icon"><AppIcon name="shield" /></span>
            <span><strong>合规规则库</strong><small>{{ rulesSummary }}</small></span>
            <AppIcon name="chevron" />
          </RouterLink>
          <RouterLink class="resource-card" to="/settings/skills">
            <span class="metric-icon"><AppIcon name="book" /></span>
            <span><strong>项目 Skill</strong><small>{{ skillsSummary }}</small></span>
            <AppIcon name="chevron" />
          </RouterLink>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { ApiError } from '@/api/client'
import { getAdminOverview, getAdminTaskActivity, listAdmin, type AdminUsageDays } from '@/api/endpoints/admin'
import { getHealth } from '@/api/endpoints/health'
import { getRules } from '@/api/endpoints/complianceRules'
import { getSkills } from '@/api/endpoints/skills'
import AppIcon from '@/components/common/AppIcon.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import AdminDailySeries from './AdminDailySeries.vue'
import { adminActionLabel, adminTime } from './adminDisplay'
import { isAdminCount, modelCount, overviewMetrics, overviewTime, taskSeries } from './adminOverview'

const emit = defineEmits<{ denied: [status: 401 | 403] }>()
const ranges = [7, 30, 90] as const
const days = ref<AdminUsageDays>(7)

// A transient failure may retain the overview. Loss of admin access must unmount all admin data instead.
function adminRead<T>(read: (signal: AbortSignal) => Promise<T>) {
  return async (signal: AbortSignal) => {
    try {
      return await read(signal)
    } catch (cause) {
      if (!signal.aborted && cause instanceof ApiError && (cause.status === 401 || cause.status === 403)) {
        emit('denied', cause.status)
      }
      throw cause
    }
  }
}

const { data: overview, loading, error, load: loadOverview } = useDashboardResource(adminRead(async signal => {
  const result = await getAdminOverview(signal)
  if (!result || overviewMetrics(result).every(item => item.value === null)) throw new Error('Invalid admin overview')
  return result
}), { keepPreviousData: true })
const metrics = computed(() => overviewMetrics(overview.value))
const missingMetrics = computed(() => metrics.value.some(item => item.value === null))
const updatedAt = computed(() => overviewTime(overview.value?.updated_at))
const { data: activity, loading: seriesLoading, error: seriesError, load: loadSeries } = useDashboardResource(adminRead(async signal => {
  const period = days.value
  const result = await getAdminTaskActivity(period, signal)
  return taskSeries(result?.points, period)
}))
const { data: health, loading: healthLoading, error: healthError, load: loadHealth } = useDashboardResource(getHealth)
const { data: audit, loading: auditLoading, error: auditError, load: loadAudit } = useDashboardResource(adminRead(async signal => {
  const result = await listAdmin('audit', '', null, signal)
  if (!Array.isArray(result?.items) || result.items.some(item => !item || typeof item.action !== 'string')) {
    throw new Error('Invalid audit records')
  }
  return result
}))
const { data: rules, loading: rulesLoading, load: loadRules } = useDashboardResource(getRules)
const { data: skills, loading: skillsLoading, load: loadSkills } = useDashboardResource(getSkills)
const unmonitored = ['任务处理器', '数据库', '支付服务']
const configuredModels = computed(() => modelCount(health.value))
const rulesSummary = computed(() => {
  if (rulesLoading.value) return '正在读取规则'
  if (!Array.isArray(rules.value?.rules)) return '规则数量暂不可用'
  const permission = rules.value.can_edit === true ? '可管理' : rules.value.can_edit === false ? '只读' : '权限未知'
  return rules.value.rules.length.toLocaleString('zh-CN') + ' 条规则 · ' + permission
})
const skillsSummary = computed(() => {
  if (skillsLoading.value) return '正在读取技能'
  if (!isAdminCount(skills.value?.total)) return '技能数量暂不可用'
  const timestamp = overviewTime(skills.value.generated_at)
  return skills.value.total.toLocaleString('zh-CN') + ' 项' + (timestamp ? ' · ' + timestamp : '')
})
const countLabel = (value: number) => value.toLocaleString('zh-CN') + ' 份'
const refreshing = computed(() => [loading, seriesLoading, healthLoading, auditLoading, rulesLoading, skillsLoading].some(state => state.value))
const refreshStatus = computed(() => {
  if (loading.value) return overview.value ? '正在刷新运营概览' : '正在加载运营概览'
  if (error.value) return ''
  return missingMetrics.value ? '部分指标暂不可用' : '核心指标已更新'
})

function refresh(): void {
  if (refreshing.value) return
  void loadOverview()
  void loadHealth()
  void loadSeries()
  void loadAudit()
  void loadRules()
  void loadSkills()
}
onMounted(refresh)
watch(days, () => void loadSeries())
</script>

<style scoped src="./adminOverview.css"></style>
