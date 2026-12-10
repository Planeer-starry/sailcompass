import { expect, test } from '@playwright/test'

test('原生卡片展开共享面板、标题和图标，返回和前进恢复生图卡片', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.addInitScript(() => {
    const start = document.startViewTransition.bind(document)
    document.startViewTransition = (callback) => {
      const motion = start(callback)
      void motion.ready.then(() => {
        const root = document.documentElement
        const mode = root.dataset.routeTransition
        if (!mode?.startsWith('tool-')) return
        const shared = ['sheet', 'icon', 'title', 'description'].filter(part =>
          getComputedStyle(root, `::view-transition-group(glacier-${part})`).animationName.includes(`glacier-${part}`))
        root.dataset.glacierProof = [mode, ...shared].join(' ')
      }, () => {})
      return motion
    }
  })
  await page.goto('/')
  await page.getByRole('button', { name: '素材与运营' }).click()
  const card = page.locator('[data-glacier-card="catalog-image"]')
  await card.click()
  await expect(page).toHaveURL(/#\/image$/)
  await expect(page.locator('html')).toHaveAttribute('data-glacier-proof', 'tool-expand sheet icon title description')
  await expect(page.getByRole('heading', { name: '智能生图' })).toBeVisible()
  await expect(page.locator('#im-product')).toBeEnabled()
  await expect(page.locator('html')).not.toHaveAttribute('data-route-transition', /.+/)

  await page.goBack()
  await expect(card).toBeInViewport()
  await expect(page.locator('html')).toHaveAttribute('data-glacier-proof', 'tool-collapse sheet icon title description')
  await expect(page.locator('html')).not.toHaveAttribute('data-route-transition', /.+/)

  await page.goForward()
  await expect(page).toHaveURL(/#\/image$/)
  await expect(page.locator('html')).toHaveAttribute('data-glacier-proof', 'tool-expand sheet icon title description')
})

test('不支持原生转场时使用卡片快照，刷新仍可直接打开工具页', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 860 })
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.addInitScript(() => {
    Object.defineProperty(document, 'startViewTransition', { value: undefined })
    const animate = Element.prototype.animate
    Element.prototype.animate = function (keyframes, options) {
      if (this.classList.contains('glacier-fallback')) {
        document.documentElement.dataset.glide = 'played'
      }
      return animate.call(this, keyframes, options)
    }
  })
  await page.goto('/')
  await page.locator('[data-glacier-card="catalog-listing-generator"]').click()
  await expect(page).toHaveURL(/#\/report\?section=listing$/)
  await expect(page.locator('html')).toHaveAttribute('data-glide', 'played')
  await expect(page.locator('.glacier-fallback')).toHaveCount(0)
  await page.reload()
  await expect(page.getByRole('heading', { name: '生成 Listing' })).toBeVisible()
  await expect(page.locator('html')).not.toHaveAttribute('data-glide', 'played')
})

test('手机可打开标题优化，减少动态效果时不执行共享转场', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.addInitScript(() => {
    const start = document.startViewTransition.bind(document)
    document.startViewTransition = (callback) => {
      document.documentElement.dataset.glacierStarted = 'true'
      return start(callback)
    }
  })
  await page.goto('/')
  await page.locator('[data-glacier-card="catalog-title-optimizer"]').click()
  await expect(page).toHaveURL(/#\/listing$/)
  await expect(page.getByRole('heading', { name: 'Listing 优化' })).toBeVisible()
  await expect(page.locator('html')).not.toHaveAttribute('data-glacier-started', 'true')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
})
