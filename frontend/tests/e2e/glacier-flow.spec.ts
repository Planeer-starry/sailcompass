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

  await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: 'SailCompass 返回首页' }).click()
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
  await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: 'SailCompass 返回首页' }).click()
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
  // Issue the second click at the cover boundary itself. A round trip to
  // the test process may take longer than the entire 360ms cover on CI.
  await page.locator('#home-tools').getByRole('link', { name: /竞品对比/ }).evaluate(next => {
    const interrupt = new MutationObserver(() => {
      const phase = document.querySelector<HTMLElement>('.glacier-flow')?.dataset.phase
      if (phase !== 'covering') return
      interrupt.disconnect()
      document.documentElement.dataset.interruptedPhase = phase
      next.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
    })
    interrupt.observe(document.body, { childList: true })
  })
  await page.locator('#home-tools').getByRole('link', { name: /生成 Listing/ }).click()
  await expect(page.locator('html')).toHaveAttribute('data-interrupted-phase', 'covering')
  await expect(page).toHaveURL(/#\/compare$/)
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: '竞品分析', exact: true })).toBeVisible()
})

test('登录后工具与首页双向各 800ms，旧版首页地址不会打断揭开或丢失锚点', async ({ page }) => {
  await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
    user: { id: 'flow-user', username: 'flow-user', role: 'user' },
    ai: { text: false, vision: false, image: false },
  } }))
  await page.route('**/api/v1/tasks?**', route => route.fulfill({ json: { tasks: [] } }))
  await observeFlow(page)
  await page.addInitScript(() => {
    new MutationObserver(records => {
      for (const record of records) {
        // The covering phase is assigned before mounting the layer.
        const layer = record.type === 'childList' ? record.addedNodes[0] : record.target
        if (!(layer instanceof HTMLElement) || !layer.matches('.glacier-flow')) continue
        const phase = layer.dataset.phase
        if (phase !== 'covering' && phase !== 'revealing') continue
        const banks = layer.querySelectorAll('.glacier-flow__bank')
        const totals = Array.from(banks, bank => {
          const timing = bank.getAnimations()[0]?.effect?.getTiming()
          return timing && Number(timing.duration) + timing.delay
        })
        const style = getComputedStyle(layer)
        const mirror = new DOMMatrixReadOnly(style.transform === 'none' ? undefined : style.transform).a
        const root = document.documentElement
        const proof = [phase, totals.join('/'), mirror, style.pointerEvents, layer.inert, layer.ariaHidden].join(':')
        root.dataset.flowTiming = [root.dataset.flowTiming, proof].filter(Boolean).join(' ')
      }
    }).observe(document, { subtree: true, attributes: true, attributeFilter: ['data-phase'], childList: true })
  })
  await page.goto('/#/home')
  await expect(page.getByRole('link', { name: '账号设置，flow-user' })).toBeVisible()
  await page.locator('#home-tools a[href="#/products"]').click()
  await expect(page).toHaveURL(/#\/products$/)
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await page.evaluate(() => { window.location.hash = '#/?ref=legacy#home-tools' })
  await expect(page).toHaveURL(/#\/home\?ref=legacy#home-tools$/)
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  const root = page.locator('html')
  await expect(root).toHaveAttribute('data-flow-proof',
    'tool:covering:home tool:covered:home tool:revealing:tool home:covering:tool home:covered:tool home:revealing:home')
  await expect(root).toHaveAttribute('data-flow-timing',
    'covering:360/360:1:none:true:true revealing:440/440:1:none:true:true covering:360/360:-1:none:true:true revealing:440/440:-1:none:true:true')
  await expect(page.locator('#home-tools')).toBeInViewport()
})

