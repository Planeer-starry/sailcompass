import { expect, test, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

const timestamp = '2026-12-12T08:00:00Z'
const cost = (currency: string, amount_micros: number) => ({ currency, amount_micros })
const modelRow = { key: 'example-text', calls: 14, input_tokens: 2500, output_tokens: 620, costs: [cost('USD', 320000)] }
const imageRow = { key: 'example-image', calls: 4, input_tokens: null, output_tokens: null, costs: [cost('CNY', 1200000)] }

async function visit(page: Page, section = '', role: 'admin' | 'user' = 'admin') {
  const requests: string[] = []
  const changes: unknown[] = []
  let user = { id: 'account-01', username: 'judge3', role: 'user', status: 'active', created_at: timestamp, version: 3 }
  let membership = { user_id: user.id, username: user.username, account_status: user.status, status: 'none', version: 0, expires_at: null as string | null }
  const audit = [
    { id: 'audit-1', occurred_at: timestamp, actor: 'operator', action: 'membership.grant', target_id: user.id, outcome: 'success', request_id: 'qa-request-01' },
    { id: 'audit-2', occurred_at: timestamp, actor: 'operator', action: 'user.disable', target_id: 'account-02', outcome: 'rejected', request_id: 'qa-request-02' },
  ]
  await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
    user: { id: 'operator-01', username: 'operator', role }, ai: { text: true, vision: false, image: false },
  } }))
  await page.route('**/api/v1/admin/**', async route => {
    const url = new URL(route.request().url())
    const query = url.searchParams
    const path = url.pathname.replace('/api/v1/admin/', '')
    requests.push(path + url.search)
    const list = (items: unknown[]) => route.fulfill({ json: { items, next_cursor: null } })
    if (path === 'overview') return route.fulfill({ json: { accounts: 124, active_pro: 18, tasks_24h: 31, failed_tasks_24h: 2, updated_at: timestamp } })
    if (path === 'task-activity') {
      const days = Number(query.get('days'))
      const points = Array.from({ length: days }, (_, i) => ({
        date: new Date(Date.UTC(2026, 11, 13 - days + i)).toISOString().slice(0, 10),
        count: i % 5 === 1 ? 0 : (i * 7 % 16) + 3,
      }))
      return route.fulfill({ json: { points } })
    }
    if (path === 'plans') return route.fulfill({ json: { plans: [{ id: 'basic', name: '基础版', description: '基础能力', price_label: '免费', features: ['市场洞察'] },
      { id: 'pro', name: '专业版', description: '专业能力', price_label: '¥99/月', features: ['证书核验'] }] } })
    if (path === 'account-directory') {
      const plan = membership.status === 'active' ? 'pro' : 'basic'
      const matches = (!query.get('plan') || query.get('plan') === plan) && (!query.get('status') || query.get('status') === user.status)
      return list(matches ? [{ ...user, plan }] : [])
    }
    if (path === 'memberships') return list([{ ...membership, account_status: user.status }])
    if (path === 'models') return list([
      { id: 'model-1', label: modelRow.key, capability: 'text', provider_label: '测试服务商', status: 'available' },
      { id: 'model-2', label: imageRow.key, capability: 'image', provider_label: '测试服务商', status: 'unknown' },
    ])
    if (path === 'audit') return list(audit)
    if (path === 'audit-records') {
      return list(audit.filter(item => !query.get('action') || item.action === query.get('action')))
    }
    if (path === 'usage-breakdown') {
      const rows = query.has('model') ? [modelRow] : [modelRow, imageRow]
      return route.fulfill({ json: {
        demo: false, range: { from: query.get('from') || '2026-12-06', to: query.get('to') || '2026-12-12', days: Number(query.get('days')) },
        totals: { calls: rows.reduce((sum, row) => sum + row.calls, 0), input_tokens: null, output_tokens: null, costs: rows.flatMap(row => row.costs), unpriced_calls: 2 },
        by_day: rows.map((row, i) => ({ ...row, date: '2026-12-0' + (i + 7) })),
        by_user: [{ ...modelRow, user_id: 'account-01', username: 'judge3' }],
        by_capability: rows.map(row => ({ ...row, capability: row === modelRow ? 'text' : 'image' })),
        by_model: rows, by_tool: rows.map(row => ({ ...row, key: row === modelRow ? 'market' : 'images' })),
      } })
    }
    const input = route.request().postDataJSON()
    changes.push(input)
    if (path === 'users/account-01') {
      user = { ...user, status: input.status, version: user.version + 1 }
      return route.fulfill({ json: { user } })
    }
    if (path === 'memberships/account-01/actions') {
      membership = { ...membership, status: input.action === 'revoke' ? 'revoked' : 'active', version: membership.version + 1, expires_at: timestamp }
      return route.fulfill({ json: { membership } })
    }
    return route.fulfill({ status: 404, json: {} })
  })
  await page.goto('/#/admin' + section)
  await expect(page.getByRole('heading', { name: '后台管理' })).toBeVisible()
  return { requests, changes }
}

