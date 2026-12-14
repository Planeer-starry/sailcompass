<template>
  <div class="admin-overview">
    <section aria-labelledby="overview-admin-title">
      <header class="overview-heading">
        <div><h2 id="overview-admin-title">运营概览</h2><p v-if="overview">更新于 {{ adminTime(overview.updated_at) }}</p></div>
        <button type="button" class="action-button" :disabled="loading" @click="refresh"><AppIcon name="refresh" /> 刷新</button>
      </header>
      <ErrorState v-if="error" message="无法读取运营统计。" @retry="loadOverview" />
      <ul v-else class="overview-metrics" aria-label="平台核心指标" :aria-busy="loading">
        <li v-for="item in metrics" :key="item.key" class="bento-card" :data-tone="item.key">
          <span class="metric-icon"><AppIcon :name="item.icon" /></span>
          <dl><dt>{{ item.label }}</dt><dd><Skeleton v-if="loading" width="46px" height="24px" /><template v-else>{{ overview?.[item.key]?.toLocaleString('zh-CN') ?? '—' }}</template></dd></dl>
        </li>
      </ul>
    </section>

    <div class="overview-grid">
      <section class="bento-card overview-panel" aria-labelledby="admin-activity-title">
        <header class="overview-heading">
          <div><h2 id="admin-activity-title">平台任务趋势</h2><p>按北京时间统计真实报告创建数</p></div>
          <div class="range-options" role="group" aria-label="任务统计周期">
            <button v-for="range in ranges" :key="range" type="button" :aria-pressed="days === range" @click="days = range">{{ range }} 天</button>
          </div>
        </header>
        <Skeleton v-if="seriesLoading" height="174px" />
        <ErrorState v-else-if="seriesError" message="无法读取平台任务趋势。" @retry="loadSeries" />
        <AdminDailySeries v-else :points="points" :format="countLabel" whole-numbers empty="该周期暂无真实报告任务" />
      </section>
      <section class="bento-card overview-panel" aria-labelledby="admin-health-title">
        <header><h2 id="admin-health-title">平台健康</h2><p>服务信号与监控覆盖</p></header>
        <dl class="health-list">
          <div><dt>平台 API</dt><dd :data-available="health?.ok === true">{{ healthLoading ? '检测中' : health?.ok === true ? '可响应' : '状态未知' }}</dd></div>
          <div><dt>AI 模型服务</dt><dd>{{ health?.models ? `已配置 ${configuredModels} / 3` : '状态未知' }}</dd></div>
          <div v-for="name in unmonitored" :key="name"><dt>{{ name }}</dt><dd>未监控</dd></div>
        </dl>
        <p class="overview-note">模型配置状态仅表示部署已配置。</p>
      </section>
    </div>

    <section class="bento-card overview-panel" aria-labelledby="admin-audit-preview">
      <header class="overview-heading">
        <div><h2 id="admin-audit-preview">最近管理活动</h2><p>审计日志中的最新记录</p></div>
        <RouterLink class="action-button" :to="{ name: 'AdminConsole', query: { section: 'audit' } }">查看审计日志 <AppIcon name="arrow" /></RouterLink>
      </header>
      <Skeleton v-if="auditLoading" :count="3" height="29px" />
      <ErrorState v-else-if="auditError" message="无法读取最近操作。" @retry="loadAudit" />
      <EmptyState v-else-if="!audit?.items.length" title="暂无管理活动" />
      <ul v-else class="audit-preview">
        <li v-for="item in audit.items.slice(0, 5)" :key="item.id">
          <span class="metric-icon"><AppIcon name="report" /></span>
          <div><strong>{{ adminActionLabel(item.action) }}</strong><small>{{ item.actor }} · {{ item.target_id }}</small></div>
          <span class="audit-state" :data-available="item.outcome === 'success'">{{ item.outcome === 'success' ? '成功' : '已拒绝' }}</span>
          <time :datetime="item.occurred_at">{{ adminTime(item.occurred_at) }}</time>
        </li>
      </ul>
    </section>

    <section aria-labelledby="admin-resources-title">
      <h2 id="admin-resources-title">管理资源</h2>
      <div class="resource-grid">
        <RouterLink class="bento-card resource-card" to="/settings/compliance-rules">
          <span class="metric-icon"><AppIcon name="shield" /></span>
          <span><strong>合规规则库</strong><small>{{ rules ? `${rules.rules.length} 条规则 · ${rules.can_edit ? '可管理' : '只读'}` : rulesLoading ? '正在读取规则' : '查看及维护平台合规规则' }}</small></span>
          <AppIcon name="chevron" />
        </RouterLink>
        <RouterLink class="bento-card resource-card" to="/settings/skills">
          <span class="metric-icon"><AppIcon name="book" /></span>
          <span><strong>项目 Skill</strong><small>{{ skills ? `${skills.total} 项 · ${skills.generated_at ? '更新于 ' + adminTime(skills.generated_at) : '查看技能目录'}` : skillsLoading ? '正在读取技能' : '查看项目技能与生命周期' }}</small></span>
          <AppIcon name="chevron" />
        </RouterLink>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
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

