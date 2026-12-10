import { expect, test, type Page } from '@playwright/test'

async function observeFlow(page: Page): Promise<void> {
  await page.addInitScript(() => {
    let previous: string | undefined
    new MutationObserver(() => {
      const root = document.documentElement
      const phase = document.querySelector<HTMLElement>('.glacier-flow')?.dataset.phase
      if (phase && phase !== previous) {
        const home = document.querySelector('.workspace-page:not([inert]) #home-title')
        const entry = `${root.dataset.glacierFlow}:${phase}:${home ? 'home' : 'tool'}`
        root.dataset.flowProof = [root.dataset.flowProof, entry].filter(Boolean).join(' ')
      }
      previous = phase
    }).observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-phase'] })
  })
}

test('首页、生图和历史导航在遮罩覆盖后换页，再显示目标内容', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await observeFlow(page)
  await page.goto('/')
  await page.getByRole('button', { name: '素材与运营' }).click()
  const card = page.locator('#home-tools').getByRole('link', { name: /智能生图/ })
  await card.click()
  await expect(page).toHaveURL(/#\/image$/)
  const flow = page.locator('.glacier-flow')
  const root = page.locator('html')
  await expect(flow).toHaveCount(0)
  await expect(root).toHaveAttribute('data-flow-proof', 'tool:covering:home tool:covered:home tool:revealing:tool')
  await expect(page.locator('#im-product')).toBeEditable()

  await page.goBack()
  await expect(card).toBeInViewport()
  await expect(flow).toHaveCount(0)
  await expect(root).toHaveAttribute('data-flow-proof', /home:covering:tool home:covered:tool home:revealing:home$/)

  await page.goForward()
  await expect(page).toHaveURL(/#\/image$/)
  await expect(flow).toHaveCount(0)
  await expect(root).toHaveAttribute('data-flow-proof', /home:revealing:home tool:covering:home tool:covered:home tool:revealing:tool$/)

  await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: '返回首页', exact: true }).click()
  await expect(root).toHaveAttribute('data-flow-proof', /tool:revealing:tool home:covering:tool home:covered:tool home:revealing:home$/)
  await expect(flow).toHaveCount(0)
})

test('手机无需原生共享转场即可打开 Listing，刷新及直达工具也可访问', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await page.addInitScript(() => {
    Object.defineProperty(document, 'startViewTransition', { value: undefined })
  })
  await observeFlow(page)
  await page.goto('/')
  await page.locator('#home-tools').getByRole('link', { name: /生成 Listing/ }).click()
  await expect(page).toHaveURL(/#\/report\?section=listing$/)
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await expect(page.locator('html')).toHaveAttribute('data-flow-proof', /tool:revealing:tool$/)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  await page.reload()
  await expect(page.getByRole('heading', { name: '生成 Listing' })).toBeVisible()
  await expect(page.locator('html')).not.toHaveAttribute('data-flow-proof', /.+/)
  await page.goto('/#/listing')
  await expect(page.getByRole('heading', { name: 'Listing 优化' })).toBeVisible()
  await expect(page.locator('html')).not.toHaveAttribute('data-flow-proof', /.+/)
  await page.getByRole('navigation', { name: '底部导航' }).getByRole('link', { name: '首页', exact: true }).click()
  await expect(page.getByRole('heading', { name: '做你的第一份出海报告', exact: true })).toBeVisible()
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
})

test('套餐、帮助、首页锚点和工具之间的跳转均不触发流体遮罩', async ({ page }) => {
  await observeFlow(page)
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: '首页导航', exact: true })
  await nav.getByRole('link', { name: 'AI 工具' }).click()
  await expect(page).toHaveURL(/#home-tools$/)
  await page.locator('.home-footer').getByRole('link', { name: '专业版' }).click()
  await expect(page).toHaveURL(/#\/plans$/)
  await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: '返回首页', exact: true }).click()
  await page.locator('.home-footer').getByRole('link', { name: '使用帮助' }).click()
  await expect(page).toHaveURL(/#\/help$/)
  await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: 'Listing 优化' }).click()
  await expect(page).toHaveURL(/#\/listing$/)
  await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: '竞品分析' }).click()
  await expect(page).toHaveURL(/#\/compare$/)
  await expect(page.locator('html')).not.toHaveAttribute('data-flow-proof', /.+/)
})

test('减少动态效果时可直接双向跳转', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await observeFlow(page)
  await page.goto('/')
  await page.locator('#home-tools').getByRole('link', { name: /Listing 优化/ }).click()
  await expect(page).toHaveURL(/#\/listing$/)
  await page.goBack()
  await expect(page.locator('#home-title')).toBeVisible()
  await expect(page.locator('html')).not.toHaveAttribute('data-flow-proof', /.+/)
})

test('动画引擎异常或连续选择时仍完成导航并清除遮罩', async ({ page }) => {
  await page.addInitScript(() => {
    const animate = Element.prototype.animate
    Element.prototype.animate = function (keyframes, options) {
      const motion = animate.call(this, keyframes, options)
      if (this.classList.contains('glacier-flow__bank')) motion.pause()
      return motion
    }
  })
  await page.goto('/')
  await page.locator('#home-tools').getByRole('link', { name: /生成 Listing/ }).click()
  await expect(page.locator('.glacier-flow')).toHaveAttribute('data-phase', 'covering')
  await page.locator('#home-tools').getByRole('link', { name: /竞品对比/ }).dispatchEvent('click')
  await expect(page).toHaveURL(/#\/compare$/)
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: '竞品对比', exact: true })).toBeVisible()
})