test('非管理员不请求任何管理数据', async ({ page }) => {
  const { requests } = await visit(page, '', 'user')
  await expect(page.getByText('此页面需要管理员权限')).toBeVisible()
  expect(requests).toEqual([])
})

test('共享标签指示条弹性移动，支持返回和减少动效', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 980 })
  await visit(page)
  const navigation = page.getByRole('navigation', { name: '后台管理导航' })
  const indicator = navigation.locator('.admin-tab-indicator')
  await expect(indicator).toBeAttached()
  const usage = navigation.getByRole('link', { name: '模型用量与成本' })
  // Sample inside the frame that starts the transition, rather than waiting for a
  // browser round trip that can outlast the 420ms animation on a busy test machine.
  await indicator.evaluate(element => {
    const inspect = (event: Event) => {
      if (!(event instanceof TransitionEvent) || event.propertyName !== 'transform') return
      const motion = element.getAnimations().find((item): item is CSSTransition =>
        item instanceof CSSTransition && item.transitionProperty === 'transform')
      if (!motion) return
      element.removeEventListener('transitionrun', inspect)
      motion.pause()
      motion.currentTime = 220
      const position = element.getBoundingClientRect().left
      const destination = element.parentElement!.querySelector('[aria-current=page]')!.getBoundingClientRect().left
      element.setAttribute('data-test-overshoot', String(position - destination))
      motion.finish()
    }
    element.addEventListener('transitionrun', inspect)
  })
  await usage.click()
  await expect.poll(async () => Number(await indicator.getAttribute('data-test-overshoot'))).toBeGreaterThan(0)
  await expect(usage).toHaveAttribute('aria-current', 'page')
  await page.goBack()
  await expect(navigation.getByRole('link', { name: '运营概览' })).toHaveAttribute('aria-current', 'page')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goForward()
  await expect(usage).toHaveAttribute('aria-current', 'page')
  await expect.poll(() => indicator.evaluate(element => ({
    distance: Math.abs(element.getBoundingClientRect().left - element.parentElement!.querySelector('[aria-current=page]')!.getBoundingClientRect().left),
    animations: element.getAnimations().length,
  }))).toEqual({ distance: 0, animations: 0 })
})

