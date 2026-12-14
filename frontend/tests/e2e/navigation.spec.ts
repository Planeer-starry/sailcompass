import { expect, test } from '@playwright/test'

test('页尾滚轮不会触发切页，竞品分析可以重复进入', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 830 })
  await page.goto('/#/')
  await expect(page.locator('.home')).toBeVisible()

  const handled = await page.locator('.page-surface').evaluate((surface) => {
    window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' })
    const wheel = new WheelEvent('wheel', { bubbles: true, cancelable: true, deltaY: 120 })
    surface.dispatchEvent(wheel)
    return wheel.defaultPrevented
  })
  expect(handled).toBe(false)
  await expect(page).toHaveURL(/#\/$/)

  await page.locator('#home-tools').getByRole('link', { name: /竞品对比/ }).click()
  await expect(page.getByRole('heading', { name: '竞品分析', exact: true })).toBeVisible()
  const rail = page.getByRole('navigation', { name: '主导航' })
  const compare = rail.getByRole('link', { name: '竞品分析' })
  await rail.getByRole('link', { name: '产品分析' }).click()
  await expect(page.getByRole('heading', { name: '产品分析', exact: true })).toBeVisible()
  await compare.click()
  await expect(page.getByRole('heading', { name: '竞品分析', exact: true })).toBeVisible()
  await expect(compare).toHaveAttribute('aria-current', 'page')
  await expect.poll(() => rail.evaluate((nav) => {
    const highlight = nav.querySelector('.rail-highlight')
    const active = nav.querySelector('[data-rail-active]')
    return highlight && active
      ? Math.round(highlight.getBoundingClientRect().top - active.getBoundingClientRect().top)
      : null
  })).toBe(0)
})

test('首页标题逐字解码，导航定位到工具，演示可切换', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.goto('/')
  const title = page.getByRole('heading', { name: '做你的第一份出海报告', exact: true })
  await expect(title).toBeVisible()
  await expect(page.locator('.home')).toHaveAttribute('data-intro', 'idle')
  // 订阅短暂的逐字解码状态，而不是依赖测试驱动在动画结束前抢到一帧。
  await title.evaluate(element => {
    const observed = new MutationObserver(() => {
      if (element.querySelector('[data-decoded="false"]')) {
        element.setAttribute('data-test-observed-decoding', 'true')
        observed.disconnect()
      }
    })
    observed.observe(element, { attributes: true, attributeFilter: ['data-decoded'], childList: true, subtree: true })
  })
  await page.getByRole('button', { name: '重播首页动画' }).click()
  await expect(title).toHaveAttribute('data-test-observed-decoding', 'true')
  await expect(title.locator('[data-decoded="false"]')).toHaveCount(0)

  const demo = page.getByRole('region', { name: '产品演示' })
  await demo.getByRole('button', { name: '商品图片' }).click()
  await expect(demo.getByRole('img', { name: /保温杯/ })).toBeVisible()
  await expect(demo.getByRole('link', { name: '打开智能生图' })).toHaveAttribute('href', '#/image')

  await page.getByRole('navigation', { name: '首页导航', exact: true }).getByRole('link', { name: 'AI 工具' }).click()
  await expect(page).toHaveURL(/#\/#home-tools$/)
  await expect.poll(() => page.locator('#home-tools').evaluate(el => Math.round(el.getBoundingClientRect().top)))
    .toBe(88)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await expect(page.getByRole('button', { name: '重播首页动画' })).toHaveCount(0)
  await expect(title.locator('[data-decoded="false"]')).toHaveCount(0)
})

test('页面滚轮缓动，触控板与独立滚动区保留原生滚动', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 830 })
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.goto('/#/help')
  const main = page.getByRole('main')
  const start = await main.evaluate((element) => {
    element.style.minHeight = '240vh'
    const nested = document.createElement('div')
    nested.style.cssText = 'overflow: auto; width: 100px; height: 50px; position: absolute;'
    const content = document.createElement('div')
    content.style.height = '200px'
    nested.append(content)
    element.append(nested)
    window.scrollTo({ top: 0, behavior: 'instant' })

    function handled(target: Element, deltaY: number): boolean {
      return !target.dispatchEvent(new WheelEvent('wheel', { deltaY, bubbles: true, cancelable: true }))
    }

    const trackpad = handled(element, 3.5)
    const panel = handled(nested, 120)
    const mouse = handled(element, 120) && handled(element, 120)
    return { trackpad, panel, mouse, immediate: window.scrollY }
  })
  expect(start).toEqual({ trackpad: false, panel: false, mouse: true, immediate: 0 })
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(240)
  await expect(page).toHaveURL(/#\/help$/)

  await page.emulateMedia({ reducedMotion: 'reduce' })
  await expect(page.locator('html')).toHaveCSS('scroll-behavior', 'auto')
  const handledWithReducedMotion = await main.evaluate((element) => !element.dispatchEvent(
    new WheelEvent('wheel', { deltaY: 120, bubbles: true, cancelable: true }),
  ))
  expect(handledWithReducedMotion).toBe(false)
})

