<template>
  <section class="about workspace-readable">
    <header class="workspace-header">
      <WorkspaceHeading feature="about" title="出海罗盘">
        <template #kicker><p>关于</p></template>
        <p class="lead">面向出海工厂和跨境卖家的 AI 工作台。上架前审阅商品、市场与文案，上架后结合库存、销量和税费判断补货风险。</p>
      </WorkspaceHeading>
    </header>

    <section class="flow-section" aria-labelledby="flow-title">
      <h2 id="flow-title" class="section-title">四段工作流</h2>
      <ol class="flow">
        <template v-for="(stage, index) in REPORT_STAGES" :key="stage">
          <li class="flow-step bento-card">
            <span class="flow-no">{{ index + 1 }}</span>
            <h3 class="flow-title">{{ STAGE_LABELS[stage] }}</h3>
            <p class="flow-text">{{ descriptions[stage] }}</p>
          </li>
          <li v-if="index < REPORT_STAGES.length - 1" class="flow-arrow" aria-hidden="true"></li>
        </template>
      </ol>
    </section>

    <section class="risk-card bento-card" aria-labelledby="risk-title">
      <header class="risk-head">
        <h2 id="risk-title" class="risk-title">风险卡</h2>
        <span class="risk-badge">红 · 必须处理</span>
      </header>
      <p class="risk-sample">示例 · 产品宣传用语</p>
      <p class="risk-text">上架文案写着「保温 48 小时」，商品资料里没有测试依据。请补充证据或调整文案。</p>
      <dl class="risk-meta">
        <div class="risk-row">
          <dt>风险等级</dt>
          <dd>红</dd>
        </div>
        <div class="risk-row">
          <dt>需人工核实</dt>
          <dd>是</dd>
        </div>
        <div class="risk-row">
          <dt>处理状态</dt>
          <dd class="risk-status">待处理</dd>
        </div>
      </dl>
      <p class="risk-hint">逐条人工确认红黄风险，完成处理后才能导出报告。</p>
    </section>

    <nav class="actions">
      <router-link to="/report" class="back-link">返回工作台</router-link>
    </nav>
  </section>
</template>

<script setup lang="ts">
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import { REPORT_STAGES, STAGE_LABELS } from '@/data/reportWorkflow'

const descriptions = {
  product: '梳理商品规格、卖点和适用场景，标出待补充的资料。',
  insight: '分析目标市场的需求与竞争，查看机会评分及其依据。',
  listing: '按市场和平台生成标题、五点描述、详情和关键词。',
  compliance: '对照前三段内容核验认证、标签与宣传用语，逐项标注风险。',
}
</script>

<style scoped>

.section-title {
  margin: 0 0 var(--sp-3);
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.flow {
  display: flex;
  flex-wrap: wrap;
  align-items: stretch;
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
  min-width: 0;
}

.flow-step {
  flex: 1 1 150px;
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  min-width: 0;
  padding: var(--sp-3);
}

.flow-no {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--c-selected);
  color: var(--c-primary);
  font-size: var(--fs-body);
  line-height: 1;
  font-weight: 600;
}

.flow-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.flow-text {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.flow-arrow {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-ink-2);
  font-size: var(--fs-section-m);
  line-height: var(--lh-section-m);
}

.flow-arrow::before {
  content: '→';
}

.risk-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-4);

  min-width: 0;
}

.risk-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--sp-2);
}

.risk-title {
  margin: 0;
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.risk-badge {
  padding: var(--sp-1) var(--sp-2);
  border-radius: var(--r-control);
  background: var(--c-red-bg);
  color: var(--c-red);
  font-size: var(--fs-body);
  line-height: 1.2;
}

.risk-sample,
.risk-text,
.risk-hint {
  margin: 0;
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.risk-sample {
  color: var(--c-ink-2);
}

.risk-text {
  color: var(--c-ink);
  font-weight: 600;
}

.risk-hint {
  color: var(--c-ink-2);
}

.risk-meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-1) var(--sp-4);
  margin: 0;
  padding: var(--sp-2) var(--sp-3);
  background: var(--c-red-bg);
  border-radius: var(--r-control);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.risk-row {
  display: flex;
  gap: var(--sp-2);
  min-width: 0;
}

.risk-row dt {
  color: var(--c-ink-2);
}

.risk-row dd {
  margin: 0;
  color: var(--c-ink);
}

.risk-status {
  color: var(--c-red);
}

.actions {
  padding-top: var(--sp-3);
  border-top: 1px solid var(--c-line);
}

.back-link {
  display: inline-flex;
  align-items: center;
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-primary);
  border-radius: var(--r-control);
  background: var(--c-primary);
  color: var(--c-card);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  text-decoration: none;
}

.back-link:hover {
  background: var(--c-primary-hover);
}

.back-link:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

@media (max-width: 767px) {
  .flow {
    flex-direction: column;
  }

  .flow-arrow {
    justify-content: flex-start;
    padding-left: var(--sp-4);
  }

  .flow-arrow::before {
    content: '↓';
  }
}
</style>
