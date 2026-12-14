import { expect, test, type Page } from '@playwright/test'

const info = {
  product: '316 测试保温杯', market: '美国', platform: 'Amazon', category: '家居生活',
  selling_points: '可拆洗杯盖', params: '500 mL', languages: ['英语'],
}
const report = {
  id: 'workspace-report', info, status: 'done', progress: 4, stage: '', created: 1797205800,
  demo: false, workflow_version: 2, compliance_rows: [],
  sections: { product: '商品资料', listing: '商品标题', insight: '市场信号', compliance: '审查结果' },
}

async function signedIn(page: Page, owner = 'workspace-owner') {
  await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
    user: { id: owner, username: owner, role: 'user' }, ai: { text: true, vision: false, image: false },
  } }))
  await page.route('**/api/v1/notifications?**', route => route.fulfill({ json: { items: [], unread_count: 0 } }))
  await page.route('**/api/v1/catalog', route => route.fulfill({ json: {
    categories: ['家居生活'], platforms: [{ group: '电商', items: ['Amazon'] }],
    markets: [{ group: '北美', items: ['美国'] }], languages: ['英语'], market_languages: {},
  } }))
  await page.route('**/api/v1/plans', route => route.fulfill({ json: {
    current_plan_id: 'base', plans: [{ id: 'base', name: '基础版', features: ['商品分析'] }, { id: 'pro', name: '专业版', can_request: true }],
  } }))
  await page.route('**/api/v1/tasks?**', route => route.fulfill({ json: { tasks: [report] } }))
  await page.route('**/api/v1/tasks/workspace-report', route => route.fulfill({ json: { task: report } }))
  await page.route('**/api/v1/selection/research/jobs', route => route.fulfill({ json: [] }))
}