test('移动端中途切换为减少动效，立即释放被暂停的动画并完成目标页', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(() => {
    const animate = Element.prototype.animate
    Element.prototype.animate = function (keyframes, options) {
      const animation = animate.call(this, keyframes, options)
      if (this.classList.contains('glacier-flow__bank')) animation.pause()
      return animation
    }
  })
  await page.goto('/#/home')
  await page.locator('#home-tools a[href="#/insights"]').click()
  await expect(page.locator('.glacier-flow')).toHaveAttribute('data-phase', 'covering')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await expect(page).toHaveURL(/#\/insights$/)
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await expect(page.locator('html')).not.toHaveAttribute('data-glacier-flow', /.+/)
  await page.goBack()
  await expect(page.locator('#home-title')).toBeVisible()
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
})

test('工作台与工具、不同工具间切换、套餐和后台不创建任何整页转场', async ({ page }) => {
  await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
    user: null, ai: { text: false, vision: false, image: false },
  } }))
  await page.addInitScript(() => {
    new MutationObserver(records => {
      document.documentElement.dataset.unexpectedTransition = records.map(r => r.attributeName).join(' ')
    }).observe(document, {
      subtree: true, attributes: true, attributeFilter: ['data-glacier-flow', 'data-route-transition'],
    })
  })
  await page.goto('/#/workspace')
  const main = page.getByRole('main')
  await expect(main.getByRole('heading', { name: 'AI 工作台', exact: true, level: 1 })).toBeVisible()
  for (const [path, title] of [
    ['/listing', 'Listing 优化'], ['/compare', '竞品分析'], ['/workspace', 'AI 工作台'],
    ['/plans', '专业版'], ['/admin', '后台管理'], ['/home', '做你的第一份出海报告'],
  ]) {
    await page.evaluate(target => { window.location.hash = target }, path)
    await expect(main.getByRole('heading', { name: title, exact: true, level: 1 })).toBeVisible()
    await expect(page.locator('html')).not.toHaveAttribute('data-unexpected-transition', /.+/)
  }
})

test('合成器完全暂停也能完成正反方向的覆盖、切换、揭开', async ({ page }) => {
  await observeFlow(page)
  await page.addInitScript(() => {
    const animate = Element.prototype.animate
    Element.prototype.animate = function (keyframes, options) {
      const motion = animate.call(this, keyframes, options)
      if (this.classList.contains('glacier-flow__bank')) motion.pause()
      return motion
    }
  })
  await page.goto('/#/home')
  await page.locator('#home-tools a[href="#/listing"]').click()
  await expect(page).toHaveURL(/#\/listing$/)
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await page.goBack()
  await expect(page.locator('#home-title')).toBeVisible()
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await expect(page.locator('html')).toHaveAttribute('data-flow-proof',
    'tool:covering:home tool:covered:home tool:revealing:tool home:covering:tool home:covered:tool home:revealing:home')
})

test('键盘筛选与工具卡反馈不移动点击区，减少动效时保留选中和焦点提示', async ({ page }) => {
  await page.goto('/#/home')
  const tools = page.locator('#home-tools')
  const media = tools.getByRole('button', { name: '素材与运营' })
  await media.focus()
  await page.keyboard.press('Enter')
  await expect(media).toBeFocused()
  await expect(media).toHaveAttribute('aria-pressed', 'true')
  await expect.poll(() => media.evaluate(el => getComputedStyle(el, '::after').transform))
    .toBe('matrix(1, 0, 0, 1, 0, 0)')
  const card = tools.getByRole('link', { name: /智能生图/ })
  await card.scrollIntoViewIfNeeded()
  const position = await card.boundingBox()
  await card.focus()
  await expect(card).toBeFocused()
  await expect(card).toHaveCSS('outline-style', 'solid')
  await expect.poll(() => card.evaluate(el => getComputedStyle(el, '::before').opacity)).toBe('1')
  expect(await card.boundingBox()).toEqual(position)
  await expect(card.locator('.workspace-emblem')).toHaveCSS('animation-name', 'glacier-tool-ready')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await expect(card.locator('.workspace-emblem')).toHaveCSS('animation-name', 'none')
  await expect(card.locator('.tool-arrow .app-icon')).toHaveCSS('translate', 'none')
  await expect(card).toHaveCSS('outline-style', 'solid')
  await expect(media).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
})
