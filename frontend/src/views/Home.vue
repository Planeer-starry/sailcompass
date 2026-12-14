<template>
  <section ref="landing" class="home" :data-intro="phase">
    <header class="landing-hero">
      <div class="hero-copy">
        <h1 id="home-title" data-home-reveal="intro"><DecodeTitle :lines="titleLines" :active="phase === 'playing'" /></h1>
        <p data-home-reveal="intro" style="--home-reveal-delay: 45ms">为出海工厂和跨境卖家，把商品分析、分市场上架文案和合规核验放进同一份报告。</p>
        <div class="hero-actions" data-home-reveal="intro" style="--home-reveal-delay: 100ms">
          <RouterLink class="action-button action-button--primary" :to="{ name: 'Workbench' }">开始制作报告 <AppIcon name="arrow" /></RouterLink>
          <RouterLink class="action-button" :to="{ hash: '#home-tools' }">浏览 AI 工具</RouterLink>
        </div>
        <WorkspaceSearch hero data-home-reveal="intro" style="--home-reveal-delay: 155ms" />
      </div>
      <HomeProductDemo data-home-reveal="intro" style="--home-reveal-delay: 210ms" />
      <button v-if="enabled" class="replay-intro" type="button" aria-label="重播首页动画" title="重播首页动画" @click="intro?.play()">
        <AppIcon name="refresh" />
      </button>
    </header>

    <section class="platform-strip" aria-labelledby="home-platform-title" data-home-reveal="scroll">
      <div><h2 id="home-platform-title">可选平台与渠道</h2><p>按所选平台和目标市场生成本地化内容。</p></div>
      <template v-if="catalogLoading">
        <span class="visually-hidden" role="status">正在读取平台与渠道…</span>
        <div class="platform-skeleton" aria-hidden="true">
          <Skeleton v-for="index in 6" :key="index" :width="index % 2 ? '82px' : '100px'" height="34px" rounded="8px" />
        </div>
      </template>
      <p v-else-if="catalogError" class="platform-error" role="status">暂时无法读取渠道。 <button type="button" class="action-button" @click="loadCatalog">重试</button></p>
      <ul v-else-if="platforms.length" data-home-ready><li v-for="platform in platforms" :key="platform">{{ platform }}</li></ul>
      <p v-else>暂无可选渠道。</p>
    </section>

    <HomeToolCenter />

    <section id="home-solutions" class="landing-band" aria-labelledby="home-solutions-title">
      <header data-home-reveal="scroll"><h2 id="home-solutions-title">从你要解决的问题开始</h2></header>
      <div class="solutions-grid">
        <ToolLinkCard v-for="(solution, index) in solutions" :key="solution.title" data-home-reveal="scroll"
          :style="{ '--home-reveal-delay': `${(index + 1) * 50}ms` }"
          :title="solution.title" :description="solution.description" :icon="solution.icon"
          :action-label="solution.action" :to="solution.to" />
      </div>
    </section>

    <section id="home-workflow" class="landing-band" aria-labelledby="home-workflow-title">
      <header data-home-reveal="scroll"><h2 id="home-workflow-title">从商品资料到可交付报告</h2><p>一次录入，四段串行，最后一段核验前三段。</p></header>
      <div class="workflow bento-card">
        <ol class="workflow-steps">
          <li v-for="(stage, index) in REPORT_STAGES" :key="stage" data-home-reveal="scroll"
            :style="{ '--home-reveal-delay': `${(index + 1) * 42}ms` }">
            <span class="step-number">{{ index + 1 }}</span>
            <strong>{{ STAGE_LABELS[stage] }}</strong>
            <AppIcon v-if="index < REPORT_STAGES.length - 1" class="workflow-arrow" name="arrow" />
          </li>
        </ol>
        <p class="export-note"><AppIcon name="shield" /> 处理红黄风险后导出 Word 或 PDF</p>
        <FileDrop :accept="intakeTypes" title="拖入商品资料" hint="支持表格、文档和图片，导入后可在工作台核对。" :read="importProduct" />
        <nav class="fill-links" aria-label="选择填表方式">
          <RouterLink v-for="entry in FILL_ENTRIES" :key="entry.key" class="action-button"
            :to="{ name: 'Workbench', query: entry.key === 'manual' ? {} : { mode: entry.key } }">
            <AppIcon :name="entry.icon" /> {{ entry.title }}
          </RouterLink>
        </nav>
      </div>
    </section>

    <section v-if="session.user" id="home-workspace" aria-label="个人概览">
      <HomeWorkspace portal />
    </section>
    <section v-else id="home-workspace" class="landing-band" aria-labelledby="home-workspace-title">
      <header class="resume-head" data-home-reveal="scroll">
        <h2 id="home-workspace-title">继续上次工作</h2>
        <RouterLink class="action-button" :to="{ name: 'ReportDrafts' }"><AppIcon name="draft" /> 草稿箱</RouterLink>
      </header>
      <div class="home-summary"><HomeReportCards /><HomeAskCard /></div>
      <details class="metrics-disclosure bento-card" @toggle="showOverview">
        <summary>查看运营概览 <AppIcon name="chevron" /></summary>
        <DashboardOverview v-if="overviewLoaded" />
      </details>
    </section>

    <HomePricing data-home-reveal="scroll" />

    <section id="home-faq" class="landing-band" aria-labelledby="home-faq-title">
      <header data-home-reveal="scroll"><h2 id="home-faq-title">常见问题</h2></header>
      <div class="faq-list bento-card" data-home-reveal="scroll" style="--home-reveal-delay: 55ms">
        <details v-for="item in faqs" :key="item.question">
          <summary>{{ item.question }}<AppIcon name="chevron" /></summary>
          <p>{{ item.answer }}</p>
        </details>
      </div>
    </section>

    <section class="final-cta bento-card" aria-labelledby="home-final-title" data-home-reveal="scroll">
      <div><h2 id="home-final-title">准备好审阅你的下一件商品？</h2><p>从商品资料开始，也可以先用保温杯样例熟悉流程。</p></div>
      <RouterLink class="action-button action-button--primary" :to="{ name: 'Workbench' }">开始制作报告 <AppIcon name="arrow" /></RouterLink>
    </section>

    <footer class="home-footer">
      <strong>出海罗盘 <span>SailCompass</span></strong>
      <nav aria-label="首页底部导航">
        <RouterLink :to="{ hash: '#home-tools' }">AI 工具</RouterLink>
        <RouterLink :to="{ hash: '#home-solutions' }">解决方案</RouterLink>
        <RouterLink :to="{ name: 'Plans' }">专业版</RouterLink>
        <RouterLink :to="{ name: 'Help' }">使用帮助</RouterLink>
        <RouterLink :to="{ name: 'About' }">关于罗盘</RouterLink>
      </nav>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, inject, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { getCatalog } from '@/api/endpoints/catalog'
