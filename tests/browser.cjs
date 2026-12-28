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
    if (!/^http:\/\/127\.0\.0\.1:49736\/(?:topic|reading)\/\d+$/.test(request.url()))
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

async function reading(browser) {
  const p = await open(browser,'index.html')
  assert(await p.isHidden('#shelf'))
  const view = name => p.click('[data-view="'+name+'"]')
  const first = p.locator('article').first()
  const button = name => first.locator('[data-mark="'+name+'"]')
  const now = Date.now()
  await p.clock.setFixedTime(new Date(now))
  for (const mark of ['star','read','deep']) await button(mark).click()
  await view('review')
  assert((await p.innerText('#journal')).includes('哪一篇还想再见'))
  await view('all')
  await first.locator('.remember').click()
  await p.reload()
  await view('mine')
  assert(await p.isVisible('#shelf'))
  for (const kind of ['read','star','deep']) {
    await p.click('[data-kind="'+kind+'"]')
    assert.equal(await p.locator('.issue:visible').count(),1)
    assert.equal(await button(kind).getAttribute('aria-pressed'),'true')
  }
  await layout(p,'阅读足迹')
  await p.click('#backup summary')
  const backup = p.waitForEvent('download')
  await p.click('#save-marks')
  const file = await (await backup).path()
  const upload={name:'marks.json',mimeType:'application/json',buffer:fs.readFileSync(file)}
  const data=JSON.parse(upload.buffer)
  assert.equal(data.rows.length,1)
  assert.equal(data.rows[0].id,catalog[0].id)
  assert.deepEqual(Object.keys(data.rows[0]).sort(),['date','id','marks','title'])
  await p.setInputFiles('#import-marks', upload)
  await p.waitForFunction(()=>document.querySelector('#import-state').textContent.includes('可补入 0 期'))
  // Keep an explicit rejection, restore only the missing flags and schedule.
  await p.evaluate(date=>localStorage.setItem('jianwei-reading-v1:'+location.pathname,
    JSON.stringify({[date]:{star:false}})),data.rows[0].date)
  await p.reload()
  await view('mine')
  if (!await p.isVisible('#import-marks')) await p.click('#backup summary')
  await p.setInputFiles('#import-marks',{name:'bad.json',mimeType:'application/json',buffer:Buffer.from('[]')})
  await p.waitForFunction(()=>document.querySelector('#import-state').textContent.includes('未改动'))
  await p.setInputFiles('#import-marks', upload)
  await p.click('#merge-marks')
  await p.click('[data-kind="deep"]')
  assert.equal(await button('read').getAttribute('aria-pressed'),'true')
  assert.equal(await button('star').getAttribute('aria-pressed'),'false')
  assert((await p.innerText('#mark-note')).includes('只记在这个浏览器'))
  await button('deep').click()
  assert(await p.isVisible('#empty'))
  await view('map')
  assert.equal(await p.locator('.disciplines button').count(),new Set(catalog.flatMap(i=>i.subjects)).size)
  await layout(p,'知识地图')
  if(await p.locator('.threads button').count()){
    await p.locator('.threads button').last().click()
    const route=await p.locator('#journal > .route a').allTextContents()
    assert(route.length>=2)
    await p.reload()
    assert.deepEqual(await p.locator('#journal > .route a').allTextContents(),route)
  }
  const firstId = catalog[0].id
  const neighbors = catalog.filter(i=>i.related.includes(firstId)||catalog[0].related.includes(i.id))
  assert.equal(await p.locator('.branch').count(), neighbors.length)
  if (neighbors.length) {
    await p.locator('.branch button').first().click()
    assert.equal(await p.inputValue('[aria-label="关联起点"]'),neighbors[0].id)
    await p.locator('#journal details summary').click()
    await p.selectOption('[aria-label="路径终点"]',firstId)
    assert.equal(await p.locator('#journal details .route a').count(),2)
    await p.reload()
    assert.equal(await p.locator('#journal details .route a:visible').count(),2)
    await layout(p,'关联路径')
  }
  await p.locator('.disciplines button').first().click()
  assert(await p.isVisible('#library'))
  await view('week')
  assert(p.url().endsWith('#week'))
  await p.reload()
  assert(await p.isVisible('#journal .weekly'))
  await p.locator('#journal summary').first().click()
  assert(await p.isVisible('#journal details[open] p'))
  await layout(p,'每周回顾')
  await view('review')
  assert((await p.innerText('#journal')).includes('下次回顾'))
  const advance = async days => {
    await p.clock.setFixedTime(new Date(now+days*86400000))
    await view('review')
  }
  await advance(1)
  await p.click('#journal button')
  await layout(p,'回顾题')
  await p.click('#journal .actions button:first-child')
  await advance(2)
  await p.click('#journal button')
  await p.click('#journal .actions button:nth-child(2)')
  await advance(4)
  assert((await p.innerText('#journal')).includes('下次回顾'))
  await advance(5)
  assert(await p.isVisible('#journal button'))
  await p.evaluate(() => {
    localStorage.setItem('jianwei-reading-v1:'+location.pathname,
      JSON.stringify({[document.querySelector('time').textContent]:{read:true,due:1e100,stage:0}}))
  })
  await p.reload()
  await view('review')
  assert((await p.innerText('#storage')).includes('无法保存'))
  await p.addInitScript(()=>Object.defineProperty(window,'localStorage',{get(){throw Error('blocked')}}))
  await p.reload()
  await view('all')
  await button('star').click()
  assert((await p.innerText('#storage')).includes('无法保存'))
  assert.equal(await button('star').getAttribute('aria-pressed'),'true')
  await p.context().close()
  console.log('阅读足迹、备份恢复、双向关联、知识地图、跨日再读、七日札记和存储受限通过')
}

