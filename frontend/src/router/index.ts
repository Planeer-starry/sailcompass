import { createRouter, createWebHashHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import Home from '@/views/Home.vue'
import Workbench from '@/views/Workbench.vue'
import Report from '@/views/Report.vue'
import Ask from '@/views/Ask.vue'
import Translate from '@/views/Translate.vue'
import ImageStudio from '@/views/ImageStudio.vue'
import Help from '@/views/Help.vue'
import About from '@/views/About.vue'
import Settings from '@/views/Settings.vue'
import { installRouteTransitions, scrollWithRouteTransition } from './routeTransitions'

const routes: RouteRecordRaw[] = [
  { path: '/', name: 'Home', component: Home },
  {
    path: '/report',
    name: 'Workbench',
    component: Workbench,
    props: (route) => ({ initialMode: route.query.mode, initialCategory: route.query.category, initialSection: route.query.section, initialDraft: route.query.draft }),
  },
  { path: '/drafts', name: 'ReportDrafts', component: () => import('@/views/ReportDrafts.vue') },
  { path: '/report/:taskId', name: 'Report', component: Report },
  { path: '/report/:taskId/:section', name: 'ReportSection', component: Report },
  { path: '/products', name: 'ProductOverview', component: () => import('@/views/ReportHub.vue'), props: { section: 'product' } },
  { path: '/insights', name: 'MarketInsights', component: () => import('@/views/ReportHub.vue'), props: { section: 'insight' } },
  { path: '/listing', name: 'ListingOverview', component: () => import('@/views/ReportHub.vue'), props: { section: 'listing' } },
  { path: '/compliance', name: 'ComplianceOverview', component: () => import('@/views/ReportHub.vue'), props: { section: 'compliance' } },
  { path: '/ask', name: 'Ask', component: Ask, props: (route) => ({ initialQuestion: route.query.q }) },
  { path: '/compare', name: 'CompetitorCompare', component: () => import('@/views/CompetitorCompare.vue') },
  { path: '/translate', name: 'Translate', component: Translate },
  { path: '/image', name: 'ImageStudio', component: ImageStudio, props: (route) => ({ report: route.query.report }) },
  { path: '/help', name: 'Help', component: Help },
  { path: '/about', name: 'About', component: About },
  { path: '/skills', redirect: { name: 'Skills' } },
  { path: '/account', name: 'Account', component: () => import('@/views/Account.vue') },
  { path: '/admin', name: 'AdminConsole', component: () => import('@/views/AdminConsole.vue') },
  { path: '/activity', name: 'Activity', component: () => import('@/views/Operations.vue'), props: { kind: 'activity' } },
  { path: '/strategies', name: 'Strategies', component: () => import('@/views/Operations.vue'), props: { kind: 'strategies' } },
  { path: '/sales-forecast', name: 'SalesForecast', component: () => import('@/views/SalesForecast.vue') },
  { path: '/warehouse-risk', name: 'WarehouseRisk', component: () => import('@/views/WarehouseRisk.vue') },
  {
    path: '/brand-operations', name: 'BrandOperations', component: () => import('@/views/BrandOperations.vue'),
    props: (route) => ({ report: route.query.report }),
  },
  { path: '/plans', name: 'Plans', component: () => import('@/views/Plans.vue') },
  { path: '/settings', name: 'Settings', component: Settings },
  { path: '/settings/personal-api', name: 'PersonalApi', component: () => import('@/views/PersonalApi.vue') },
  { path: '/settings/skills', name: 'Skills', component: () => import('@/views/Skills.vue') },
  { path: '/settings/compliance-rules', name: 'ComplianceRules', component: () => import('@/views/ComplianceRules.vue') },
  { path: '/settings/compliance-watch', name: 'ComplianceWatch', component: () => import('@/views/ComplianceWatch.vue') },
  { path: '/certificates', name: 'CertificateVerification', component: () => import('@/views/CertificateVerification.vue'), props: (route) => ({ report: route.query.report }) },
  { path: '/:pathMatch(.*)*', name: 'NotFound', component: Home },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
  scrollBehavior: scrollWithRouteTransition,
})

installRouteTransitions(router)

export default router