import { documentFileTypes, imageFileTypes } from '@/api/endpoints/fileIntake'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import ToolLinkCard from '@/components/common/ToolLinkCard.vue'
import DecodeTitle from '@/components/common/DecodeTitle.vue'
import DashboardOverview from '@/components/dashboard/DashboardOverview.vue'
import HomeAskCard from '@/components/dashboard/HomeAskCard.vue'
import HomePricing from '@/components/dashboard/HomePricing.vue'
import HomeProductDemo from '@/components/dashboard/HomeProductDemo.vue'
import HomeReportCards from '@/components/dashboard/HomeReportCards.vue'
import HomeToolCenter from '@/components/dashboard/HomeToolCenter.vue'
import HomeWorkspace from '@/components/dashboard/HomeWorkspace.vue'
import WorkspaceSearch from '@/components/dashboard/WorkspaceSearch.vue'
import { FILL_ENTRIES } from '@/components/workbench/fillEntries'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { homeIntroKey } from '@/composables/useHomeIntro'
import { readProductAttachment } from '@/data/productAttachment'
import { emptyReportInfo } from '@/data/reportDrafts'
import { REPORT_STAGES, STAGE_LABELS } from '@/data/reportWorkflow'
import { usePrefillStore } from '@/stores/prefill'
import { useSessionStore } from '@/stores/session'

