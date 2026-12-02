import { expect, test } from '@playwright/test'

test('竞品分析加载期间的滚动不会抢占侧栏导航', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 830 })
  const compareModule = /\/(?:src\/views\/CompetitorCompare\.vue|assets\/CompetitorCompare-[^/]+\.js)(?:\?|$)/
  let resolveModule!: () => void
  const delayedModule = new Promise<void>((resolve) => { resolveModule = resolve })
  await page.route(compareModule, async (route) => {
    await delayedModule
    await route.continue()
  })
  await page.goto('/#/')
  const rail = page.getByRole('navigation', { name: '主导航' })
  const compare = rail.getByRole('link', { name: '竞品分析' })
  const moduleRequested = page.waitForRequest(compareModule)

  try {
    await compare.click()
    await moduleRequested
    const switched = await page.locator('.page-surface').evaluate(async (surface) => {
      window.scrollTo(0, document.documentElement.scrollHeight)
      for (let index = 0; index < 3; index++) {
        surface.dispatchEvent(new WheelEvent('wheel', { bubbles: true, cancelable: true, deltaY: 120 }))
      }
      await new Promise(requestAnimationFrame)
      return surface.hasAttribute('data-page-switching')
    })
    expect(switched).toBe(false)
  } finally {
    resolveModule()
  }

  await expect(page.getByRole('heading', { name: '竞品对比', exact: true })).toBeVisible()
  await rail.getByRole('link', { name: '产品分析' }).click()
  await expect(page.getByRole('heading', { name: '产品分析', exact: true })).toBeVisible()
  await compare.click()
  await expect(page.getByRole('heading', { name: '竞品对比', exact: true })).toBeVisible()
  await expect(compare).toHaveAttribute('aria-current', 'page')
  await expect.poll(() => rail.evaluate((nav) => {
    const highlight = nav.querySelector('.rail-highlight')
    const active = nav.querySelector('[data-rail-active]')
    return highlight && active
      ? Math.round(highlight.getBoundingClientRect().top - active.getBoundingClientRect().top)
      : null
  })).toBe(0)
})
