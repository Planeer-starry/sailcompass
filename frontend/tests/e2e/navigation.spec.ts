import { expect, test } from '@playwright/test'

test('页尾滚轮不会触发切页，竞品分析可以重复进入', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 830 })
  await page.goto('/#/')
  await expect(page.locator('.home')).toBeVisible()

  const handled = await page.locator('.page-surface').evaluate((surface) => {
    window.scrollTo(0, document.documentElement.scrollHeight)
    const wheel = new WheelEvent('wheel', { bubbles: true, cancelable: true, deltaY: 120 })
    surface.dispatchEvent(wheel)
    return wheel.defaultPrevented
  })
  expect(handled).toBe(false)
  await expect(page).toHaveURL(/#\/$/)

  const rail = page.getByRole('navigation', { name: '主导航' })
  const compare = rail.getByRole('link', { name: '竞品分析' })
  await compare.click()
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
  await expect(page).toHaveURL(/#\/settings$/)
})
