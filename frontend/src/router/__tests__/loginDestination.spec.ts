import { describe, expect, it, beforeEach } from 'vitest'
import { createMemoryHistory, createRouter, type RouteLocationNormalized, type Router } from 'vue-router'
import {
  entryOptions,
  loginDestination,
  readEntryPreference,
  rememberWorkspacePage,
  saveEntryPreference,
} from '../loginDestination'

const STUB = { template: '<div />' }

function buildRouter(): Router {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'Home', component: STUB },
      { path: '/home', name: 'UserHome', component: STUB },
      { path: '/workspace', name: 'AiWorkspace', component: STUB },
      { path: '/warehouse-risk', name: 'WarehouseRisk', meta: { glacierTool: true }, component: STUB },
      { path: '/report/:taskId', name: 'Report', component: STUB },
      { path: '/plans', name: 'Plans', component: STUB },
      { path: '/:pathMatch(.*)*', name: 'NotFound', component: STUB },
    ],
  })
}

const OWNER = 'user-entry-1'

beforeEach(() => {
  localStorage.clear()
})

describe('默认登录页偏好（5.5 默认首页机制）', () => {
  it('提供 首页 / AI 工作台 / 上次访问的页面 三个选项', () => {
    expect(entryOptions.map((option) => option.value)).toEqual(['home', 'workspace', 'last'])
    expect(entryOptions.map((option) => option.label)).toEqual(['首页', 'AI 工作台', '上次访问的页面'])
  })

  it('未设置时默认回首页；非法值被忽略并保持首页', () => {
    expect(readEntryPreference(OWNER)).toBe('home')
    expect(saveEntryPreference(OWNER, 'not-a-page')).toBe(false)
    expect(readEntryPreference(OWNER)).toBe('home')
  })

  it('首页 / AI 工作台偏好决定登录后的落点', async () => {
    const router = buildRouter()
    expect(saveEntryPreference(OWNER, 'workspace')).toBe(true)
    expect(readEntryPreference(OWNER)).toBe('workspace')
    expect(loginDestination(OWNER, router)).toEqual({ name: 'AiWorkspace' })
    saveEntryPreference(OWNER, 'home')
    expect(loginDestination(OWNER, router)).toEqual({ name: 'UserHome' })
    // 偏好按账号隔离
    expect(readEntryPreference('another-owner')).toBe('home')
  })

  it('上次访问：只记住工作区页面，登录时回到该路径', async () => {
    const router = buildRouter()
    saveEntryPreference(OWNER, 'last')
    rememberWorkspacePage(OWNER, router.resolve('/warehouse-risk') as unknown as RouteLocationNormalized)
    expect(loginDestination(OWNER, router)).toBe('/warehouse-risk')
    rememberWorkspacePage(OWNER, router.resolve('/report/abc123') as unknown as RouteLocationNormalized)
    expect(loginDestination(OWNER, router)).toBe('/report/abc123')
  })

  it('非工作区页面（Plans / 未知路径）不会被记成上次访问；无记录时回首页', async () => {
    const router = buildRouter()
    saveEntryPreference(OWNER, 'last')
    rememberWorkspacePage(OWNER, router.resolve('/plans') as unknown as RouteLocationNormalized)
    rememberWorkspacePage(OWNER, router.resolve('/not-a-real-page') as unknown as RouteLocationNormalized)
    expect(loginDestination(OWNER, router)).toEqual({ name: 'UserHome' })
  })

  it('存储不可用时不抛错（回退默认首页）', () => {
    const original = Object.getOwnPropertyDescriptor(Storage.prototype, 'getItem')
    try {
      Object.defineProperty(Storage.prototype, 'getItem', { configurable: true, value: () => { throw new Error('blocked') } })
      expect(readEntryPreference(OWNER)).toBe('home')
    } finally {
      if (original) Object.defineProperty(Storage.prototype, 'getItem', original)
    }
  })
})
