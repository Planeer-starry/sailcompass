<template>
  <section class="help workspace-readable">
    <header class="workspace-header">
      <WorkspaceHeading feature="help" title="三步拿到出海四项报告">
        <template #kicker><p>使用帮助</p></template>
      </WorkspaceHeading>
    </header>

    <ol class="steps">
      <li class="step bento-card">
        <h2 class="step-title">1. 填商品资料</h2>
        <p class="step-text">在报告工作台填写商品。可导入表格、商品链接或拍照填表，识别结果可核对后再提交。</p>
      </li>
      <li class="step bento-card">
        <h2 class="step-title">2. 生成并审阅</h2>
        <p class="step-text">依次完成产品分析、市场洞察和 Listing 优化，再由合规检测核验前三段。可以在报告里改写或追问。</p>
      </li>
      <li class="step bento-card">
        <h2 class="step-title">3. 复核与导出</h2>
        <p class="step-text">改写前三段后需重新核验。处理完待办的红黄风险，即可导出 Word 或 PDF。</p>
      </li>
    </ol>

    <GlossaryPanel title="术语表" :entries="GLOSSARY" />
  </section>
</template>

<script setup lang="ts">
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import GlossaryPanel from '@/components/report/GlossaryPanel.vue'
import { GLOSSARY } from '@/data/glossary'
</script>

<style scoped>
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
</style>