test('账号和专业版操作先确认并携带真实版本字段', async ({ page }) => {
  const { changes } = await visit(page, '?section=users')
  const planFilter = page.getByRole('combobox', { name: '会员套餐' })
  await planFilter.selectOption('pro')
  await expect(page.getByText('未找到匹配的记录')).toBeVisible()
  await planFilter.selectOption('basic')
  const confirm = async (label: string) => {
    await page.getByRole('button', { name: label, exact: true }).click()
    const dialog = page.getByRole('dialog', { name: label })
    const submit = dialog.getByRole('button', { name: '确认提交' })
    await expect(submit).toBeDisabled()
    await dialog.getByLabel('操作原因').fill('管理员验收流程测试')
    await submit.click()
    await expect(dialog).toBeHidden()
  }
  await confirm('停用 judge3')
  await confirm('启用 judge3')
  expect(changes).toMatchObject([{ status: 'disabled', expected_version: 3 }, { status: 'active', expected_version: 4 }])
  await page.getByRole('button', { name: '查看详情 judge3' }).click()
  await page.getByRole('link', { name: '查看该账号的专业版权益' }).click()
  await page.getByText('查看已发布的套餐', { exact: true }).click()
  await expect(page.getByText('¥99/月')).toBeVisible()
  await confirm('开通 judge3')
  await confirm('续期 judge3')
  await confirm('撤销 judge3')
  expect(changes.slice(2)).toMatchObject([
    { action: 'grant', duration_days: 30, expected_version: 0 },
    { action: 'extend', duration_days: 30, expected_version: 1 },
    { action: 'revoke', expected_version: 2 },
  ])
})

test('模型、审计和成本筛选使用现有数据', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 980 })
  const { requests } = await visit(page, '?section=models')
  await page.getByLabel('模型能力').selectOption('文本')
  await expect(page.getByText('example-text', { exact: true })).toBeVisible()
  await expect(page.getByText('example-image', { exact: true })).toHaveCount(0)
  const tabs = page.getByRole('navigation', { name: '后台管理导航' })
  await tabs.getByRole('link', { name: '审计日志' }).click()
  await page.getByRole('button', { name: '查看详情 operator' }).first().click()
  await expect(page.getByRole('dialog')).toContainText('qa-request-01')
  await page.getByRole('button', { name: '关闭详情' }).click()
  await page.getByRole('combobox', { name: '操作类型' }).selectOption('user.disable')
  await page.getByRole('button', { name: '搜索', exact: true }).click()
  await expect(page.getByRole('row')).toHaveCount(2)
  await expect(page.getByRole('cell', { name: '停用账号' })).toBeVisible()
  await tabs.getByRole('link', { name: '模型用量与成本' }).click()
  await expect(page.getByText(/可能包含费率估算/)).toBeVisible()
  const models = page.getByRole('region', { name: '模型成本排行', exact: true })
  await expect(models).toContainText('example-image')
  await page.getByRole('combobox', { name: '模型', exact: true }).selectOption(modelRow.key)
  await expect(models).toContainText(modelRow.key)
  await expect(models).not.toContainText(imageRow.key)
  expect(requests.some(path => path.includes('model=example-text'))).toBe(true)
  await page.getByLabel('起始日期').fill('2026-12-07')
  await page.getByLabel('截止日期').fill('2026-12-12')
  await page.getByRole('button', { name: '应用日期' }).click()
  await expect(page.getByText('2026-12-07 至 2026-12-12')).toBeVisible()
  if (process.env.SAILCOMPASS_ADMIN_SCREENSHOTS) await page.screenshot({ path: 'test-results/admin-usage-1440.png', fullPage: true })
})

