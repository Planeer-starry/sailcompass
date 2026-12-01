<template>
  <section class="about">
    <header class="head">
      <p class="kicker">关于</p>
      <h1 class="title">出海罗盘</h1>
      <p class="lead">把上架前该想清楚的事一次做完：选市场、写文案、查合规、做质检。</p>
    </header>

    <section class="flow-section" aria-labelledby="flow-title">
      <h2 id="flow-title" class="section-title">四段工作流</h2>
      <ol class="flow">
        <li class="flow-step">
          <span class="flow-no">1</span>
          <h3 class="flow-title">市场洞察</h3>
          <p class="flow-text">先判断这个市场值不值得做、卖给谁、靠什么卖。</p>
        </li>
        <li class="flow-arrow" aria-hidden="true"></li>
        <li class="flow-step">
          <span class="flow-no">2</span>
          <h3 class="flow-title">上架文案</h3>
          <p class="flow-text">生成标题、五点描述、详情和关键词，可直接改写到交付。</p>
        </li>
        <li class="flow-arrow" aria-hidden="true"></li>
        <li class="flow-step">
          <span class="flow-no">3</span>
          <h3 class="flow-title">合规体检</h3>
          <p class="flow-text">认证、标签、宣传用语逐项排雷，红黄风险分级提示。</p>
        </li>
        <li class="flow-arrow" aria-hidden="true"></li>
        <li class="flow-step">
          <span class="flow-no">4</span>
          <h3 class="flow-title">交叉质检</h3>
          <p class="flow-text">换一个视角检查前三份报告，找出自相矛盾的地方。</p>
        </li>
      </ol>
    </section>

    <section class="risk-card" aria-labelledby="risk-title">
      <header class="risk-head">
        <h2 id="risk-title" class="risk-title">风险卡</h2>
        <span class="risk-badge">红 · 必须处理</span>
      </header>
      <p class="risk-sample">示例：欧盟站 · 便携咖啡机</p>
      <p class="risk-text">缺少 CE 认证，未补齐前不能上架。</p>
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
          <dd class="risk-status">待人工确认</dd>
        </div>
      </dl>
      <p class="risk-hint">AI 只负责列出风险，最终必须由你人工确认并逐条表态。</p>
    </section>

    <nav class="actions">
      <router-link to="/report" class="back-link">返回工作台</router-link>
    </nav>
  </section>
</template>

<style scoped>
.about {
  display: flex;
  flex-direction: column;
  gap: var(--sp-6);
  max-width: 860px;
  min-width: 0;
}

.head {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  min-width: 0;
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
}

.lead {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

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
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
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
  background: var(--c-card);
  border: 1px solid var(--c-red);
  border-radius: var(--r-card);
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