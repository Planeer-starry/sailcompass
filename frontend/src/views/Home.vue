<template>
  <section class="home" :data-intro="phase">
    <header class="hero">
      <div class="hero-copy" data-home-reveal>
        <h1>您好，欢迎使用 <span class="welcome-word"><span class="welcome-name">SailCompass</span><span class="welcome-scramble" aria-hidden="true"></span></span></h1>
        <p><RevealText text="查看市场趋势，分析商品并生成出海报告。" variant="typewriter" /></p>
      </div>
      <div class="hero-actions">
        <button v-if="enabled" class="replay-intro" type="button" aria-label="重播首页动画" title="重播首页动画" @click="intro?.play()">
          <AppIcon name="refresh" />
        </button>
        <RouterLink class="hero-action" data-home-reveal to="/report"><AppIcon name="plus" /> 新建出海报告</RouterLink>
      </div>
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
import { inject, onBeforeUnmount, onMounted } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import RevealText from '@/components/common/RevealText.vue'
import DashboardOverview from '@/components/dashboard/DashboardOverview.vue'
import { homeIntroKey } from '@/composables/useHomeIntro'
import { FILL_ENTRIES } from '@/components/workbench/fillEntries'

const intro = inject(homeIntroKey)
const phase = intro?.phase
const enabled = intro?.enabled
onMounted(() => intro?.play())
onBeforeUnmount(() => intro?.stop())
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
.hero-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.replay-intro { display: grid; place-items: center; width: var(--h-control); height: var(--h-control); border: 1px solid #f8fcff; border-radius: 50%; background: var(--surface-glass); color: var(--c-primary); box-shadow: var(--shadow-card); font: inherit; cursor: pointer; }
.replay-intro:hover { background: var(--c-selected); }
.hero-action { display: inline-flex; min-height: var(--h-control); align-items: center; gap: var(--sp-2); padding-inline: var(--sp-4); border-radius: 999px; background: var(--surface-action); color: #fff; box-shadow: 0 6px 16px #226bcc26; font-weight: 700; text-decoration: none; }
.hero-action:hover { background: var(--c-primary-hover); }
.welcome-word { position: relative; display: inline-block; white-space: nowrap; }
.fill-section { display: grid; min-width: 0; gap: var(--sp-3); }
.quick-links, .fill-links { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: var(--sp-3); }
.quick-links a, .fill-links a { display: grid; min-width: 0; align-items: center; grid-template-columns: auto minmax(0,1fr) auto; gap: var(--sp-3); padding: var(--sp-3) var(--sp-4); color: var(--c-ink); background: var(--surface-glass); border: 1px solid #f8fcff; border-radius: var(--r-card); text-decoration: none; box-shadow: var(--shadow-card); }
.quick-links a:hover, .fill-links a:hover { background: var(--c-selected); }
.quick-links .app-icon, .fill-links .app-icon { color: var(--c-primary); }
.quick-links small { display: block; color: var(--c-ink-2); }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
.fill-links p { color: var(--c-ink-2); }
.fill-links { grid-template-columns: repeat(3,minmax(0,1fr)); }
:is(a, .replay-intro):focus-visible { outline: none; box-shadow: var(--focus-ring); }

@media (prefers-reduced-motion: no-preference) {
  .hero-action { --home-reveal-delay: 85ms; }

  .home[data-intro="waiting"]:not(.page-leave-active) {
    opacity: .81;
    transform: scale(.993);
    transform-origin: center top;
  }

  .home[data-intro="playing"]:not(.page-leave-active) {
    animation: home-arrival 510ms cubic-bezier(.22, .72, .25, 1);
    transform-origin: center top;
  }

  .home[data-intro="waiting"] :deep([data-home-reveal]) {
    opacity: .49;
    transform: translateY(12px) scale(.982);
    filter: blur(3px);
  }

  .home[data-intro="playing"] :deep([data-home-reveal]) {
    animation: home-item-reveal 550ms cubic-bezier(.22, .72, .25, 1) var(--home-reveal-delay, 0ms) backwards;
  }

  .home :deep([data-home-reveal]:is(:focus-visible, :focus-within)) {
    opacity: 1; transform: none; filter: none; animation: none;
  }

  [data-intro="waiting"] .welcome-name { opacity: 0; }
  [data-intro="playing"] .welcome-name { animation: decode-reveal 240ms var(--ease-arrive) 330ms backwards; }
  [data-intro="playing"] .welcome-scramble {
    position: absolute;
    inset: 0;
    overflow: hidden;
    pointer-events: none;
    color: var(--c-primary);
    animation: decode-overlay 410ms var(--ease-leave) both;
  }
  [data-intro="playing"] .welcome-scramble::after { animation: decode-characters 390ms step-end both; content: ''; }
}

@keyframes home-arrival {
  from { opacity: .81; transform: scale(.993); }
  to { opacity: 1; transform: none; }
}

@keyframes home-item-reveal {
  from { opacity: .49; transform: translateY(12px) scale(.982); filter: blur(3px); }
  to { opacity: 1; transform: none; filter: none; }
}

@keyframes decode-reveal {
  from { opacity: 0; filter: blur(2px); }
  to { opacity: 1; filter: none; }
}

@keyframes decode-overlay {
  0% { opacity: 0; }
  25%, 73% { opacity: .65; }
  100% { opacity: 0; }
}

@keyframes decode-characters {
  0% { content: 'S∆1L C0◈'; }
  38% { content: 'Sai∕ C#mp+'; }
  68% { content: 'SailComp∷'; }
  100% { content: ''; }
}

@media (max-width: 770px) {
  .quick-links, .fill-links { grid-template-columns: minmax(0,1fr); }
  .home::before { display: none; }
}
</style>
