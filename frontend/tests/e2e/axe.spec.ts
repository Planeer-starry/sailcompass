import { test, expect } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

// a11y 回归：核心 6 路由在 1280 宽度下 critical/serious 违规必须为 0。
// 后端以 dist + memory 服务（对齐既有 E2E），baseURL=http://127.0.0.1:8010。

const ROUTES = ['/', '/#/report', '/#/ask', '/#/translate', '/#/image', '/#/settings']
const BLOCKING_IMPACTS = ['critical', 'serious']

function describeViolations(violations: { impact: string | null; id: string; nodes: unknown[] }[]): string {
  return violations.map((item) => `${item.id}(${item.impact}, ${item.nodes.length} 节点)`).join('; ')
}

for (const route of ROUTES) {
  test(`axe：${route} 无 critical/serious 违规`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await page.goto(route, { waitUntil: 'domcontentloaded' })
    // 等 Vue 挂载与首屏异步数据（枚举/首页统计）落地后再扫描。
    await page.waitForTimeout(800)

    const results = await new AxeBuilder({ page }).analyze()
    const blocking = results.violations.filter((item) =>
      BLOCKING_IMPACTS.includes(item.impact ?? ''),
    )
    const recorded = results.violations.filter(
      (item) => !BLOCKING_IMPACTS.includes(item.impact ?? ''),
    )
    if (recorded.length) {
      console.log(`[axe][${route}] 记录 minor/moderate：${describeViolations(recorded)}`)
    }

    expect(
      blocking.map((item) => item.id),
      `[axe][${route}] critical/serious 违规：${describeViolations(blocking)}`,
    ).toEqual([])
  })
}