<template>
  <section id="home-tools" class="tools" aria-labelledby="home-tools-title" data-home-reveal>
    <header class="tools-head">
      <h2 id="home-tools-title">AI 出海工具</h2>
      <div class="categories" role="group" aria-label="筛选出海工具">
        <button v-for="(category, index) in categories" :key="category.label" type="button"
          :aria-pressed="active === index" aria-controls="home-tool-grid" @click="active = index">{{ category.label }}</button>
      </div>
    </header>
    <ul id="home-tool-grid" :key="active" class="tool-grid" :aria-label="current.label">
      <li v-for="tool in current.tools" :key="tool.to">
        <RouterLink class="tool-card bento-card action-card" :to="tool.to">
          <div class="tool-icons">
            <span class="workspace-emblem"><AppIcon :name="tool.icon" /></span>
            <span class="tool-arrow">打开 <AppIcon name="arrow" /></span>
          </div>
          <div><h3>{{ tool.label }}</h3><p>{{ tool.description }}</p></div>
        </RouterLink>
      </li>
    </ul>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import { workspaceIcons as icons } from '@/data/workspaceIcons'

const categories = [
  {
    label: '上架审阅',
    tools: [
      { label: '产品分析', icon: icons.product, to: '/products', description: '梳理商品规格和卖点，继续审阅已有报告。' },
      { label: '市场洞察', icon: icons.insights, to: '/insights', description: '查看市场机会指数及对应报告。' },
      { label: 'Listing 优化', icon: icons.listing, to: '/listing', description: '按目标市场调整标题、五点描述和关键词。' },
      { label: '竞品对比', icon: icons.compare, to: '/compare', description: '导入竞品资料，对照报价、规格和卖点。' },
    ],
  },
  {
    label: '素材与运营',
    tools: [
      { label: '智能生图', icon: icons.image, to: '/image', description: '带入报告卖点，生成商品主图、详情图和场景图。' },
      { label: '多语翻译', icon: icons.translate, to: '/translate', description: '导入或拍摄材料，对照译文与中文原意。' },
      { label: '品牌运营', icon: icons.brand, to: '/brand-operations', description: '为目标市场制定品牌定位、内容栏目和执行计划。' },
    ],
  },
  {
    label: '合规与备货',
    tools: [
      { label: '合规检测', icon: icons.compliance, to: '/compliance', description: '核验前三段报告，处理红黄风险。' },
      { label: '证书核验', icon: icons.certificates, to: '/certificates', description: '识别编号，查询可用的官方记录。' },
      { label: '销量预测', icon: icons.forecast, to: '/sales-forecast', description: '按市场和渠道查看试卖候选及预测依据。' },
      { label: '仓库风险', icon: icons.warehouse, to: '/warehouse-risk', description: '结合库存、销量和税费台账判断补货与积压。' },
    ],
  },
]
const active = ref(0)
const current = computed(() => categories[active.value])
</script>

<style scoped>
.tools { display: grid; gap: var(--sp-3); min-width: 0; --home-reveal-delay: 190ms; }
.tools-head { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2) var(--sp-6); }
h2, h3, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: clamp(24px, 2.1vw, 32px); line-height: 1.25; }
.categories { display: inline-flex; flex-wrap: wrap; gap: 2px; padding: 3px; border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--bento-tint); }
.categories button { min-height: 40px; padding: var(--sp-1) var(--sp-3); border: 1px solid transparent; border-radius: calc(var(--r-control) - 2px); background: transparent; color: var(--c-ink-2); font: inherit; font-weight: 650; cursor: pointer; }
.categories button:hover { color: var(--c-primary); }
.categories button[aria-pressed="true"] { border-color: var(--c-selected-line); background: var(--c-white); color: var(--c-primary); }
.tool-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 178px), 1fr)); gap: var(--bento-gap); padding: 0; list-style: none; }
.tool-grid li { min-width: 0; }
.tool-card { display: grid; height: 100%; align-content: start; gap: var(--sp-3); padding: var(--bento-padding); color: var(--c-ink); text-decoration: none; --bento-surface: var(--surface-feature-card); }
.tool-card:hover { border-color: var(--c-selected-line); }
.tool-icons { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-2); }
.tool-arrow { display: inline-flex; align-items: center; gap: var(--sp-1); color: var(--c-primary); font-weight: 650; }
.tool-arrow .app-icon { transition: translate var(--motion-fast); }
.tool-card:hover .tool-arrow .app-icon { translate: 3px 0; }
h3 { font-size: 1.05rem; line-height: 1.4; }
p { margin-top: var(--sp-1); color: var(--c-ink-2); }
:is(button, a):focus-visible { outline: none; box-shadow: var(--focus-ring); }
@media (max-width: 600px) {
  .categories { width: 100%; }
  .categories button { flex: 1; min-height: 44px; padding-inline: var(--sp-1); }
  .tool-grid { grid-template-columns: repeat(2, minmax(0,1fr)); }
}
@media (prefers-reduced-motion: no-preference) {
  .tool-grid { animation: panel-arrival var(--motion-enter); }
}
</style>