const ranges = [7, 30, 90] as const
const days = ref<AdminUsageDays>(7)
const metrics = [
  { key: 'accounts', label: '账号总数', icon: 'user' },
  { key: 'active_pro', label: '有效专业版', icon: 'star' },
  { key: 'tasks_24h', label: '近 24 小时任务', icon: 'bars' },
  { key: 'failed_tasks_24h', label: '近 24 小时失败任务', icon: 'alert' },
] as const
const { data: overview, loading, error, load: loadOverview } = useDashboardResource(async signal => {
  const result = await getAdminOverview(signal)
  if (!metrics.every(({ key }) => Number.isSafeInteger(result?.[key]) && result[key] >= 0)) throw new Error('Invalid admin overview')
  return result
})
const { data: activity, loading: seriesLoading, error: seriesError, load: loadSeries } = useDashboardResource(async signal => {
  const result = await getAdminTaskActivity(days.value, signal)
  if (!Array.isArray(result?.points)) throw new Error('Invalid task activity')
  return result
})
const { data: health, loading: healthLoading, load: loadHealth } = useDashboardResource(getHealth)
const { data: audit, loading: auditLoading, error: auditError, load: loadAudit } = useDashboardResource(signal => listAdmin('audit', '', null, signal))
const { data: rules, loading: rulesLoading, load: loadRules } = useDashboardResource(getRules)
const { data: skills, loading: skillsLoading, load: loadSkills } = useDashboardResource(getSkills)
const unmonitored = ['任务处理器', '数据库', '支付服务']
const configuredModels = computed(() => Object.values(health.value?.models ?? {}).filter(model => model.configured).length)
const points = computed(() => {
  const rows = activity.value?.points ?? []
  return rows.some(row => row.count > 0) ? rows.map(row => ({ date: row.date, value: row.count })) : []
})
const countLabel = (value: number) => value.toLocaleString('zh-CN', { maximumFractionDigits: 1 }) + ' 份'
function refresh(): void { void loadOverview(); void loadHealth(); void loadSeries(); void loadAudit(); void loadRules(); void loadSkills() }
onMounted(refresh)
watch(days, () => void loadSeries())
</script>

<style scoped>
.admin-overview { display: grid; gap: var(--workspace-section-gap); min-width: 0; }
h2, p, ul, dl, dd { margin: 0; }
h2 { font-size: 18px; line-height: 1.4; }
p, dt, small, time { color: var(--glacier-readable); font-size: 13px; }
.overview-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; }
.overview-metrics, .overview-grid, .resource-grid { display: grid; gap: var(--bento-gap); min-width: 0; }
.overview-metrics { grid-template-columns: repeat(4, minmax(0, 1fr)); list-style: none; padding: 0; margin-top: 10px; }
.overview-metrics li, .resource-card { display: flex; align-items: center; gap: 12px; padding: var(--admin-panel-padding); min-width: 0; }
.overview-metrics dd { min-height: 34px; font-size: 30px; font-weight: 760; line-height: 1.15; font-variant-numeric: tabular-nums; }
.metric-icon { flex: none; width: 36px; height: 36px; display: grid; place-items: center; border-radius: 8px; color: var(--c-primary); background: var(--glacier-wash); }
[data-tone=failed_tasks_24h] .metric-icon { color: var(--c-red); background: var(--c-red-bg); }
.overview-grid { grid-template-columns: minmax(0, 2fr) minmax(250px, 1fr); }
.overview-panel { display: grid; align-content: start; gap: 14px; min-width: 0; padding: var(--admin-panel-padding); }
.overview-heading .action-button { border-radius: 8px; }
.health-list { display: grid; }
.health-list div { min-height: 36px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px; border-bottom: 1px solid var(--glacier-line); }
.health-list dd, .audit-state { border-radius: 5px; background: var(--glacier-page); color: var(--glacier-readable); padding: 1px 7px; font-size: 12px; font-weight: 650; }
[data-available=true] { color: var(--c-green) !important; background: var(--c-green-bg) !important; }
.overview-note { font-size: 12px; }
.range-options { display: flex; gap: 2px; padding: 3px; border: 1px solid var(--glacier-line); border-radius: 8px; background: var(--glacier-page); }
.range-options button { min-height: 34px; padding: 0 8px; border: 1px solid transparent; border-radius: 5px; color: var(--glacier-readable); background: transparent; font: inherit; font-size: 12px; cursor: pointer; }
.range-options button[aria-pressed=true], .range-options button:hover { background: white; border-color: var(--glacier-line); color: var(--glacier-ink); }
.audit-preview { padding: 0; list-style: none; }
.audit-preview li { display: grid; align-items: center; grid-template-columns: auto minmax(0, 1fr) auto auto; gap: 10px; padding: 9px 0; border-bottom: 1px solid var(--glacier-line); }
.audit-preview li:last-child { border: 0; }
.audit-preview small, .resource-card small { display: block; overflow-wrap: anywhere; }
.resource-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); margin-top: 10px; }
.resource-card { color: var(--glacier-ink); text-decoration: none; }
.resource-card > .app-icon { margin-inline-start: auto; }
.resource-card:hover { border-color: var(--glacier-deep); background: var(--glacier-page); }
@media (max-width: 850px) { .overview-grid { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 620px) {
  .overview-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .overview-metrics li { align-items: start; gap: 8px; padding: 12px; flex-direction: column; }
  .overview-metrics dd { font-size: 25px; }
  .resource-grid { grid-template-columns: minmax(0, 1fr); }
  .audit-preview li { grid-template-columns: auto minmax(0, 1fr) auto; }
  .audit-preview time { grid-column: 2 / -1; }
}
</style>