const router = useRouter()
const session = useSessionStore()
const prefill = usePrefillStore()
const intakeTypes = documentFileTypes + ',' + imageFileTypes
const titleLines = ['做你的第一份', '出海报告']
const landing = ref<HTMLElement>()
const overviewLoaded = ref(false)
const { data: catalog, loading: catalogLoading, error: catalogError, load: loadCatalog } = useDashboardResource(getCatalog)
const platforms = computed(() => {
  const groups = catalog.value?.platforms ?? []
  return groups.filter(group => group.group !== '其他').flatMap(group => group.items)
})
const solutions = [
  { title: '准备新品上架', icon: 'report', description: '梳理卖点、对照市场、生成 Listing，处理红黄风险后再交付。', action: '打开报告工作台', to: { name: 'Workbench' } },
  { title: '补齐商品素材', icon: 'image', description: '把报告卖点带入生图，生成主图、详情图或场景图。', action: '打开智能生图', to: { name: 'ImageStudio' } },
  { title: '判断下一批怎么备货', icon: 'warehouse', description: '结合 SKU 库存、销量和税费台账，识别缺货与积压。', action: '打开仓库风险', to: { name: 'WarehouseRisk' } },
] as const
const faqs = [
  { question: '可以从哪里开始体验？', answer: '打开报告工作台录入商品资料，或从首页加载保温杯样例。演示模式会在结果上标明来源。' },
  { question: '这些渠道支持自动发布吗？', answer: '渠道选项用于生成相应市场和平台的内容。发布商品仍需在对应平台完成。' },
  { question: '为什么还不能导出报告？', answer: '改写前三段后需要重新核验。存在待处理的红黄风险时，请完成复核再导出 Word 或 PDF。' },
  { question: '如何开通专业版或配置自己的模型？', answer: '登录后在专业版页面提交申请并查看进度。普通账号也可在设置中为文本、识图和生图配置个人 API。' },
  { question: '上传资料会怎样使用？', answer: '使用真实 AI 时，执行任务所需的资料会提交给相应模型服务。上传前请移除与任务无关的个人信息。' },
]

function showOverview(event: Event) {
  if ((event.currentTarget as HTMLDetailsElement).open) overviewLoaded.value = true
}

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
let revealObserver: IntersectionObserver | undefined
const revealTimers = new Set<number>()
onMounted(() => {
  if (!landing.value) return
  if (document.documentElement.dataset.glacierFlow !== 'home') intro?.play()
  void loadCatalog()
  if (!enabled?.value || typeof IntersectionObserver === 'undefined') return
  revealObserver = new IntersectionObserver((entries, observer) => {
    for (const { isIntersecting, target } of entries) {
      if (!isIntersecting) continue
      observer.unobserve(target)
      if (document.documentElement.dataset.glacierFlow === 'home') continue
      target.setAttribute('data-home-in-view', '')
      const timer = window.setTimeout(() => {
        target.removeAttribute('data-home-in-view')
        revealTimers.delete(timer)
      }, 680)
    }
  }, { rootMargin: '0px 0px -24px' })
  landing.value?.querySelectorAll('[data-home-reveal="scroll"]').forEach(target => revealObserver?.observe(target))
})
onBeforeUnmount(() => {
  revealObserver?.disconnect()
  revealTimers.forEach(timer => window.clearTimeout(timer))
  intro?.stop()
})
</script>

