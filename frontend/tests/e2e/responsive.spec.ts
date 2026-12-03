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

for (const width of [1280, 375]) {
  test(`追问框保留焦点并可按回车发送 @ ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await page.route('**/api/v1/auth/session', (route) => route.fulfill({
      json: { user: null, ai: { text: false, vision: false, image: false } },
    }))
    await page.route('**/api/v1/tasks/chat-regression', (route) => route.fulfill({
      json: {
        task: {
          id: 'chat-regression', status: 'done', stage: '', progress: 100, error: '', created: 0, demo: false,
          info: { product: '保温杯', selling_points: '', params: '', category: '', platform: '', market: '', languages: [] },
          sections: { insight: '## 市场机会', listing: '## 上架资料', compliance: '', quality: '' },
          compliance_rows: [],
        },
      },
    }))
    await page.route('**/api/v1/tasks/chat-regression/chat', (route) => {
      expect(route.request().postDataJSON()).toEqual({ section: 'listing', question: '可以突出什么卖点？' })
      return route.fulfill({ json: { answer: '优先说明使用场景。' } })
    })
    await page.goto('/#/report/chat-regression/listing')

    const input = page.getByRole('textbox', { name: '追问本段' })
    await input.fill('可以突出什么卖点？')
    await expect(input).toBeFocused()
    await expect(page.getByRole('main')).toBeVisible()
    await input.press('Enter')
    await expect(page.getByText('优先说明使用场景。')).toBeVisible()
  })
}
