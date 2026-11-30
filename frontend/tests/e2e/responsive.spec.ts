import { test, expect } from '@playwright/test'

const WIDTHS = [1280, 768, 375]
const ROUTES = [
  { name: 'home', path: '/' },
  { name: 'report', path: '/#/report' },
]

for (const width of WIDTHS) {
  for (const route of ROUTES) {
    test(`no horizontal scroll @ ${width}px ${route.name}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
      await page.goto(route.path)
      await page.waitForLoadState('domcontentloaded')

      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      )
      expect(overflow, `scrollWidth 超出 innerWidth ${width}/${route.name}`).toBeLessThanOrEqual(0)

      // 顶栏始终以文字显示模式（后端不可达时回退「演示模式」）
      await expect(page.getByText(/演示模式|真实模型/).first()).toBeVisible()

      await page.screenshot({
        path: `../docs/screenshots/M2/${width}-${route.name}.png`,
        fullPage: true,
      })
    })
  }
}