<style scoped>
.home { min-width: 0; gap: clamp(32px, 4.2vw, 68px); }
.hero-copy, .landing-band, .landing-band header { display: grid; gap: var(--sp-3); min-width: 0; }
.landing-hero {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1.12fr) minmax(0, 1fr);
  align-items: center;
  gap: clamp(20px, 4vw, 60px);
  padding: clamp(20px, 3.6vw, 52px);
  border: var(--bento-border);
  border-radius: var(--r-card);
  background: linear-gradient(100deg, var(--c-frost) 12%, var(--c-sky-wash) 44%, var(--c-tide-half) 80%),
    url('../assets/sail-harbor.webp') right center / cover no-repeat var(--c-sky);
  box-shadow: var(--shadow-card);
}
.hero-copy { align-content: center; gap: var(--sp-4); }
h1, h2, h3, p, ul, ol { margin: 0; overflow-wrap: anywhere; }
h1 { color: var(--c-on-action); font-size: clamp(35px, 4.5vw, 67px); line-height: 1.12; font-weight: 790; }
h2 { color: var(--c-ink); font-size: clamp(24px, 2.1vw, 32px); line-height: 1.24; }
h3 { color: var(--c-ink); font-size: var(--fs-section); line-height: 1.32; }
p { color: var(--c-ink-2); }
.hero-copy > p { max-width: 30em; font-size: clamp(15px, 1.25vw, 18px); line-height: 1.55; text-wrap: pretty; }
.hero-actions, .fill-links, .home-footer nav { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.replay-intro { position: absolute; inset: 6px 6px auto auto; display: grid; place-items: center; width: 44px; height: 44px; border: 1px solid var(--c-selected-line); border-radius: 50%; background: var(--c-card); color: var(--c-primary); cursor: pointer; }
.replay-intro:hover { background: var(--c-selected); }
.platform-strip { display: grid; grid-template-columns: auto minmax(0,1fr); gap: var(--sp-4) var(--sp-8); align-items: center; padding-block: var(--sp-3); border-block: 1px solid var(--c-line); }
.platform-strip h2 { font-size: var(--fs-section); }
.platform-strip ul { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); padding: 0; list-style: none; }
.platform-skeleton { display: flex; flex-wrap: wrap; gap: var(--sp-2); }
.platform-error { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.platform-strip li { padding: var(--sp-1) var(--sp-3); border: 1px solid var(--c-line); border-radius: 8px; background: var(--c-white); color: var(--c-ink); font-weight: 650; }
.solutions-grid, .home-summary { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--bento-gap); }
.workflow { display: grid; gap: var(--sp-4); padding: var(--bento-padding); --bento-surface: var(--surface-feature-card); }
.workflow-steps { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: var(--sp-2); padding: 0; list-style: none; }
.workflow-steps li { display: grid; grid-template-columns: auto minmax(0,1fr) auto; align-items: center; gap: var(--sp-2); padding: var(--sp-2); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--bento-tint); }
.workflow-steps li:last-child { background: var(--surface-night); color: var(--c-white); }
.step-number { display: grid; place-items: center; width: 27px; aspect-ratio: 1; border-radius: 50%; background: var(--c-white); color: var(--c-primary); font-weight: 750; }
.workflow-arrow { color: var(--c-primary); }
.export-note { display: flex; align-items: center; gap: var(--sp-2); }
.export-note .app-icon { color: var(--c-primary); }
.fill-links .action-button { border-radius: var(--r-control); box-shadow: none; }
.landing-band .resume-head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; }
.metrics-disclosure { padding: var(--sp-2) var(--bento-padding); }
.metrics-disclosure > summary, .faq-list summary { display: flex; align-items: center; justify-content: space-between; min-height: var(--h-control); gap: var(--sp-2); color: var(--c-ink); cursor: pointer; font-weight: 700; list-style: none; }
.metrics-disclosure summary::-webkit-details-marker, .faq-list summary::-webkit-details-marker { display: none; }
details[open] > summary > .app-icon { rotate: 90deg; }
.metrics-disclosure[open] > summary { margin-bottom: var(--sp-4); }
.faq-list { display: grid; padding: var(--sp-2) var(--bento-padding); --bento-surface: var(--c-white); }
.faq-list details + details { border-top: 1px solid var(--c-line); }
.faq-list p { padding-bottom: var(--sp-3); }
.final-cta { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-4); padding: clamp(20px, 3.6vw, 44px); --bento-surface: var(--surface-night); }
.final-cta h2 { color: var(--c-white); }
.final-cta p { padding-top: var(--sp-2); color: var(--c-night-muted); }
.home-footer { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-2) var(--sp-4); border-top: 1px solid var(--c-selected-line); padding-top: var(--sp-3); }
.home-footer strong span { color: var(--c-ink-2); font-weight: 500; }
.home-footer nav { column-gap: var(--sp-4); }
.home-footer a { display: inline-flex; align-items: center; min-height: var(--h-control); color: var(--c-primary); text-underline-offset: 4px; }
:is(a, button, summary):focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (prefers-reduced-motion: no-preference) {
  .home[data-intro="playing"] :deep([data-home-reveal="intro"]:not(:focus-within)),
  .home :deep([data-home-in-view]:not([data-home-reveal-group], :focus-within)),
  .home :deep([data-home-in-view][data-home-reveal-group] [data-home-reveal-item]:not(:focus-within)) {
    animation: home-reveal 430ms var(--ease-arrive) var(--home-reveal-delay, 0ms) backwards;
  }
  .home :deep([data-home-ready]) {
    animation: home-data-reveal 250ms var(--ease-arrive) var(--home-data-delay, 0ms) backwards;
  }
}
@keyframes home-reveal {
  from { opacity: .9; translate: 0 10px; filter: blur(var(--home-reveal-blur, 3px)); }
  70% { opacity: 1; filter: blur(0); }
  to { opacity: 1; translate: none; filter: none; }
}
@keyframes home-data-reveal {
  from { opacity: .9; translate: 0 4px; }
  to { opacity: 1; translate: none; }
}
@media (max-width: 767px) {
  .home { --home-reveal-blur: 1.5px; }
  .landing-hero, .platform-strip, .solutions-grid, .home-summary { grid-template-columns: minmax(0,1fr); }
  .landing-hero { background-size: auto, auto 62%; background-position: center, right top; }
  .hero-copy { padding-top: var(--sp-3); }
  .workflow-steps { grid-template-columns: repeat(2, minmax(0,1fr)); }
  .workflow-arrow { display: none; }
  .fill-links .action-button { flex: 1 1 42%; }
}
</style>