test('跨页共享标题和侧栏高亮，报告卡片接到对应详情', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 850 })
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.addInitScript(() => {
    const start = document.startViewTransition.bind(document)
    document.startViewTransition = (callback) => {
      const motion = start(callback)
      void motion.ready.then(() => {
        const parts = ['route-heading', 'route-report', 'route-title'].filter((name) =>
          getComputedStyle(document.documentElement, `::view-transition-group(${name})`).animationName.includes(name),
        )
        const rail = document.querySelector('.sidenav')
        const highlight = rail?.querySelector('.rail-highlight')
        if (rail && highlight) {
          document.documentElement.dataset.testRailLayers =
            getComputedStyle(rail).viewTransitionName + ' ' + getComputedStyle(highlight).viewTransitionName
        }
        document.documentElement.dataset.testSharedParts = parts.join(' ')
        document.documentElement.dataset.testTitleMotion =
          getComputedStyle(document.documentElement, '::view-transition-new(route-title)').animationName
      }, () => {})
      return motion
    }
  })
  await page.route('**/api/v1/auth/session', (route) => route.fulfill({
    json: { user: null, ai: { text: false, vision: false, image: false } },
  }))
  const task = {
    id: 'shared-card', status: 'done', stage: '', progress: 100, created: 0, error: '', demo: false,
    info: { product: '保温杯', selling_points: '', params: '', category: '', platform: '', market: '', languages: [] },
    sections: { listing: '## 上架文案' }, compliance_rows: [],
  }
  await page.route(/\/api\/v1\/tasks\?/, (route) => route.fulfill({ json: { tasks: [task] } }))
  await page.route('**/api/v1/tasks/shared-card', (route) => route.fulfill({ json: { task } }))

  await page.goto('/#/products')
  await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: 'Listing 优化' }).click()
  const root = page.locator('html')
  await expect(root).toHaveAttribute('data-test-shared-parts', /route-heading.*route-title/)
  await expect(root).toHaveAttribute('data-test-rail-layers', 'route-navigation none')
  await expect(root).toHaveAttribute('data-test-title-motion', 'route-title-morph')
  await expect(root).not.toHaveAttribute('data-route-transition', /./)
  await page.getByRole('link', { name: /保温杯/ }).click()
  await expect(page).toHaveURL(/#\/report\/shared-card\/listing$/)
  await expect(page.getByRole('heading', { name: '保温杯' })).toBeVisible()
  await expect(root).toHaveAttribute('data-test-shared-parts', /route-report.*route-title/)
  await expect(root).toHaveAttribute('data-test-rail-layers', 'route-navigation none')
  await expect(root).toHaveAttribute('data-test-title-motion', 'route-title-morph')
  await expect(root).not.toHaveAttribute('data-route-transition', /./)
})

test('不支持共享转场时使用标题形变，减少动态效果时跳过', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 850 })
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.addInitScript(() => {
    Object.defineProperty(document, 'startViewTransition', { value: undefined })
    const animate = Element.prototype.animate
    Element.prototype.animate = function (...args) {
      if (this.matches('#workspace-main .workspace-header h1')) {
        document.documentElement.dataset.testAnimatedTitle = this.textContent ?? ''
      }
      return animate.apply(this, args)
    }
  })
  await page.route('**/api/v1/**', (route) => route.fulfill({
    json: { user: null, ai: { text: false, vision: false, image: false }, tasks: [], items: [] },
  }))
  await page.goto('/#/products')
  const main = page.getByRole('main')
  const root = page.locator('html')
  await expect(main.getByRole('heading', { name: '产品分析' })).toBeVisible()
  await expect(root).not.toHaveAttribute('data-test-animated-title', /./)

  const rail = page.getByRole('navigation', { name: '主导航' })
  await rail.getByRole('link', { name: 'Listing 优化' }).click()
  await expect(root).toHaveAttribute('data-test-animated-title', 'Listing 优化')

  await page.emulateMedia({ reducedMotion: 'reduce' })
  await root.evaluate((node) => node.removeAttribute('data-test-animated-title'))
  await rail.getByRole('link', { name: '市场洞察' }).click()
  await expect(main.getByRole('heading', { name: '市场洞察' })).toBeVisible()
  await expect(root).not.toHaveAttribute('data-test-animated-title', /./)
})

