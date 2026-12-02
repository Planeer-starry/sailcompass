<template>
  <section class="home">
    <header class="hero">
      <div class="hero-copy">
        <h1>出海运营工作台</h1>
        <p>查看市场趋势、审阅报告，或从一份产品资料开始分析。</p>
        <RouterLink class="hero-action" to="/report">新建出海报告 <AppIcon name="arrow" /></RouterLink>
      </div>
    </header>

    <nav class="report-entries" aria-label="产品报告工具">
      <RouterLink v-for="item in reportEntries" :key="item.to" :to="item.to">
        <AppIcon :name="item.icon" /><strong>{{ item.label }}</strong>
      </RouterLink>
    </nav>

    <DashboardOverview />

    <div class="home-grid">
      <ActivityFeed />
      <aside class="next-actions" aria-label="策略和专业版">
        <section class="strategy">
          <AppIcon name="insight" />
          <h2>低成本选品策略</h2>
          <p>查看推荐和验证清单，从需求、成本和竞争情况筛选商品。</p>
          <RouterLink to="/strategies">查看选品策略 <AppIcon name="arrow" /></RouterLink>
        </section>
        <section class="plans">
          <AppIcon name="spark" />
          <div><h2>专业版</h2><p>查看套餐能力和升级方式。</p></div>
          <RouterLink to="/plans">查看专业版 <AppIcon name="arrow" /></RouterLink>
        </section>
      </aside>
    </div>

    <section class="fill-section" aria-labelledby="home-fill-title">
      <h2 id="home-fill-title">选择填表方式</h2>
      <div class="fill-links">
        <RouterLink v-for="entry in FILL_ENTRIES" :key="entry.key"
          :to="{ path: '/report', query: entry.key === 'manual' ? {} : { mode: entry.key } }">
          <AppIcon :name="entry.icon" /><div><strong>{{ entry.title }}</strong><p>{{ entry.description }}</p></div>
          <AppIcon name="arrow" />
        </RouterLink>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import DashboardOverview from '@/components/dashboard/DashboardOverview.vue'
import ActivityFeed from '@/components/dashboard/ActivityFeed.vue'
import { FILL_ENTRIES } from '@/components/workbench/fillEntries'
import { reportEntries } from '@/data/dashboard'
</script>

<style scoped>
.home { display: grid; gap: var(--sp-6); min-width: 0; }
.hero {
  display: grid;
  min-height: clamp(190px, 24vw, 286px);
  align-items: center;
  padding: clamp(20px, 4vw, 52px);
  overflow: hidden;
  border-radius: 22px;
  background: linear-gradient(90deg, rgb(4 11 32 / 91%), rgb(4 11 32 / 62%) 48%, transparent 90%),
    #081229 url('../assets/compass-hero.webp') center / cover no-repeat;
  box-shadow: 0 16px 32px rgb(22 34 81 / 12%);
}
h1, h2, p { margin: 0; overflow-wrap: anywhere; }
.hero h1 { color: #fff; font-size: clamp(29px, 4vw, 56px); font-weight: 800; line-height: 1.2; }
.hero p { max-width: 36rem; margin: var(--sp-2) 0 var(--sp-4); color: #d9e3fa; }
.hero-action { display: inline-flex; min-height: var(--h-control); align-items: center; gap: var(--sp-2); padding-inline: var(--sp-3); border-radius: var(--r-control); background: #c2d3ff; color: #101b43; font-weight: 750; text-decoration: none; }
.hero-action:hover { background: #e0e8ff; }
.report-entries { display: flex; gap: var(--sp-2); flex-wrap: wrap; }
.report-entries a { display: inline-flex; align-items: center; min-height: var(--h-control); gap: var(--sp-2); padding: 0 var(--sp-3); }
.report-entries a, .fill-links a { color: var(--c-ink); background: var(--c-card); border: 1px solid var(--c-line); border-radius: var(--r-control); text-decoration: none; }
.report-entries a:hover, .fill-links a:hover { background: var(--c-selected); }
.report-entries .app-icon, .fill-links .app-icon { color: var(--c-primary); }
.home-grid { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr); align-items: start; gap: var(--sp-3); }
.next-actions, .fill-section { display: grid; min-width: 0; gap: var(--sp-3); }
.strategy, .plans { display: grid; min-width: 0; align-items: start; gap: var(--sp-2); padding: var(--sp-4); border: 1px solid var(--c-line); border-radius: var(--r-card); }
.strategy { background: radial-gradient(ellipse at top right,#cfe7ff, #eef6ff 65%); }
.strategy > .app-icon { font-size: 24px; color: var(--c-primary); }
.plans { grid-template-columns: auto minmax(0,1fr); background: var(--c-card); }
.plans > .app-icon { margin-top: 4px; color: var(--c-primary); }
.plans a { grid-column: 2; }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
:is(.strategy, .plans, .fill-links) p { color: var(--c-ink-2); }
:is(.strategy, .plans) a { display: inline-flex; justify-self: start; align-items: center; gap: var(--sp-2); min-height: var(--h-control); color: var(--c-primary); font-weight: 650; }
.fill-links { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: var(--sp-3); }
.fill-links a { display: grid; align-items: center; grid-template-columns: auto minmax(0,1fr) auto; gap: var(--sp-2); padding: var(--sp-3); }
a:focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 770px) {
  .home { gap: var(--sp-4); }
  .home-grid, .fill-links { grid-template-columns: minmax(0,1fr); }
  .hero { background-position: 58% center; }
}
</style>
