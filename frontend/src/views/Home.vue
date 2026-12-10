<template>
  <section class="home" :data-intro="phase">
    <div class="getting-started">
      <section class="start-card bento-card" aria-labelledby="home-title">
        <header class="hero">
          <div class="workspace-heading" data-home-reveal>
            <h1 id="home-title">做你的第一份出海报告</h1>
            <p><RevealText text="一次录入，完成从商品分析到合规核验。" variant="typewriter" /></p>
          </div>
          <button v-if="enabled" class="replay-intro" type="button" aria-label="重播首页动画" title="重播首页动画" @click="intro?.play()">
            <AppIcon name="refresh" />
          </button>
        </header>
        <div class="start-actions" data-home-reveal>
          <FileDrop :accept="intakeTypes" title="拖入商品资料" prominent
            hint="支持表格、文档和商品资料图，带入工作台后可核对。" :read="importProduct" />
          <nav class="fill-links" aria-label="选择填表方式">
            <RouterLink v-for="entry in primaryEntries" :key="entry.key" class="action-button"
              :to="{ name: 'Workbench', query: entry.key === 'manual' ? {} : { mode: entry.key } }">
              <AppIcon :name="entry.icon" /> {{ entry.title }}
            </RouterLink>
          </nav>
        </div>
      </section>

      <section class="guide-card bento-card home-card" aria-labelledby="home-guide-title" data-home-reveal>
        <h2 id="home-guide-title">三步生成并交付报告</h2>
        <ol class="steps">
          <li v-for="(step, index) in steps" :key="step.title">
            <span class="step-number" aria-hidden="true">{{ index + 1 }}</span>
            <div class="step-copy bento-inset"><strong>{{ step.title }}</strong><p>{{ step.description }}</p></div>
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

    <DashboardOverview>
      <template #report-cards><HomeReportCards /></template>
    </DashboardOverview>

    <aside class="quick-links" aria-label="更多入口">
      <RouterLink class="bento-card" :to="{ name: 'Workbench', query: { mode: 'intent' } }">
        <AppIcon name="spark" /><span><strong>{{ intentEntry.title }}</strong><small>{{ intentEntry.description }}</small></span><AppIcon name="arrow" />
      </RouterLink>
      <RouterLink class="bento-card" to="/sales-forecast"><AppIcon :name="workspaceIcons.forecast" /><span><strong>销量预测与选品</strong><small>按市场和渠道查看预测依据与试卖建议</small></span><AppIcon name="arrow" /></RouterLink>
      <RouterLink class="bento-card" to="/plans"><AppIcon name="spark" /><span><strong>专业版</strong><small>查看账号权益与申请进度</small></span><AppIcon name="arrow" /></RouterLink>
    </aside>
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
import HomeReportCards from '@/components/dashboard/HomeReportCards.vue'
import { homeIntroKey } from '@/composables/useHomeIntro'
import { FILL_ENTRIES } from '@/components/workbench/fillEntries'
import { workspaceIcons } from '@/data/workspaceIcons'
import { readProductAttachment } from '@/data/productAttachment'
import { emptyReportInfo } from '@/data/reportDrafts'
import { usePrefillStore } from '@/stores/prefill'

const router = useRouter()
const prefill = usePrefillStore()
const intakeTypes = documentFileTypes + ',' + imageFileTypes
const [manualEntry, intentEntry, photoEntry, linkEntry] = FILL_ENTRIES
const primaryEntries = [manualEntry, linkEntry, photoEntry]
const steps = [
  { title: '填商品资料', description: '补充商品卖点、目标市场和平台' },
  { title: '审阅分析与文案', description: '按目标市场生成文案，由合规检测核验前三段' },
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
.start-card, .home-card { --bento-surface: var(--surface-glass); }
.hero {
  position: relative;
  display: grid;
  align-content: center;
  min-height: clamp(130px, 12vw, 178px);
  padding: var(--workspace-header-padding);
  border-radius: var(--r-card) var(--r-card) 0 0;
  background:
    linear-gradient(90deg, var(--c-dawn) 5%, var(--c-sky) 32%, var(--c-sky-fade) 57%, transparent 86%),
    url('../assets/sail-harbor.webp') right 76% / min(90%, 860px) auto no-repeat,
    var(--c-hero-tide);
}
h1, h2, p { margin: 0; overflow-wrap: anywhere; }
.hero h1 { font-size: clamp(var(--fs-title), 2.65vw, 42px); line-height: 1.22; font-weight: 760; }
.hero:has(.replay-intro) { padding-inline-end: calc(var(--h-control) + var(--workspace-header-padding)); }
.replay-intro { position: absolute; top: var(--sp-2); right: var(--sp-2); display: grid; place-items: center; width: var(--h-control); height: var(--h-control); border: 1px solid var(--c-lift); border-radius: 50%; background: var(--surface-glass); color: var(--c-primary); box-shadow: var(--shadow-card); font: inherit; cursor: pointer; }
.replay-intro:hover { background: var(--c-selected); }
.start-actions, .guide-card { display: grid; gap: var(--sp-4); padding: var(--bento-padding); }
.start-actions { --home-reveal-delay: 85ms; }
.guide-card { --home-reveal-delay: 115ms; grid-template-rows: auto 1fr auto; }
.quick-links, .fill-links { display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: var(--sp-2); }
.quick-links a { display: grid; align-items: center; grid-template-columns: auto minmax(0,1fr) auto; gap: var(--sp-3); padding: var(--sp-3) var(--bento-padding); color: var(--c-ink); --bento-surface: var(--surface-glass); text-decoration: none; }
.quick-links a:hover { background: var(--c-selected); }
.quick-links .app-icon { color: var(--c-primary); }
.quick-links small { display: block; color: var(--c-ink-2); }
h2 { font-size: var(--fs-section); line-height: var(--lh-section); }
.steps { position: relative; display: grid; align-self: start; gap: var(--sp-3); margin: 0; padding: 0; list-style: none; }
.steps::before { content: ''; position: absolute; inset: 18px auto 30px 17px; border-inline-start: 1px solid var(--c-input-line); }
.steps li { position: relative; display: grid; grid-template-columns: 36px minmax(0,1fr); align-items: center; gap: var(--sp-3); }
.step-number { display: grid; place-items: center; width: 36px; aspect-ratio: 1; border-radius: 50%; background: var(--surface-action); color: var(--c-on-action); font-weight: 750; }
.step-copy { padding: var(--sp-2) var(--sp-3); --bento-surface: var(--bento-tint); }
.step-copy p, .example p { color: var(--c-ink-2); }
.example { display: grid; gap: var(--sp-2); padding-top: var(--sp-3); border-top: 1px solid var(--c-line); }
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

@media (max-width: 1023px) {
  .getting-started { grid-template-columns: minmax(0,1fr); }
}

@media (max-width: 767px) {
  .quick-links { grid-template-columns: minmax(0,1fr); }
  .fill-links .action-button { gap: var(--sp-1); padding-inline: var(--sp-1); }
  .hero {
    background-image: linear-gradient(90deg, var(--c-dawn) 10%, var(--c-sky-wash) 46%, var(--c-tide-half)), url('../assets/sail-harbor.webp');
    background-position: center, right center;
    background-size: auto, cover;
  }
}
</style>