test('头像和查看账号在当前页打开同一个抽屉', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 850 })
  await page.route('**/api/v1/auth/session', (route) => route.fulfill({
    json: { user: { id: 'drawer-user', username: '测试用户', role: 'user' }, ai: { text: false, vision: false, image: false } },
  }))
  await page.route('**/api/v1/account/models', (route) => route.fulfill({ status: 404, json: {} }))
  await page.goto('/#/settings')

  const drawer = page.getByRole('dialog', { name: '我的账号' })
  const view = page.getByRole('link', { name: '查看账号' })
  await view.click()
  await expect(drawer.getByRole('button', { name: '关闭账号抽屉' })).toBeFocused()
  await page.keyboard.press('Shift+Tab')
  await expect(drawer.locator(':focus')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(drawer).toHaveCount(0)
  await expect(view).toBeFocused()

  await page.getByRole('link', { name: '账号设置，测试用户' }).click()
  await drawer.getByRole('link', { name: '配置个人 API' }).click()
  await expect(drawer).toHaveCount(0)
  await expect(page).toHaveURL(/#\/settings\/personal-api$/)
})

test('小罗盘在中间自由停放，靠近边缘才吸附，面板跟随悬浮球', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/#/help')

  const dock = page.locator('.assistant-dock')
  const orb = page.locator('.launcher-orb')
  const panel = page.getByRole('dialog', { name: '小罗盘', exact: true })
  await page.getByRole('button', { name: '打开小罗盘' }).click()
  await expect(panel).toBeVisible()
  await expect.poll(async () => {
    const [ball, bounds] = await Promise.all([orb.boundingBox(), panel.boundingBox()])
    return Math.abs(ball!.x - bounds!.x - bounds!.width - 12)
  }).toBeLessThanOrEqual(2)

  const initial = (await orb.boundingBox())!
  await page.mouse.move(initial.x + initial.width / 2, initial.y + initial.height / 2)
  await page.mouse.down()
  await page.mouse.move(initial.x + initial.width / 2, 270, { steps: 6 })
  await expect.poll(async () => (await panel.boundingBox())!.y).toBeLessThan(60)
  await page.mouse.move(300, 270, { steps: 10 })
  await page.mouse.up()

  await expect.poll(async () => {
    const ball = (await orb.boundingBox())!
    return Math.abs(ball.x + ball.width / 2 - 300)
  }).toBeLessThanOrEqual(2)
  await expect(panel).toBeVisible()

  await page.reload()
  await expect.poll(async () => {
    const ball = (await orb.boundingBox())!
    return Math.abs(ball.x + ball.width / 2 - 300)
  }).toBeLessThanOrEqual(2)
  await page.getByRole('button', { name: '打开小罗盘' }).click()
  const parked = (await orb.boundingBox())!
  await page.mouse.move(parked.x + parked.width / 2, parked.y + parked.height / 2)
  await page.mouse.down()
  await page.mouse.move(62, 270, { steps: 8 })
  await page.mouse.up()

  await expect(dock).toHaveAttribute('data-dock-side', 'left')
  await expect.poll(async () => Math.abs((await orb.boundingBox())!.x - 12)).toBeLessThanOrEqual(2)
  await expect.poll(async () => {
    const [ball, bounds] = await Promise.all([orb.boundingBox(), panel.boundingBox()])
    return Math.abs(bounds!.x - ball!.x - ball!.width - 12)
  }).toBeLessThanOrEqual(2)
  await expect(panel).toBeVisible()

  await page.reload()
  await expect(dock).toHaveAttribute('data-dock-side', 'left')
  await expect.poll(async () => Math.round((await orb.boundingBox())!.x)).toBe(12)
})
