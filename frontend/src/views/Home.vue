<template>
  <section class="home">
    <header class="hero">
      <div class="hero-copy">
        <h1>您好，欢迎使用 SailCompass</h1>
        <p>查看市场趋势，分析商品并生成出海报告。</p>
      </div>
      <RouterLink class="hero-action" to="/report"><AppIcon name="plus" /> 新建出海报告</RouterLink>
    </header>

    <DashboardOverview />

    <aside class="quick-links" aria-label="选品和专业版">
      <RouterLink to="/sales-forecast"><AppIcon name="insight" /><span><strong>下一阶段选品</strong><small>查看销量预测和试卖建议</small></span><AppIcon name="arrow" /></RouterLink>
      <RouterLink to="/plans"><AppIcon name="spark" /><span><strong>专业版</strong><small>查看套餐能力与申请状态</small></span><AppIcon name="arrow" /></RouterLink>
    </aside>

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
import { FILL_ENTRIES } from '@/components/workbench/fillEntries'
</script>

<style scoped>
.home { position: relative; isolation: isolate; display: grid; gap: var(--sp-4); min-width: 0; }
.home::before {
  position: absolute;
  z-index: -1;
  inset: calc(-1 * var(--sp-6)) calc(-1 * var(--workspace-gutter)) auto;
  height: 700px;
  background: url('../assets/sail-harbor.webp') right bottom / cover no-repeat;
  mask-image: linear-gradient(#0007, #000 15% 78%, transparent), linear-gradient(90deg, transparent, #000 48px);
  mask-composite: intersect;
  content: '';
  pointer-events: none;
}
.hero {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--sp-3);
  min-height: 64px;
}
h1, h2, p { margin: 0; overflow-wrap: anywhere; }
.hero h1 { color: var(--c-ink); font-size: clamp(25px, 2.45vw, 38px); font-weight: 760; line-height: 1.23; }
.hero p { margin-top: var(--sp-1); color: var(--c-ink-2); }
.hero-action { display: inline-flex; min-height: var(--h-control); align-items: center; gap: var(--sp-2); padding-inline: var(--sp-4); border-radius: 999px; background: var(--surface-action); color: #fff; box-shadow: 0 6px 16px #226bcc26; font-weight: 700; text-decoration: none; }
.hero-action:hover { background: var(--c-primary-hover); }
.fill-section { display: grid; min-width: 0; gap: var(--sp-3); }
.quick-links, .fill-links { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: var(--sp-3); }
.quick-links a, .fill-links a { display: grid; min-width: 0; align-items: center; grid-template-columns: auto minmax(0,1fr) auto; gap: var(--sp-3); padding: var(--sp-3) var(--sp-4); color: var(--c-ink); background: var(--surface-glass); border: 1px solid #f8fcff; border-radius: var(--r-card); text-decoration: none; box-shadow: var(--shadow-card); }
.quick-links a:hover, .fill-links a:hover { background: var(--c-selected); }
.quick-links .app-icon, .fill-links .app-icon { color: var(--c-primary); }
.quick-links small { display: block; color: var(--c-ink-2); }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
.fill-links p { color: var(--c-ink-2); }
.fill-links { grid-template-columns: repeat(3,minmax(0,1fr)); }
a:focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 770px) {
  .quick-links, .fill-links { grid-template-columns: minmax(0,1fr); }
  .home::before { display: none; }
}
</style>
