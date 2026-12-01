<template>
  <section class="help">
    <header class="help-head">
      <p class="kicker">使用帮助</p>
      <h1 class="title">三步拿到出海四项报告</h1>
    </header>

    <ol class="steps">
      <li class="step">
        <h2 class="step-title">1. 填资料</h2>
        <p class="step-text">在「开始」页填写产品、卖点、目标站点和语言，填得越具体报告越准。</p>
      </li>
      <li class="step">
        <h2 class="step-title">2. 生成报告</h2>
        <p class="step-text">提交后依次产出市场洞察、上架文案、合规体检和交叉质检，可实时查看进度。</p>
      </li>
      <li class="step">
        <h2 class="step-title">3. 复核与导出</h2>
        <p class="step-text">逐条处理红黄风险，按需改写段落或追问，确认后再导出交付。</p>
      </li>
    </ol>

    <section class="glossary" aria-label="术语表">
      <h2 class="section-title">术语表</h2>
      <p class="section-hint">点术语展开大白话解释。</p>
      <ul class="glossary-list">
        <li v-for="entry in GLOSSARY" :key="entry.term" class="glossary-item">
          <GlossaryTip :term="entry.term" :tip="entry.tip" />
        </li>
      </ul>
    </section>
  </section>
</template>

<script setup lang="ts">
import GlossaryTip from '@/components/report/GlossaryTip.vue'
import { GLOSSARY } from '@/data/glossary'
</script>

<style scoped>
.help {
  display: flex;
  flex-direction: column;
  gap: var(--sp-6);
  max-width: 860px;
}

.help-head {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.kicker {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-title);
  line-height: var(--lh-title);
  overflow-wrap: anywhere;
}

.steps {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.step {
  padding: var(--sp-3) var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.step-title {
  margin: 0 0 var(--sp-1);
  color: var(--c-ink);
  font-size: var(--fs-section-m);
  line-height: var(--lh-section-m);
}

.step-text {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.glossary {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.section-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.section-hint {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.glossary-list {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.glossary-item {
  max-width: 100%;
}

/* ≤767px（含 375）术语单列，避免横向滚动。 */
@media (max-width: 767px) {
  .glossary-item {
    width: 100%;
  }
}
</style>