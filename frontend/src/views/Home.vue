<template>
  <section class="home" :data-intro="phase">
    <div class="getting-started">
      <section class="start-card bento-card" aria-labelledby="home-title">
        <header class="hero">
          <div class="workspace-heading" data-home-reveal>
            <h1 id="home-title">做你的第一份<span>出海报告</span></h1>
            <p><RevealText text="一次录入，完成从商品分析到合规核验。" variant="typewriter" /></p>
          </div>
          <button v-if="enabled" class="replay-intro" type="button" aria-label="重播首页动画" title="重播首页动画" @click="intro?.play()">
            <AppIcon name="refresh" />
          </button>
        </header>
        <div class="start-actions" data-home-reveal>
          <FileDrop :accept="intakeTypes" title="拖入商品资料" prominent
            hint="支持表格、文档和图片，导入后可核对。" :read="importProduct" />
          <nav class="fill-links" aria-label="选择填表方式">
            <RouterLink v-for="entry in primaryEntries" :key="entry.key" class="action-button"
              :to="{ name: 'Workbench', query: entry.key === 'manual' ? {} : { mode: entry.key } }">
              <AppIcon :name="entry.icon" /> {{ entry.title }}
            </RouterLink>
          </nav>
        </div>
      </section>

      <section class="guide-card bento-card" aria-labelledby="home-guide-title" data-home-reveal>
        <header class="guide-head"><span class="guide-emblem"><AppIcon name="compass" /></span><h2 id="home-guide-title">三步生成并交付报告</h2></header>
        <ol class="steps">
          <li v-for="(step, index) in steps" :key="step.title">
            <span class="step-number" aria-hidden="true">{{ index + 1 }}</span>
            <div class="step-copy"><strong>{{ step.title }}</strong><p>{{ step.description }}</p></div>
          </li>
        </ol>
        <div class="example">
          <p>手头没有商品资料？</p>
          <RouterLink class="action-button" :to="{ name: 'Workbench', query: { example: '1' } }">
            用保温杯示例试一遍 <AppIcon name="arrow" />
          </RouterLink>
        </div>
      </section>
    </div>

    <div class="home-summary">
      <HomeReportCards />
      <HomeAskCard />
    </div>
    <HomeToolCenter />
    <DashboardOverview />

    <footer class="home-footer">
      <strong>出海罗盘 <span>SailCompass</span></strong>
      <nav aria-label="首页底部导航">
        <RouterLink :to="{ name: 'ReportDrafts' }">草稿箱</RouterLink>
        <RouterLink :to="{ name: 'Help' }">使用帮助</RouterLink>
        <RouterLink :to="{ name: 'About' }">关于罗盘</RouterLink>
        <RouterLink :to="{ name: 'Plans' }">专业版</RouterLink>
      </nav>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { inject, onBeforeUnmount, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { documentFileTypes, imageFileTypes } from '@/api/endpoints/fileIntake'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import RevealText from '@/components/common/RevealText.vue'
import DashboardOverview from '@/components/dashboard/DashboardOverview.vue'
import HomeAskCard from '@/components/dashboard/HomeAskCard.vue'
import HomeReportCards from '@/components/dashboard/HomeReportCards.vue'
import HomeToolCenter from '@/components/dashboard/HomeToolCenter.vue'
import { homeIntroKey } from '@/composables/useHomeIntro'
import { FILL_ENTRIES } from '@/components/workbench/fillEntries'
import { readProductAttachment } from '@/data/productAttachment'
import { emptyReportInfo } from '@/data/reportDrafts'
import { usePrefillStore } from '@/stores/prefill'

const router = useRouter()
const prefill = usePrefillStore()
const intakeTypes = documentFileTypes + ',' + imageFileTypes
const [manualEntry, intentEntry, photoEntry, linkEntry] = FILL_ENTRIES
const primaryEntries = [manualEntry, linkEntry, photoEntry, intentEntry]
const steps = [
  { title: '填商品资料', description: '补充商品卖点、目标市场和平台' },
  { title: '审阅分析与文案', description: '按市场生成文案，合规检测核验前三段' },
  { title: '处理风险后导出', description: '处理红黄风险后导出 Word 或 PDF' },
]

async function importProduct(file: File, signal: AbortSignal) {
  const fields = await readProductAttachment(file, signal)
  if (signal.aborted) return
  if (!fields.product?.trim()) throw new Error('请在资料中注明商品名称。')
  prefill.set({ ...emptyReportInfo(), ...fields }, false)
  if (await router.push({ name: 'Workbench' })) {
    prefill.clear()
    throw new Error('未能打开报告工作台，请重试。')
  }
}

const intro = inject(homeIntroKey)
const phase = intro?.phase
const enabled = intro?.enabled
onMounted(() => intro?.play())
onBeforeUnmount(() => intro?.stop())
</script>

<style scoped>
.home { position: relative; isolation: isolate; }
.getting-started { display: grid; grid-template-columns: minmax(0, 1.85fr) minmax(0, 1fr); gap: var(--bento-gap); }
.start-card { --bento-surface: var(--surface-feature-card); }
.hero {
  position: relative;
  display: grid;
  align-content: center;
  min-height: clamp(164px, 16vw, 232px);
  padding: clamp(20px, 3vw, 42px);
  border-radius: var(--r-card) var(--r-card) 0 0;
  background:
    linear-gradient(90deg, var(--c-dawn) 5%, var(--c-sky-wash) 35%, var(--c-tide-half) 67%, transparent 93%),
    url('../assets/sail-harbor.webp') right 79% / cover no-repeat,
    var(--c-hero-tide);
}
h1, h2, p { margin: 0; overflow-wrap: anywhere; }
.hero h1 { font-size: clamp(33px, 3.5vw, 53px); line-height: 1.14; letter-spacing: -.035em; font-weight: 790; color: var(--c-on-action); }
.hero h1 span { display: block; color: var(--c-primary); }
.hero p { margin-top: var(--sp-2); max-inline-size: min(40ch, 80%); text-wrap: balance; }
.replay-intro { position: absolute; top: var(--sp-2); right: var(--sp-2); display: grid; place-items: center; width: var(--h-control); height: var(--h-control); border: 1px solid var(--c-lift); border-radius: 50%; background: var(--surface-glass); color: var(--c-primary); box-shadow: var(--shadow-card); font: inherit; cursor: pointer; }
.replay-intro:hover { background: var(--c-selected); }
.start-actions, .guide-card { display: grid; gap: var(--sp-4); padding: var(--bento-padding); }
.start-actions { --home-reveal-delay: 85ms; container-type: inline-size; }
.guide-card { --home-reveal-delay: 115ms; --bento-surface: var(--surface-night); grid-template-rows: auto 1fr auto; gap: var(--sp-6); color: var(--c-white); }
.guide-head { display: flex; align-items: center; gap: var(--sp-2); }
.guide-emblem { display: grid; flex: none; place-items: center; width: 36px; aspect-ratio: 1; border-radius: 11px; border: 1px solid var(--c-night-line); color: var(--c-white); font-size: 18px; }
.fill-links { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: var(--sp-2); }
.fill-links .action-button { padding-inline: var(--sp-1); border-radius: var(--r-control); box-shadow: none; text-wrap: pretty; }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
.steps { position: relative; display: grid; align-content: space-around; gap: var(--sp-4); margin: 0; padding: 0; list-style: none; }
.steps li { position: relative; display: grid; grid-template-columns: 30px minmax(0,1fr); align-items: start; gap: var(--sp-3); padding-bottom: var(--sp-2); border-bottom: 1px solid color-mix(in srgb, var(--c-night-line) 35%, transparent); }
.steps li:last-child { border-bottom: none; }
.step-number { display: grid; place-items: center; width: 30px; aspect-ratio: 1; border-radius: 50%; border: 1px solid var(--c-night-line); background: var(--c-rail); color: var(--c-white); font-weight: 750; }
.step-copy strong { font-size: 1rem; }
.step-copy p, .example p { color: var(--c-night-muted); }
.example { display: grid; gap: var(--sp-2); padding-top: var(--sp-3); border-top: 1px solid var(--c-night-line); }
.example .action-button { justify-self: start; background-color: var(--c-white); }
.example .action-button:hover { background-color: var(--c-brass); }
.guide-card :focus-visible { outline: 2px solid var(--c-white); outline-offset: 2px; }
.home-summary { display: grid; grid-template-columns: minmax(0, 1.14fr) minmax(0, 1.04fr) minmax(0, .86fr); gap: var(--bento-gap); }
.home-footer { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: var(--sp-2) var(--sp-4); border-top: 1px solid var(--c-selected-line); padding-top: var(--sp-3); }
.home-footer strong span { margin-inline-start: var(--sp-1); color: var(--c-ink-2); font-weight: 500; }
.home-footer nav { display: flex; flex-wrap: wrap; align-items: center; gap: var(--sp-2) var(--sp-4); }
.home-footer a { display: inline-flex; align-items: center; min-height: var(--h-control); color: var(--c-primary); text-decoration-thickness: 1px; text-underline-offset: 4px; }
.home-footer a:hover { color: var(--c-primary-hover); }
:is(a, .replay-intro):focus-visible { outline: none; box-shadow: var(--focus-ring); }

@media (prefers-reduced-motion: no-preference) {
  .home[data-intro="playing"]:not(.page-leave-active) {
    animation: home-arrival 510ms cubic-bezier(.22, .72, .25, 1);
    transform-origin: center top;
  }

  .home[data-intro="playing"] :deep([data-home-reveal]) {
    animation: home-item-reveal 550ms cubic-bezier(.22, .72, .25, 1) var(--home-reveal-delay, 0ms) backwards;
  }

  .home :deep([data-home-reveal]:is(:focus-visible, :focus-within)) {
    opacity: 1; transform: none; filter: none; animation: none;
  }
}

@keyframes home-arrival {
  from { opacity: .81; transform: scale(.993); }
  to { opacity: 1; transform: none; }
}

@keyframes home-item-reveal {
  from { opacity: .49; transform: translateY(12px) scale(.982); filter: blur(3px); }
  to { opacity: 1; transform: none; filter: none; }
}

@media (max-width: 1023px) and (min-width: 761px) {
  .getting-started { grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); }
}

@container (max-width: 480px) {
  .fill-links { grid-template-columns: repeat(2, minmax(0,1fr)); }
}
@media (max-width: 760px) {
  .getting-started, .home-summary { grid-template-columns: minmax(0,1fr); }
  .hero { min-height: 182px; }
}
</style>
