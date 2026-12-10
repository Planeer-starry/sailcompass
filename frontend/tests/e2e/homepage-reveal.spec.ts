import { expect, test } from '@playwright/test'

test('首页首屏错峰从模糊到清晰，滚动后工作流才入场', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.addInitScript(() => {
    document.addEventListener('animationstart', event => {
      if (!(event.target instanceof HTMLElement) || !event.animationName.startsWith('home-reveal')) return
      const target = event.target
      const animation = target.getAnimations().find(item => item instanceof CSSAnimation && item.animationName === event.animationName)
      const effect = animation?.effect as KeyframeEffect | undefined
      if (effect?.getKeyframes()[0]?.filter?.toString().startsWith('blur(')) {
        target.dataset.revealDelay = String(effect.getTiming().delay)
      }
    })
  })
  await page.goto('/')
  // Replay gives the same entrance sequence even if the first paint skipped motion under load.
  await page.getByRole('button', { name: '重播首页动画' }).click()
  await expect(page.locator('#home-title')).toHaveAttribute('data-reveal-delay', '0')
  await expect(page.locator('.hero-actions')).toHaveAttribute('data-reveal-delay', '100')
  await expect(page.locator('#home-demo')).toHaveAttribute('data-reveal-delay', '210')

  const steps = page.locator('.workflow-steps li')
  await expect(steps.first()).not.toHaveAttribute('data-reveal-delay')
  await steps.first().scrollIntoViewIfNeeded()
  await expect(steps.first()).toHaveAttribute('data-reveal-delay', '42')
  await expect(steps.last()).toHaveAttribute('data-reveal-delay', '168')
  await expect(steps.first()).not.toHaveAttribute('data-home-in-view')
  await expect(steps.first()).toHaveCSS('filter', 'none')
})

test('首页数据骨架在成功、空结果和失败后退出，减少动态效果时保持静态', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  let release!: () => void
  const ready = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/v1/catalog', async route => {
    await ready
    await route.fulfill({ json: { platforms: [{ group: '电商平台', items: ['Amazon'] }] } })
  })
  await page.route(url => url.pathname === '/api/v1/tasks', async route => {
    await ready
    await route.fulfill({ json: { tasks: [] } })
  })
  await page.route('**/api/v1/plans', async route => {
    await ready
    await route.fulfill({ status: 503, json: { error: { code: 'UNAVAILABLE', message: 'API unavailable' } } })
  })

  try {
    await page.goto('/')
    await expect(page.locator('.platform-skeleton [data-skeleton]')).toHaveCount(6)
    await expect(page.locator('.report-card [data-skeleton]')).toHaveCount(8)
    await expect(page.locator('.pricing-grid [data-skeleton]')).toHaveCount(8)
    await expect(page.locator('.platform-skeleton .skeleton-block').first()).toHaveCSS('animation-name', 'none')
    await expect(page.locator('.hero-actions')).toHaveCSS('animation-name', 'none')
  } finally {
    release()
  }

  await expect(page.locator('#workspace-main [data-skeleton]')).toHaveCount(0)
  await expect(page.getByRole('listitem').filter({ hasText: /^Amazon$/ })).toBeVisible()
  await expect(page.getByText('生成报告或保存草稿后会显示在这里。')).toBeVisible()
  await expect(page.getByText('暂时无法读取套餐，详细权益可在专业版页面查看。')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
})
