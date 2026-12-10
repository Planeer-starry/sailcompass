<template>
  <section id="home-demo" class="demo bento-card" aria-labelledby="home-demo-title">
    <header class="demo-head">
      <div class="demo-name"><span class="section-emblem"><AppIcon name="report" /></span><h2 id="home-demo-title">产品演示</h2></div>
      <span class="demo-status">演示样例</span>
    </header>
    <div class="demo-tabs" role="group" aria-label="选择演示内容">
      <button v-for="view in views" :key="view.id" :aria-pressed="active === view.id" aria-controls="home-demo-content"
        type="button" @click="active = view.id">{{ view.label }}</button>
    </div>
    <div id="home-demo-content" class="demo-content">
      <figure v-if="active === 'image'" class="product-photo">
        <img :src="bottle" alt="冰川蓝保温杯配深蓝提手杯盖的棚拍示例" width="900" height="600">
        <figcaption>AI 生成素材示例 · 棚拍主图</figcaption>
      </figure>
      <template v-else>
        <span class="demo-product"><img :src="bottle" alt="" width="75" height="50"><span><strong>{{ reportExample.product }}</strong><small>{{ reportExample.platform }} · {{ reportExample.market }}</small></span></span>
        <dl v-if="active === 'input'">
          <div><dt>商品规格</dt><dd>{{ reportExample.params }}</dd></div>
          <div><dt>主要卖点</dt><dd>{{ reportExample.selling_points }}</dd></div>
        </dl>
        <dl v-else>
          <div><dt>Listing 标题</dt><dd>{{ reportExample.product }}｜双层隔热｜美国市场适配</dd></div>
          <div><dt>卖点摘要</dt><dd>双层隔热 · 防漏杯盖 · 日常通勤</dd></div>
        </dl>
      </template>
    </div>
    <RouterLink v-if="active === 'image'" class="demo-link nav-underlined" :to="{ name: 'ImageStudio' }"><span class="nav-underline">打开智能生图</span> <AppIcon name="arrow" /></RouterLink>
    <RouterLink v-else class="demo-link nav-underlined" :to="{ name: 'Workbench', query: { example: '1' } }"><span class="nav-underline">用保温杯示例试一遍</span> <AppIcon name="arrow" /></RouterLink>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import { reportExample } from '@/data/reportExample'
import bottle from '@/assets/commuter-bottle-demo.webp'

const views = [{ id: 'input', label: '商品资料' }, { id: 'listing', label: '上架文案' }, { id: 'image', label: '商品图片' }] as const
const active = ref<typeof views[number]['id']>('listing')
</script>

<style scoped>
.demo { display: grid; align-content: start; padding: clamp(14px, 2vw, 24px); gap: var(--sp-3); --bento-surface: var(--c-white); border-color: var(--c-selected-line); box-shadow: var(--shadow-panel); }
.demo-head, .demo-name, .demo-product { display: flex; align-items: center; gap: var(--sp-2); }
.demo-head { justify-content: space-between; flex-wrap: wrap; }
h2, dl, dd, figure { margin: 0; }
h2 { font-size: var(--fs-section); }
.demo-status { padding: var(--sp-1) var(--sp-2); border-radius: var(--r-control); background: var(--bento-tint); color: var(--c-primary); }
.demo-tabs { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 2px; padding: 3px; border: 1px solid var(--c-line); background: var(--bento-tint); border-radius: var(--r-control); }
.demo-tabs button { min-height: 44px; padding: 0 var(--sp-1); border: 1px solid transparent; border-radius: 8px; background: transparent; color: var(--c-ink-2); font: inherit; font-weight: 650; cursor: pointer; }
.demo-tabs button[aria-pressed="true"] { border-color: var(--c-selected-line); background: var(--c-white); color: var(--c-primary); }
.demo-content { display: grid; align-content: start; min-height: 210px; overflow-wrap: anywhere; }
.demo-product { gap: var(--sp-3); padding: var(--sp-2) 0 var(--sp-3); }
.demo-product img { border-radius: 8px; object-fit: cover; }
.demo-product small { display: block; color: var(--c-ink-2); }
dl { display: grid; gap: var(--sp-2); }
dl div { display: grid; gap: var(--sp-1); padding: var(--sp-2) var(--sp-3); border: 1px solid var(--c-line); border-radius: 10px; background: var(--c-frost); }
dt { color: var(--c-ink-2); font-size: .84rem; }
dd { font-weight: 650; }
.product-photo img { display: block; width: 100%; height: clamp(164px, 18vw, 219px); object-fit: cover; border-radius: var(--r-control); }
.product-photo figcaption { padding-top: var(--sp-1); color: var(--c-ink-2); }
.demo-link { display: inline-flex; align-items: center; justify-self: start; gap: var(--sp-2); min-height: 44px; color: var(--c-primary); font-weight: 700; text-decoration: none; }
:is(button,a):focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