async function reaction(browser) {
  const file='data/reading/'+catalog[0].id+'.html'
  const p=await open(browser,file)
  await p.click('.ratings button:last-child')
  for(const label of ['中段跟不上','说教感重','套路重复'])
    await p.getByRole('button',{name:label}).click()
  assert.equal(await p.locator('.reasons [aria-pressed=true]').count(),2)
  await layout(p,'阅读感受')
  await p.reload()
  assert.equal(await p.locator('.reasons [aria-pressed=true]').count(),2)
  const downloading=p.waitForEvent('download')
  await p.click('[data-export]')
  const record=JSON.parse(fs.readFileSync(await (await downloading).path()))
  assert.equal(record.issue,catalog[0].id)
  assert.equal(record.schema,'jianwei-reading-v1')
  assert.deepEqual(record.reasons,['中段跟不上','说教感重'])
  assert.deepEqual(Object.keys(record).sort(),['issue','rating','reasons','schema','updatedAt'])
  await p.click('.ratings button:first-child')
  assert(await p.isVisible('.why'))
  assert(await p.getByRole('button',{name:'说教感重'}).count()===0)
  await p.getByRole('button',{name:'例子贴切'}).click()
  assert.equal(await p.locator('.reasons [aria-pressed=true]').count(),1)
  await p.click('.ratings button:first-child')
  assert.equal(await p.locator('[aria-pressed=true]').count(),0)
  await p.context().close()
}