for (const width of [1920, 1440, 1280, 768, 375]) {
  test(`后台在 ${width}px 可切换周期与导航，无页面横向溢出`, async ({ page }) => {
    await page.setViewportSize({ width, height: 980 })
    await visit(page)
    const chart = page.getByRole('region', { name: '平台任务趋势' })
    await expect(chart.locator('.daily-bars button')).toHaveCount(7)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    await expect(page.getByText('未监控')).toHaveCount(3)
    if (width === 1440 || width === 375) {
      const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
      const blockingIssues = result.violations.filter(issue => ['serious', 'critical'].includes(issue.impact ?? ''))
      expect(blockingIssues.map(issue => ({ id: issue.id, nodes: issue.nodes.map(({ target, failureSummary }) => ({ target, failureSummary })) }))).toEqual([])
      if (process.env.SAILCOMPASS_ADMIN_SCREENSHOTS) await page.screenshot({ path: `test-results/admin-overview-${width}.png`, fullPage: true })
    }
    await chart.getByRole('button', { name: '30 天' }).click()
    await expect(chart.locator('.daily-bars button')).toHaveCount(30)
    await chart.getByRole('button', { name: '90 天' }).click()
    await expect(chart.locator('.daily-bars button')).toHaveCount(90)
    await page.getByRole('navigation', { name: '后台管理导航' }).getByRole('link', { name: '审计日志' }).click()
    await expect(page.getByRole('heading', { name: '审计日志' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  })
}

test('概览刷新先保留临时故障前的快照，权限失效后移除全部管理数据', async ({ page }) => {
  const { changes } = await visit(page)
  const pageTitle = page.getByRole('heading', { name: '运营概览' })
  const metrics = page.getByRole('list', { name: '平台核心指标' })
  const refresh = page.getByRole('button', { name: '刷新', exact: true })
  await expect(metrics).toContainText('124')
  await expect(page.getByText('operator · account-01')).toBeVisible()
  let status = 503
  await page.route('**/api/v1/admin/overview', route => route.fulfill({
    status, json: { error: { code: status === 503 ? 'SERVICE_UNAVAILABLE' : 'FORBIDDEN', message: 'internal-only-detail' } },
  }))
  await refresh.click()
  await expect(page.getByText(/核心指标刷新失败/)).toBeVisible()
  await expect(metrics).toContainText('124')
  status = 403
  await refresh.click()
  await expect(page.getByText('当前账号无权查看后台数据。')).toBeVisible()
  await expect(metrics).toHaveCount(0)
  await expect(pageTitle).toHaveCount(0)
  await expect(page.getByText('operator · account-01')).toHaveCount(0)
  await expect(page.getByText('internal-only-detail')).toHaveCount(0)
  await page.unroute('**/api/v1/admin/overview')
  await page.getByRole('button', { name: '重新确认身份' }).click()
  await expect(metrics).toContainText('124')
  expect(changes).toEqual([])
})

test('运营概览支持键盘切换周期、定位日期及访问两项管理资源', async ({ page }) => {
  const { changes } = await visit(page)
  const chart = page.getByRole('region', { name: '平台任务趋势' })
  const month = chart.getByRole('button', { name: '30 天' })
  await month.focus()
  await page.keyboard.press('Enter')
  await expect(month).toHaveAttribute('aria-pressed', 'true')
  const date = chart.getByRole('slider', { name: '查看日期' })
  await expect(date).toHaveAttribute('max', '29')
  await date.focus()
  await page.keyboard.press('Home')
  await expect(date).toHaveAttribute('aria-valuetext', /2026-11-13.*3 份/)
  await page.keyboard.press('ArrowRight')
  await expect(date).toHaveAttribute('aria-valuetext', /2026-11-14.*0 份/)
  const resources = page.getByRole('region', { name: '管理资源' })
  await expect(resources.getByRole('link', { name: /合规规则库/ })).toHaveAttribute('href', /#\/settings\/compliance-rules$/)
  await expect(resources.getByRole('link', { name: /项目 Skill/ })).toHaveAttribute('href', /#\/settings\/skills$/)
  expect(changes).toEqual([])
})

test('320px 窄屏可用左右按钮查看全部后台入口，滚动不切换页面', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 840 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await visit(page)
  const nav = page.getByRole('navigation', { name: '后台管理导航' })
  const next = nav.getByRole('button', { name: '向右滚动后台导航' })
  const previous = nav.getByRole('button', { name: '向左滚动后台导航' })
  await expect(previous).toBeDisabled()
  await next.click()
  await expect(previous).toBeEnabled()
  await next.click()
  await expect(next).toBeDisabled()
  await expect(nav.getByRole('link', { name: '审计日志' })).toBeInViewport({ ratio: 0.95 })
  await expect(nav.getByRole('link', { name: '运营概览' })).toHaveAttribute('aria-current', 'page')
  await previous.click()
  await previous.click()
  await expect(previous).toBeDisabled()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
})
