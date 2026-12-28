// Run entirely in fresh offline contexts. Never send a test answer to the local service.
const {chromium} = require('playwright')
const assert = require('node:assert/strict')
const path = require('node:path')
const fs = require('node:fs')
const {pathToFileURL} = require('node:url')

const root = path.resolve(process.argv[2] || '.')
const url = file => pathToFileURL(path.join(root, file)).href
const catalog = JSON.parse(fs.readFileSync(path.join(root, 'data/catalog.json'))).reverse()
const config = path.resolve('data/settings.json')
const settings = fs.existsSync(config) ? JSON.parse(fs.readFileSync(config)) : {}
const errors = []

async function open(browser, file) {
  const p = await browser.newPage({offline: true, viewport: {width: 1280, height: 860}})
  p.setDefaultTimeout(4500)
  p.on('pageerror', e => errors.push(e.message))
  await p.route(/^https?:/, route => {
    const request = route.request()
    if (!/^http:\/\/127\.0\.0\.1:49736\/topic\/\d+$/.test(request.url()))
      errors.push('出现未预期的外部请求')
    return route.abort()
  })
  await p.goto(url(file))
  return p
}

async function layout(p, label) {
  for (const width of [320, 390, 768, 1024, 1440]) {
    await p.setViewportSize({width, height: 844})
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
      [...document.images].every(i => i.complete && i.naturalWidth > 0)), label + ' ' + width)
  }
}

async function archive(browser) {
  const p = await open(browser, 'index.html')
  await layout(p, '首页')
  const shown = () => p.locator('.issue:visible').evaluateAll(cards => cards.map(c => c.href))
  const targets = items => items.map(i => url(i.path))
  assert.deepEqual(await shown(), targets(catalog))
  assert.equal(await p.getAttribute('#today', 'href'), catalog[0].path)
  const date = new Intl.DateTimeFormat('sv-SE', {timeZone:settings.timezone || 'Asia/Shanghai'}).format(new Date())
  assert.equal(await p.textContent('#today'), catalog[0].date === date ? '今日专题' : '最新一期')
  const subjects = new Set(catalog.flatMap(item => item.subjects))
  for (const subject of subjects) {
    await p.selectOption('select', subject)
    assert.deepEqual(await shown(), targets(catalog.filter(i => i.subjects.includes(subject))))
  }
  await p.fill('#search', '没有这个结果-zzzzz')
  assert(await p.isVisible('#empty') && await p.isDisabled('#random'))
  await p.click('#clear')
  assert.deepEqual(await shown(), targets(catalog))
  const first = catalog[0]
  await p.selectOption('select', first.subjects[0])
  await p.fill('#search', first.date + ' ' + first.id)
  assert.deepEqual(await shown(), [url(first.path)])
  await p.click('#random')
  await p.waitForURL(url(first.path))
  await p.goBack()
  await p.click('#today')
  await p.waitForURL(url(first.path))
  await p.context().close()
  console.log('首页通过 ·', catalog.length, '期 ·', subjects.size, '学科 · 搜索、空状态、随机与最新入口')
}

async function checkIssue(browser, item) {
  const p = await open(browser, item.path)
  await layout(p, item.id)
  assert.equal(await p.locator('h1').textContent(), item.title)
  assert(await p.isVisible('#sources') && await p.isVisible('#quick summary'))
  assert(await p.isHidden('#quiz'))
  assert.equal(await p.locator('#quiz input:checked').count(), 0)
  const links = await p.locator('a[href]').evaluateAll(anchors => anchors.map(a => a.href))
  assert(links.includes(url('index.html')))
  for (const id of item.related) assert(links.includes(url(catalog.find(x => x.id === id).path)))
  await p.press('#immerse', 'Space')
  await p.reload()
  assert(await p.isVisible('#quiz'))
  await layout(p, item.id + ' 练习')
  await p.click('#submit')
  assert(await p.isHidden('#report'))
  const groups = []
  for (const name of ['q0','q1','q2']) {
    const field = p.locator('#quiz input[name=' + name + ']')
    const types = await field.evaluateAll(inputs => inputs.map(i => i.type))
    if (types.length === 1 && types[0] === 'number') {
      const cases = item.numericTests?.[name]
      assert(Array.isArray(cases) && cases.length >= 2 && cases.every(Number.isFinite),
        name + ' 需要 numericTests 中的正确值和超出容差的值')
      groups.push({n:cases.length, answer: k => field.fill(String(cases[k])), numeric:true})
    } else {
      assert(types.length >= 2 && types.every(t => t === 'radio'), name + ' 单选组不完整')
      groups.push({n:types.length, answer: k => field.nth(k).check()})
    }
  }
  const results = []
  for (let round = 0; round < Math.max(...groups.map(g => g.n)); round++) {
    if (round) await p.click('#retry')
    for (const group of groups) await group.answer(round % group.n)
    await p.click('#submit')
    assert(await p.isVisible('#report'))
    const record = JSON.parse(await p.locator('#quiz textarea').inputValue())
    results.push(round ? record.重试.at(-1) : record.首次作答)
    assert.equal(results[round].length, 3)
    assert.deepEqual(record.首次作答, results[0])
  }
  groups.forEach(({n, numeric}, i) => {
    const decisions = results.slice(0, n).map(rows => rows[i].正确)
    assert(decisions.every(v => typeof v === 'boolean'))
    assert.equal(decisions.filter(Boolean).length, 1)
    if (numeric) assert.equal(decisions[0], true)
  })
  assert(await p.evaluate(() => [...document.querySelectorAll('a[href^="#"]')]
    .every(a => !a.hash || document.getElementById(a.hash.slice(1)))))
  const downloading = p.waitForEvent('download')
  await p.click('#download')
  const result = JSON.parse(fs.readFileSync(await (await downloading).path()))
  assert.equal(result.期号, item.id)
  assert.deepEqual(result.首次作答, results[0])
  await p.reload()
  assert.deepEqual(JSON.parse(await p.locator('#quiz textarea').inputValue()).首次作答, results[0])
  await p.click('#immerse')
  assert(await p.isHidden('#quiz'))
  await p.context().close()
  console.log('通过', item.id, item.title, '· 阅读、排版、判分、重试、导出与恢复')
}

;(async () => {
  const channel = process.env.JIANWEI_BROWSER || (settings.browser !== 'auto' && settings.browser) ||
    (process.platform === 'darwin' && fs.existsSync('/Applications/Microsoft Edge.app') ? 'msedge' : 'chromium')
  const browser = await chromium.launch(channel === 'chromium' ? {} : {channel})
  try {
    await archive(browser)
    const items = process.argv.includes('--latest') ? catalog.slice(0, 1) : catalog
    for (const item of items) await checkIssue(browser, item)
    assert.deepEqual(errors, [])
  } finally {
    await browser.close()
  }
})().catch(error => { console.error(error); process.exitCode = 1 })