async function topic(browser){
  const p=await open(browser,catalog[0].path)
  await p.click('#quick summary')
  await p.locator('#quick').getByRole('button',{name:'想再深入'}).click()
  await p.reload()
  if(!await p.isVisible('[data-topic-export]'))await p.click('#quick summary')
  assert.equal(await p.locator('#quick [aria-pressed=true]').textContent(),'想再深入')
  assert((await p.innerText('#quickStatus')).includes('暂存'))
  const downloading=p.waitForEvent('download')
  await p.click('[data-topic-export]')
  const record=JSON.parse(fs.readFileSync(await (await downloading).path()))
  assert.equal(record.schema,'jianwei-topic-v1')
  assert.equal(record.issue,catalog[0].id)
  assert.deepEqual(record.tags,['想再深入'])
  assert.deepEqual(Object.keys(record).sort(),['issue','schema','tags','updatedAt'])
  await layout(p,'离线选题反馈')
  await p.context().close()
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
  const terms = [first.principle || first.echo || first.intro, first.question || first.title]
  for (const query of [...terms,terms.join(' ')]) {
    await p.fill('#search', first.date + ' ' + query)
    assert.deepEqual(await shown(), [url(first.path)])
    const visible = (await p.locator('.issue:visible').innerText()).toLowerCase()
    for (const word of query.toLowerCase().split(/\s+/)) assert(visible.includes(word))
  }
  await layout(p, '跨字段搜索')
  await p.fill('#search', first.date + ' ' + first.id)
  assert.equal(await p.locator('.match:visible').count(), 0)
  assert.deepEqual(await shown(), [url(first.path)])
  await p.click('#random')
  await p.waitForURL(url(first.path))
  await p.goBack()
  await p.click('#today')
  await p.waitForURL(url(first.path))
  await p.context().close()
  console.log('首页通过 ·', catalog.length, '期 ·', subjects.size, '学科 · 搜索、空状态、随机与最新入口')
}

async function demo(p){
  if(await p.locator('#theatre > summary').count())await p.click('#theatre > summary')
  for(const [selector,result] of [
    ['#lab #vb','#stats'], ['#control #gate','#ledger'], ['#control #swap','#grounds'],
    ['#control #names','#ab'], ['#control #move','#viewSide'], ['#control #turn','#seatSide'],
    ['#timing [data-cut="0"]','#out']
  ]){
    if(!await p.locator(selector).count()||!await p.locator(result).count())continue
    const before=await p.textContent(result)
    if(selector.endsWith('#gate'))await p.press(selector,'ArrowLeft')
    else await p.click(selector)
    assert.notEqual(await p.textContent(result),before,selector)
    await p.click('#reset')
    assert.equal(await p.textContent(result),before)
    assert(await p.isHidden('#quiz'))
  }
  if(await p.locator('#theatre[open]').count())await layout(p,'剧场')
}

async function checkIssue(browser, item) {
  const p = await open(browser, item.path)
  await layout(p, item.id)
  assert.equal(await p.locator('h1').textContent(), item.title)
  assert(await p.isVisible('#sources') && await p.isVisible('#quick summary'))
  assert(await p.isHidden('#quiz'))
  await demo(p)
  assert.equal(await p.locator('#quiz input:checked').count(), 0)
  const links = await p.locator('a[href]').evaluateAll(anchors => anchors.map(a => a.href))
  assert(links.includes(url('index.html')))
  for (const id of item.related) assert(links.includes(url(catalog.find(x => x.id === id).path)))
  if(item.format==='reading'||item.format==='practice'){
    assert(await p.isVisible('#jw-reaction summary'))
    await p.click('#jw-reaction summary')
    await p.click('#jw-reaction .ratings button:last-child')
    assert(await p.isVisible('#jw-reaction .reasons'))
    await p.getByRole('button',{name:'说教感重'}).click()
    await layout(p,item.id+' 感受')
    await p.click('#jw-reaction summary')
  }
  if(item.format==='reading'){
    assert.equal(await p.locator('#quiz').count(),0)
    assert(await p.locator('main').isVisible())
    assert(await p.evaluate(()=>document.querySelector('main').innerText.trim().length>0))
    assert(await p.evaluate(()=>[...document.querySelectorAll('a[href^="#"]')].every(a=>!a.hash||document.getElementById(a.hash.slice(1)))))
    await p.context().close()
    console.log('通过',item.id,item.title,'· 自由阅读、排版、来源与读感')
    return
  }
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
    await reading(browser)
    await reaction(browser)
    await topic(browser)
    const items = process.argv.includes('--latest') ? catalog.slice(0, 1) : catalog
    for (const item of items) await checkIssue(browser, item)
    assert.deepEqual(errors, [])
  } finally {
    await browser.close()
  }
})().catch(error => { console.error(error); process.exitCode = 1 })
