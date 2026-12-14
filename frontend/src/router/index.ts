import { createRouter, createWebHashHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
// 首页同步加载，工作台和其他视图在进入相应路由时按需加载。
import Home from '@/views/Home.vue'
import { installRouteTransitions, scrollWithRouteTransition } from './routeTransitions'

// All four sections appear as AI tools on the homepage, but share one ReportHub view.
const reportHubMeta = { glacierTool: true, reportHub: true }

const routes: RouteRecordRaw[] = [
  { path: '/', name: 'Home', component: Home },
  { path: '/home', name: 'UserHome', component: Home },
  { path: '/workspace', name: 'AiWorkspace', component: () => import('@/views/UserWorkspace.vue') },
  {
    path: '/report',
    name: 'Workbench',
    meta: { glacierTool: true },
    component: () => import('@/views/Workbench.vue'),
    props: (route) => ({
      initialMode: route.query.mode, initialCategory: route.query.category, initialSection: route.query.section,
      initialDraft: route.query.draft, initialExample: route.query.example === '1',
    }),
  },
  { path: '/projects/:taskId', name: 'ProductProject', component: () => import('@/views/ProductProject.vue'), props: true },
  { path: '/drafts', name: 'ReportDrafts', component: () => import('@/views/ReportDrafts.vue') },
  { path: '/report/:taskId', name: 'Report', component: () => import('@/views/Report.vue') },
  { path: '/report/:taskId/:section', name: 'ReportSection', component: () => import('@/views/Report.vue') },
  { path: '/products', name: 'ProductOverview', meta: reportHubMeta, component: () => import('@/views/ReportHub.vue'), props: { section: 'product' } },
  { path: '/insights', name: 'MarketInsights', meta: reportHubMeta, component: () => import('@/views/ReportHub.vue'), props: { section: 'insight' } },
  { path: '/listing', name: 'ListingOverview', meta: reportHubMeta, component: () => import('@/views/ReportHub.vue'), props: { section: 'listing' } },
  { path: '/compliance', name: 'ComplianceOverview', meta: reportHubMeta, component: () => import('@/views/ReportHub.vue'), props: { section: 'compliance' } },
  { path: '/ask', name: 'Ask', meta: { glacierTool: true }, component: () => import('@/views/Ask.vue'), props: (route) => ({ initialQuestion: route.query.q }) },
  { path: '/compare', name: 'CompetitorCompare', meta: { glacierTool: true }, component: () => import('@/views/CompetitorCompare.vue') },
  { path: '/translate', name: 'Translate', meta: { glacierTool: true }, component: () => import('@/views/Translate.vue') },
  { path: '/image', name: 'ImageStudio', meta: { glacierTool: true }, component: () => import('@/views/ImageStudio.vue'), props: (route) => ({
    report: route.query.report, mode: route.query.mode, project: route.query.project === '1', gallery: route.query.gallery,
    assistant: route.query.assistant, targetMarket: route.query.targetMarket,
  }) },
  { path: '/help', name: 'Help', component: () => import('@/views/Help.vue') },
  { path: '/about', name: 'About', component: () => import('@/views/About.vue') },
  { path: '/skills', redirect: { name: 'Skills' } },
  { path: '/account', name: 'Account', component: () => import('@/views/Account.vue') },
  { path: '/admin', name: 'AdminConsole', component: () => import('@/views/AdminConsole.vue') },
  { path: '/activity', name: 'Activity', component: () => import('@/views/Operations.vue'), props: { kind: 'activity' } },
  { path: '/strategies', name: 'Strategies', component: () => import('@/views/Operations.vue'), props: { kind: 'strategies' } },
  { path: '/sales-forecast', name: 'SalesForecast', meta: { glacierTool: true }, component: () => import('@/views/SalesForecast.vue') },
  { path: '/sales-forecast/opportunity/:opportunityId', name: 'SelectionOpportunity', component: () => import('@/views/SelectionOpportunity.vue') },
  { path: '/sales-forecast/research/:jobId/product/:productId', name: 'MarketResearchProduct', component: () => import('@/views/MarketResearchProduct.vue') },
  { path: '/warehouse-risk', name: 'WarehouseRisk', meta: { glacierTool: true }, component: () => import('@/views/WarehouseRisk.vue') },
  {
    path: '/brand-operations', name: 'BrandOperations', component: () => import('@/views/BrandOperations.vue'),
    meta: { glacierTool: true },
    props: (route) => ({ report: route.query.report, project: route.query.project === '1' }),
  },
  { path: '/plans', name: 'Plans', component: () => import('@/views/Plans.vue') },
  { path: '/settings', name: 'Settings', component: () => import('@/views/Settings.vue') },
  { path: '/settings/personal-api', name: 'PersonalApi', component: () => import('@/views/PersonalApi.vue') },
  { path: '/settings/skills', name: 'Skills', component: () => import('@/views/Skills.vue') },
  { path: '/settings/compliance-rules', name: 'ComplianceRules', component: () => import('@/views/ComplianceRules.vue') },
  { path: '/settings/compliance-watch', name: 'ComplianceWatch', component: () => import('@/views/ComplianceWatch.vue') },
  { path: '/certificates', name: 'CertificateVerification', meta: { glacierTool: true }, component: () => import('@/views/CertificateVerification.vue'), props: (route) => ({ report: route.query.report, project: route.query.project === '1' }) },
  { path: '/:pathMatch(.*)*', name: 'NotFound', component: Home },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
  scrollBehavior: scrollWithRouteTransition,
})

installRouteTransitions(router)

export default router
