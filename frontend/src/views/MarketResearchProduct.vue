<template>
  <main class="selection-workspace">
    <PageHeader feature="insights" :title="detail?.product.product_name || '联网商品详情'">
      <p v-if="detail" class="muted">{{ detail.product.source_name }} · 采集时间 {{ time(detail.product.collected_at) }}</p>
      <template #actions>
        <RouterLink class="action-button" :to="{ name: 'SalesForecast', query: { view: 'opportunities', research: String(route.params.jobId) } }">返回联网调研</RouterLink>
      </template>
    </PageHeader>
    <p v-if="loading" role="status">正在读取商品详情…</p>
    <p v-if="error" class="selection-error" role="alert">{{ error }}</p>
    <template v-if="detail">
      <section class="selection-panel">
        <h2>来源商品与报价</h2>
        <dl class="detail-grid">
          <div><dt>品牌</dt><dd>{{ detail.product.brand ?? '来源未提供' }}</dd></div>
          <div><dt>目标市场</dt><dd>{{ detail.product.market ?? '待核验' }}</dd></div>
          <div><dt>销售平台</dt><dd>{{ detail.product.platform ?? '未核验上架渠道' }}</dd></div>
          <div><dt>分类</dt><dd>{{ detail.product.category ?? '来源未提供' }}</dd></div>
          <div><dt>参考报价</dt><dd>{{ detail.product.price == null ? '来源未提供' : `${detail.product.currency} ${detail.product.price}` }}</dd></div>
          <div><dt>商品评价</dt><dd>{{ detail.product.rating ?? '来源未提供' }}<span v-if="detail.product.review_count != null"> · {{ detail.product.review_count }} 条</span></dd></div>
        </dl>
        <ul v-if="detail.product.product_features.length"><li v-for="feature in detail.product.product_features" :key="feature">{{ feature }}</li></ul>
        <div class="actions"><a class="action-button" :href="detail.product.product_url" target="_blank" rel="noopener noreferrer">查看原始商品</a>
          <a v-if="detail.product.source_url !== detail.product.product_url" class="action-button" :href="detail.product.source_url" target="_blank" rel="noopener noreferrer">查看采集来源</a></div>
      </section>
      <section class="selection-panel">
        <header class="selection-head"><h2>选品评分与证据</h2><p>综合评分 {{ detail.score ?? '证据不足' }} · 可评分证据覆盖 {{ detail.coverage }}%</p></header>
        <dl class="detail-grid"><div v-for="(label, metric) in metrics" :key="metric"><dt>{{ label }} · {{ detail.weights[metric] }}%</dt>
          <dd>{{ detail.scores[metric] == null ? '缺少数据' : `${detail.scores[metric]} 分` }}</dd></div></dl>
        <p v-if="detail.sample_competitors != null" class="muted">同来源、市场、平台与类目的其他样本 {{ detail.sample_competitors }} 件。</p>
        <p v-if="detail.price_basis" class="muted">同组 {{ detail.price_basis.sample_size }} 条报价，中位数 {{ detail.product.currency }} {{ detail.price_basis.median }}。价格分反映样本内相对售价。</p>
        <p v-if="detail.demand_evidence" class="muted">需求依据 {{ detail.demand_evidence.source }} · {{ detail.demand_evidence.method }} · {{ detail.demand_evidence.from }} 至 {{ detail.demand_evidence.to }}。
          <a v-if="detail.demand_evidence.source_url" :href="detail.demand_evidence.source_url" target="_blank" rel="noopener noreferrer">查看需求来源</a></p>
        <p class="muted">至少两项可评分指标且权重覆盖达到 50% 才计算综合分，空缺指标保留为缺少数据。</p>
      </section>
      <section class="selection-panel"><h2>与此商品相关的 AI 建议</h2>
        <ul v-if="detail.advice.length"><li v-for="(line, index) in detail.advice" :key="index">{{ line.kind === 'hypothesis' ? 'AI 推测' : 'AI 建议' }} · {{ line.text }}</li></ul>
        <p v-else class="muted">当前报告暂无引用此商品的 AI 建议。</p>
      </section>
    </template>
  </main>
</template>

<script setup lang="ts">
import PageHeader from '@/components/common/PageHeader.vue'
import { ref, shallowRef, watch } from 'vue'
import { useRoute, RouterLink } from 'vue-router'
import { readResearchProduct } from '@/api/endpoints/marketResearch'
import { useSessionStore } from '@/stores/session'

const route = useRoute()
const session = useSessionStore()
const detail = shallowRef<Awaited<ReturnType<typeof readResearchProduct>>>()
const loading = ref(false)
const error = ref('')
const metrics = { demand: '市场需求', competition: '样本竞争', trend: '需求趋势', profit: '价格空间', coverage: '证据覆盖' } as const
function time(value: string) { return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) }

watch(() => [route.params.jobId, route.params.productId, session.user?.id, session.status], async (_, __, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  loading.value = true
  detail.value = undefined
  error.value = ''
  if (session.status === 'checking') return
  try {
    const item = await readResearchProduct(String(route.params.jobId), String(route.params.productId), controller.signal)
    if (!controller.signal.aborted) detail.value = item
  } catch (cause) {
    if (!controller.signal.aborted) error.value = cause instanceof Error ? cause.message : '无法加载商品资料。'
  } finally { if (!controller.signal.aborted) loading.value = false }
}, { immediate: true })
</script>

<style scoped src="../components/dashboard/selection.css"></style>
<style scoped>
.detail-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(150px, 100%), 1fr)); gap: 10px; }
.detail-grid > div { background: #f3f8fc; padding: 10px; border-radius: var(--r-control); }
.detail-grid dt { color: var(--c-ink-2); font-size: .8rem; }
.detail-grid dd { font-weight: 650; }
</style>