test('只有首页与工作台或工具之间使用冰川转场，支持前进后退', async ({ page }) => {
  await signedIn(page)
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.addInitScript(() => {
    let direction = ''
    new MutationObserver(() => {
      const root = document.documentElement
      const current = root.dataset.glacierFlow || ''
      if (current && current !== direction) root.dataset.portalFlow = (root.dataset.portalFlow || '') + ' ' + current
      direction = current
    }).observe(document, { subtree: true, attributes: true, attributeFilter: ['data-glacier-flow'] })
  })
  await page.goto('/#/home')
  const nav = page.getByRole('navigation', { name: '主导航' })
  const homeLink = nav.getByRole('link', { name: '首页', exact: true })
  const workLink = nav.getByRole('link', { name: 'AI 工作台', exact: true })
  await expect(page.getByRole('heading', { name: '欢迎回来，workspace-owner', level: 1 })).toBeVisible()
  await expect(page.getByRole('heading', { name: '产品演示', exact: true })).toHaveCount(0)
  await expect(nav).toHaveCount(0)
  await expect(page.getByRole('heading', { name: '最近商品项目' })).toBeVisible()
  await expect(page.locator('[data-center]')).toHaveCount(0)
  await page.getByRole('link', { name: '开始使用', exact: true }).click()
  await expect(page).toHaveURL(/#\/workspace$/)
  await expect(homeLink).toBeVisible()
  await expect(nav.getByRole('link', { name: '产品分析', exact: true })).toBeVisible()
  await expect(workLink).toHaveAttribute('aria-current', 'page')
  await expect(page.locator('[data-center]')).toHaveCount(4)
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await expect(page.locator('html')).toHaveAttribute('data-portal-flow', ' tool')
  await page.goBack()
  await expect(page.getByRole('heading', { name: '欢迎回来，workspace-owner', level: 1 })).toBeVisible()
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await expect(page.locator('html')).toHaveAttribute('data-portal-flow', ' tool home')
  await page.goForward()
  await expect(workLink).toHaveAttribute('aria-current', 'page')
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await expect(page.locator('html')).toHaveAttribute('data-portal-flow', ' tool home tool')
  await page.reload()
  await expect(page.getByRole('heading', { name: 'AI 工作台', exact: true })).toBeVisible()
  await page.locator('[data-center="visual"]').getByRole('link', { name: /智能生图/ }).click()
  await expect(page.locator('#im-product')).toBeEditable()
  await expect(page.locator('.glacier-flow')).toHaveCount(0)
  await expect(page.locator('html')).not.toHaveAttribute('data-portal-flow', /./)
  await nav.getByRole('link', { name: 'SailCompass 返回首页' }).click()
  await expect(page).toHaveURL(/#\/home$/)
  await expect(page.locator('html')).toHaveAttribute('data-portal-flow', ' home')
  await expect(page.getByRole('heading', { name: '欢迎回来，workspace-owner' })).toBeVisible()
})

test('首次登录显示引导，默认页由账号本机偏好决定，其他账号仍进入首页', async ({ page }) => {
  await signedIn(page)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.route('**/api/v1/tasks?**', route => route.fulfill({ json: { tasks: [] } }))
  let owner = ''
  await page.route('**/api/v1/auth/session', route => {
    if (route.request().method() === 'POST') owner = route.request().postDataJSON().username
    if (route.request().method() === 'DELETE') {
      owner = ''
      return route.fulfill({ status: 204 })
    }
    return route.fulfill({ json: {
      user: owner ? { id: owner, username: owner, role: 'user' } : null, ai: { text: true, vision: false, image: false },
    } })
  })
  const login = async (name: string) => {
    await page.locator('[name=username]').fill(name)
    await page.locator('[name=password]').fill('test-password')
    await page.getByRole('button', { name: '登录', exact: true }).click()
  }
  const logout = async () => {
    await page.goto('/#/account')
    await page.getByRole('button', { name: '退出登录' }).click()
    await expect(page.locator('[name=username]')).toBeVisible()
  }
  const selectDefault = async (name: string) => {
    await page.goto('/#/settings')
    await page.getByRole('combobox', { name: '默认登录页面' }).click()
    await page.getByRole('option', { name, exact: true }).click()
    await expect(page.getByText('已保存登录偏好。')).toBeVisible()
  }

  await page.goto('/#/account')
  await login('first-seller')
  await expect(page).toHaveURL(/#\/home$/)
  await expect(page.getByRole('link', { name: '创建第一个商品项目' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '产品演示', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: '用保温杯示例试一遍' })).toHaveAttribute('href', '#/report?example=1')
  await selectDefault('AI 工作台')
  await logout()
  await login('first-seller')
  await expect(page).toHaveURL(/#\/workspace$/)
  await selectDefault('上次访问的页面')
  await page.goto('/#/image?mode=scene')
  await expect(page.locator('#im-product')).toBeEditable()
  await logout()
  await login('first-seller')
  await expect(page).toHaveURL(/#\/image$/)
  await logout()
  await login('other-seller')
  await expect(page).toHaveURL(/#\/home$/)
  await expect(page.getByRole('link', { name: '创建第一个商品项目' })).toBeVisible()
})

test('登录首页和 AI 工作台可在手机切换，并使用项目资料进入证书核验', async ({ page }) => {
  await signedIn(page)
  await page.setViewportSize({ width: 375, height: 820 })
  await page.goto('/#/')
  await expect(page).toHaveURL(/#\/home$/)
  await expect(page.getByRole('heading', { name: '欢迎回来，workspace-owner' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '最近完成的 AI 任务' })).toBeVisible()
  await expect(page.getByRole('link', { name: '创建第一个商品项目' })).toHaveCount(0)
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  await page.getByRole('navigation', { name: '底部导航' }).getByRole('link', { name: 'AI 工作台', exact: true }).click()
  await expect(page).toHaveURL(/#\/workspace$/)
  for (const center of ['市场决策中心', '商品运营中心', '视觉创作中心', '合规管理中心']) {
    await expect(page.getByRole('heading', { name: center })).toBeVisible()
  }
  await expect(page.getByText('基础版', { exact: true })).toBeVisible()
  await expect(page.locator('#home-tasks')).toContainText('已完成')
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  await page.getByRole('link', { name: '进入项目' }).click()
  await expect(page).toHaveURL(/#\/projects\/workspace-report$/)
  await expect(page.getByRole('heading', { name: info.product, level: 1 })).toBeVisible()
  await expect(page.getByText(info.selling_points)).toBeVisible()
  await expect(page.getByRole('link', { name: /竞品分析 带入自家商品规格及卖点/ })).toHaveAttribute('href', /compare\?report=workspace-report/)
  await page.getByRole('link', { name: /证书核验 人工复核记录关联来源报告/ }).click()
  await expect(page.getByText('当前商品项目 · ' + info.product)).toBeVisible()
  await expect(page.getByRole('button', { name: '拍摄证书' })).toBeVisible()
})

test('最近任务显示真实市场调研阶段，打开对应调研记录', async ({ page }) => {
  await signedIn(page)
  const job = {
    id: 'research-workspace-task', status: 'failed', created_at: '2026-12-14T08:15:00+08:00', updated_at: '2026-12-14T08:16:00+08:00',
    query: { market: '美国', platform: 'Amazon', query: '露营灯' }, steps: [{ stage: 'search' }], sources: [], error: '数据源不可用',
  }
  await page.route('**/api/v1/selection/research/jobs', route => route.fulfill({ json: [job] }))
  await page.route('**/api/v1/selection/research/jobs/research-workspace-task', route => route.fulfill({ json: job }))
  await page.goto('/#/')
  const row = page.locator('#home-tasks li').filter({ hasText: '露营灯' })
  await expect(row).toContainText('执行失败')
  await expect(row).toContainText('查询数据源')
  await row.getByRole('link', { name: '查看失败与重试' }).click()
  await expect(page).toHaveURL(/research=research-workspace-task/)
  await expect(page.getByRole('region', { name: '联网市场调研' })).toContainText('数据源不可用')
})

test('四个工具中心的入口都可以打开对应的原有页面', async ({ page }) => {
  await signedIn(page)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/workspace')
  const cards = page.locator('[data-center] a.tool-entry')
  await expect(cards).toHaveCount(15)
  const routes = await cards.evaluateAll(links => links.map(link => link.getAttribute('href')))
  for (const [index, route] of routes.entries()) {
    expect(route).toMatch(/^#\/(?:sales-forecast|compare|warehouse-risk|products|listing|translate|brand-operations|image|compliance|certificates)\b/u)
    await cards.nth(index).click()
    await expect(page).toHaveURL(new URL(route ?? '', page.url()).href)
    await expect(page.locator('.workspace-page:not([inert]) h1')).toBeVisible()
    await page.goBack()
    await expect(cards.nth(index)).toBeVisible()
  }
})

test('首页解析任务描述，把结果送到报告表单供核对', async ({ page }) => {
  await signedIn(page)
  const command = '请帮我分析保温杯在美国市场怎么上架'
  await page.route('**/api/v1/intent/parse', async route => {
    expect(route.request().postDataJSON()).toEqual({ text: command })
    await route.fulfill({ json: { ...info, inferred: ['market'], intent: 'report' } })
  })
  await page.goto('/#/')
  await page.locator('#workspace-input').fill(command)
  await page.getByRole('button', { name: '开始 AI 分析' }).click()
  await expect(page).toHaveURL(/#\/report$/)
  await expect(page.locator('#pf-product')).toHaveValue(info.product)
})

test('首页的商品链接和表格走现有导入接口', async ({ page }) => {
  await signedIn(page)
  const url = 'https://www.amazon.com/dp/EXAMPLE'
  await page.route('**/api/v1/competitors/import', route => {
    expect(route.request().postDataJSON()).toEqual({ url })
    return route.fulfill({ json: { product: { name: info.product }, demo: false } })
  })
  await page.route('**/api/v1/files/extract', route => {
    expect(route.request().headers()['content-type']).toContain('multipart/form-data')
    return route.fulfill({ json: { text: '', truncated: false, tables: [{
      name: '商品资料', rows: [['商品名称', '规格'], ['户外露营灯', '充电式'] ],
    }] } })
  })
  await page.goto('/#/')
  await page.locator('#workspace-input').fill(url)
  await page.getByRole('button', { name: '开始 AI 分析' }).click()
  await expect(page.locator('#pf-product')).toHaveValue(info.product)
  await page.goto('/#/')
  await page.getByRole('button', { name: '上传商品资料' }).click()
  await page.locator('#workspace-upload input[type=file]').setInputFiles({
    name: 'product.csv', mimeType: 'text/csv', buffer: Buffer.from('商品名称,规格\n户外露营灯,充电式'),
  })
  await expect(page.locator('#pf-product')).toHaveValue('户外露营灯')
})

test('项目套图使用已有图种和真实建议，图集 ID 可在同一账号返回项目后读取', async ({ page }) => {
  await signedIn(page)
  const kinds: string[] = []
  const assets: { id: number; kind: string; url: string; scene: string; demo: boolean; created_at: number }[] = []
  let savedIds: number[] = []
  await page.route('**/api/v1/projects/workspace-report', route => route.fulfill({ json: {
    images: assets.filter(asset => savedIds.includes(asset.id)), brand: null, operations: [], documents: [],
    comparisons: [], forecasts: [], research: [], activity: [], reports: [],
  } }))
  await page.route('**/api/v1/projects/workspace-report/images', route => {
    savedIds = route.request().postDataJSON().ids
    return route.fulfill({ status: 204 })
  })
  const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aFcUAAAAASUVORK5CYII=', 'base64')
  await page.route('**/api/v1/images?limit=60', route => route.fulfill({ json: { images: assets } }))
  await page.route('**/api/v1/images/*/content.png', route => route.fulfill({ body: png, contentType: 'image/png' }))
  await page.route('**/api/v1/ask', route => route.fulfill({ json: { answer: '白底商业摄影，保留杯盖原有结构。', demo: false } }))
  await page.route('**/api/v1/images/generate', route => {
    const body = route.request().postDataJSON()
    expect(body).toMatchObject({ product: info.product, count: 1, description: '白底商业摄影，保留杯盖原有结构。' })
    kinds.push(body.image_kind)
    const id = 11 + kinds.length
    const url = '/api/v1/images/' + id + '/content.png'
    assets.push({ id, url, kind: body.image_kind, scene: body.scene, demo: false, created_at: 1797205800 })
    return route.fulfill({ json: { images: [{ id, url }], demo: false } })
  })
  await page.goto('/#/image?report=workspace-report&project=1&mode=scene&assistant=visual')
  await expect(page.locator('#im-product')).toHaveValue(info.product)
  await expect(page.locator('#im-kind')).toContainText('商品场景图')
  await expect(page.locator('#im-desc')).toHaveValue(/可拆洗杯盖[\s\S]*市场信号/)
  await expect(page.locator('#im-market')).toContainText('美国')
  expect(kinds).toHaveLength(0)
  await page.getByRole('button', { name: '生成商品视觉套图' }).click()
  await page.getByRole('button', { name: 'AI 优化提示词' }).click()
  await page.getByRole('button', { name: '采用此提示词' }).click()
  await page.getByRole('button', { name: '生成 4 张图片' }).click()
  await page.getByRole('button', { name: '关联本批到项目' }).click()
  await expect(page.getByText('已将 4 张图片关联到商品项目。')).toBeVisible()
  expect(savedIds).toHaveLength(4)
  expect(kinds.sort()).toEqual(['detail', 'detail_square', 'main', 'scene'])
  await page.getByRole('link', { name: '返回项目' }).click()
  await expect(page).toHaveURL(/#\/projects\/workspace-report/)
  await page.reload()
  await expect(page.locator('.project-images img')).toHaveCount(4)
  await page.getByRole('link', { name: '打开项目图集' }).click()
  await expect(page.getByRole('button', { name: '项目图片' })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.gallery-item')).toHaveCount(4)
  await page.getByRole('button', { name: '使用项目参考图 12' }).click()
  await expect(page.getByRole('button', { name: '查看参考图大图' })).toBeVisible()
})

test('品牌项目读取报告资料并生成 30 天草案，保存后可从该项目恢复', async ({ page }) => {
  await signedIn(page)
  let brand: unknown = null
  const operations: unknown[] = []
  await page.route('**/api/v1/projects/workspace-report', route => route.fulfill({ json: { images: [], brand, operations } }))
  await page.route('**/api/v1/projects/workspace-report/operations', route => {
    operations.push(route.request().postDataJSON())
    return route.fulfill({ status: 204 })
  })
  await page.route('**/api/v1/projects/workspace-report/brand', route => {
    brand = route.request().postDataJSON()
    return route.fulfill({ status: 204 })
  })
  await page.route('**/api/v1/agents/brand-operations/plan', route => {
    expect(route.request().postDataJSON().brief).toMatchObject({ product: info.product, days: 30, market: '美国', channel: 'Amazon' })
    return route.fulfill({ json: {
      plan_markdown: '## 按周期行动清单\n\n- 第 1 周：规划商品卖点内容。\n- 第 2 周：准备素材并核对文案。', demo: false,
    } })
  })
  await page.goto('/#/brand-operations?report=workspace-report&project=1')
  await expect(page.locator('#brand-product')).toHaveValue(info.product)
  await page.getByRole('button', { name: '生成 30 天营销计划' }).click()
  await expect(page.locator('.plan-schedule li')).toHaveCount(2)
  await page.getByRole('button', { name: '转为运营任务' }).first().click()
  await expect(page.locator('.plan-schedule li').first()).toContainText('待执行')
  expect(operations).toEqual([expect.objectContaining({ day: '第 1 周', channel: 'Amazon', title: '规划商品卖点内容。', status: 'pending' })])
  await page.getByRole('button', { name: '保存到本机项目' }).click()
  await page.getByRole('button', { name: '保存到商品项目' }).click()
  await expect(page.getByText('方案已保存到商品项目。')).toBeVisible()
  expect(brand).toMatchObject({ brief: { product: info.product, days: 30 }, plan: { demo: false } })
  await page.reload()
  await page.getByRole('button', { name: '打开本机方案' }).click()
  await expect(page.getByText(/准备素材并核对文案/)).toBeVisible()
  await page.reload()
  await page.getByRole('button', { name: '打开项目方案' }).click()
  await expect(page.getByText(/准备素材并核对文案/)).toBeVisible()
})


test('产品演示区沿用保温杯样例，风险说明不触发生成', async ({ page }) => {
  await signedIn(page)
  await page.route('**/api/v1/tasks?**', route => route.fulfill({ json: { tasks: [] } }))
  await page.emulateMedia({ reducedMotion: 'reduce' })
  let submissions = 0
  await page.route('**/api/v1/tasks', route => {
    if (route.request().method() === 'POST') submissions++
    return route.fulfill({ json: { tasks: [] } })
  })
  await page.goto('/#/home')
  const demo = page.getByRole('region', { name: '产品演示' })
  await expect(demo).toContainText('500 mL')
  await demo.getByRole('button', { name: '上架文案' }).click()
  await expect(demo.locator('[lang="en"]')).toContainText('316 Stainless Steel')
  await demo.getByRole('button', { name: '风险复核' }).click()
  await expect(demo).toContainText('保温 24 小时')
  const advice = demo.locator('#demo-advice')
  await expect(advice).toBeHidden()
  await demo.getByRole('button', { name: '查看处理建议' }).click()
  await expect(advice).toContainText('重新核验')
  await demo.getByRole('link', { name: '用保温杯示例试一遍' }).click()
  await expect(page.locator('#pf-product')).toHaveValue('316 不锈钢保温杯')
  expect(submissions).toBe(0)
})

test('工作台按任务筛选工具，保留输入并支持键盘预填', async ({ page }) => {
  await signedIn(page)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/workspace')
  const launch = page.locator('#workspace-input')
  await launch.fill('便携保温杯')
  const filter = page.getByRole('group', { name: '筛选工具中心' })
  const cards = page.locator('#center-list .tool-entry')
  await filter.getByRole('button', { name: '合规管理' }).click()
  await expect(cards).toHaveCount(2)
  await expect(cards.last()).toHaveAttribute('href', '#/certificates')
  await filter.getByRole('button', { name: '全部' }).click()
  await expect(cards).toHaveCount(15)
  await expect(launch).toHaveValue('便携保温杯')
  await expect(page.getByRole('complementary', { name: '下一步' })).toContainText(info.product)
  await launch.press('Control+Enter')
  await expect(page.locator('#pf-product')).toHaveValue('便携保温杯')
})

test('手机导航可用 Escape 关闭并还原焦点，窄屏入口没有重叠', async ({ page }) => {
  await signedIn(page)
  await page.setViewportSize({ width: 320, height: 820 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/home')
  const menu = page.locator('.landing-menu > summary')
  await expect(page.locator('#home-demo')).toBeVisible()
  await expect(page.getByRole('button', { name: '打开小罗盘' })).toBeHidden()
  await page.getByRole('navigation', { name: '底部导航' }).getByRole('link', { name: '小罗盘' }).click()
  const assistant = page.getByRole('dialog', { name: '小罗盘', exact: true })
  await expect(assistant).toBeVisible()
  await assistant.getByRole('button', { name: '关闭小罗盘' }).click()
  await expect(assistant).toBeHidden()
  await menu.click()
  const mobile = page.getByRole('navigation', { name: '手机首页导航' })
  await expect(mobile).toBeVisible()
  await page.keyboard.press('Tab')
  await page.keyboard.press('Escape')
  await expect(mobile).toBeHidden()
  await expect(menu).toBeFocused()
  await menu.click()
  await mobile.getByRole('link', { name: '进入 AI 工作台' }).click()
  await expect(page.locator('#workspace-input')).toBeEditable()
  const brand = await page.locator('.topbar .brand').boundingBox()
  const search = await page.locator('.topbar .workspace-search > summary').boundingBox()
  expect(brand!.x + brand!.width).toBeLessThanOrEqual(search!.x)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.setViewportSize({ width: 1280, height: 800 })
  await expect(page.locator('.topbar .workspace-search > summary span')).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  const toolbar = await page.locator('.topbar').evaluate(el => el.scrollWidth)
  expect(toolbar).toBeLessThanOrEqual(390)
})

test('全局搜索可以进入工作台和首页，中文输入法确认不应提前导航', async ({ page }) => {
  await signedIn(page)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/home')
  await expect(page.getByRole('link', { name: '我的进度' })).toHaveAttribute('href', '#/home#home-workspace')
  const query = page.locator('#workspace-query')
  await page.keyboard.press('Control+k')
  await query.fill('AI工作台')
  const first = page.locator('#workspace-search-panel a').first()
  await expect(first).toHaveAttribute('href', '#/workspace')
  await query.dispatchEvent('keydown', { key: 'Enter', isComposing: true })
  await expect(page).toHaveURL(/#\/home$/)
  await expect(query).toBeFocused()
  await query.press('Enter')
  await expect(page).toHaveURL(/#\/workspace$/)
  await expect(page.getByRole('heading', { level: 1, name: 'AI 工作台' })).toBeVisible()
  await expect(page.locator('.topbar .workspace-search > summary')).toBeVisible()
  await page.keyboard.press('Control+k')
  await query.fill('首页')
  await query.press('Enter')
  await expect(page).toHaveURL(/#\/home$/)
  await expect(page.getByRole('heading', { name: '欢迎回来，workspace-owner' })).toBeVisible()
})

test('未登录工作台不读取私有项目；可从保温杯示例开始', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
    user: null, ai: { text: false, vision: false, image: false },
  } }))
  let reads = 0
  await page.route('**/api/v1/tasks?**', route => { reads++; return route.fulfill({ json: { tasks: [] } }) })
  await page.goto('/#/workspace')
  const guest = page.locator('.workspace-guest')
  await expect(guest.getByRole('link', { name: '登录账号' })).toHaveAttribute('href', '#/account')
  await expect(guest.getByRole('link', { name: '打开报告工作台' })).toHaveAttribute('href', '#/report?example=1')
  await expect(page.locator('#workspace-input')).toHaveCount(0)
  expect(reads).toBe(0)
})
