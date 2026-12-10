import { expect, test } from '@playwright/test'

for (const { width, reducedMotion } of [
  { width: 1440, reducedMotion: 'no-preference' },
  { width: 375, reducedMotion: 'reduce' },
] as const) {
  test(`通知在 ${width}px 锚定铃铛，展开后标记已读，按 Esc 收起`, async ({ page }) => {
    await page.setViewportSize({ width, height: 740 })
    await page.emulateMedia({ reducedMotion })
    let unread = 1
    await page.route(/\/api\/v1\/notifications\?/, route => route.fulfill({
      json: {
        unread_count: unread,
        items: [{ id: 'release', title: '出海报告已生成', message: '316 不锈钢保温杯', read: !unread, created_at: '2026-12-10T00:00:00Z' }],
      },
    }))
    await page.route('**/api/v1/notifications/release/read', route => {
      unread = 0
      return route.fulfill({ json: { unread_count: 0 } })
    })
    await page.goto('/')
    const bell = page.locator('.notifications summary')
    const panel = page.locator('#notification-panel')
    await expect(bell).toHaveAttribute('aria-label', '通知，1 条未读')
    await bell.press('Enter')
    await expect(panel.getByText('出海报告已生成')).toBeVisible()
    await expect(bell).toHaveAttribute('aria-expanded', 'true')
    await expect(bell).toHaveAttribute('aria-label', '通知')
    await expect.poll(() => panel.evaluate(node => {
      const bell = node.parentElement!.querySelector('summary')!.getBoundingClientRect()
      const bounds = node.getBoundingClientRect()
      const anchor = parseFloat(getComputedStyle(node).getPropertyValue('--notice-point'))
      return {
        below: Math.round(bounds.top - bell.bottom),
        insideViewport: bounds.left >= 11 && bounds.right <= document.documentElement.clientWidth - 11,
        pointsAtBell: Math.abs(bounds.left + anchor - bell.left - bell.width / 2) < 1,
        rightAligned: Math.abs(bounds.right - bell.right) < 1,
      }
    })).toEqual({ below: 10, insideViewport: true, pointsAtBell: true, rightAligned: width === 1440 })

    await bell.press('Escape')
    await expect(panel).toHaveCount(0)
    await expect(bell).toBeFocused()
    await expect(bell).toHaveAttribute('aria-expanded', 'false')
  })
}
