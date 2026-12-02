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

const routes: RouteRecordRaw[] = [
  { path: '/', name: 'Home', component: Home },
  {
    path: '/report',
    name: 'Workbench',
    component: Workbench,
    props: (route) => ({ initialMode: route.query.mode }),
  },
  { path: '/report/:taskId', name: 'Report', component: Report },
  { path: '/report/:taskId/:section', name: 'ReportSection', component: Report },
  { path: '/ask', name: 'Ask', component: Ask },
  { path: '/compare', name: 'CompetitorCompare', component: () => import('@/views/CompetitorCompare.vue') },
  { path: '/translate', name: 'Translate', component: Translate },
  { path: '/image', name: 'ImageStudio', component: ImageStudio },
  { path: '/help', name: 'Help', component: Help },
  { path: '/about', name: 'About', component: About },
  { path: '/account', name: 'Account', component: () => import('@/views/Account.vue') },
  { path: '/settings', name: 'Settings', component: Settings },
  { path: '/settings/compliance-rules', name: 'ComplianceRules', component: () => import('@/views/ComplianceRules.vue') },
  { path: '/:pathMatch(.*)*', name: 'NotFound', component: Home },
]

export default createRouter({
  history: createWebHashHistory(),
  routes,
})
