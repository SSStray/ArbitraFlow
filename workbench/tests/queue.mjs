// Run on a fresh in-memory demo. Queue navigation must never create a case.
import assert from 'node:assert/strict'
import {chromium} from 'playwright'
const browser=await chromium.launch({channel:'chrome',headless:true})
const page=await browser.newPage({viewport:{width:1440,height:900}})
const errors=[]
let created=0
page.on('pageerror',e=>errors.push(e.message))
page.on('request',r=>{if(r.url().endsWith('/runs'))created++})
const rows=page.locator('.tickets>button')
const click=selector=>page.locator(selector).click()
try {
  const response=page.waitForResponse(r=>r.url().endsWith('/queue'))
  await page.goto('http://127.0.0.1:18091/')
  await page.locator('.service-time').waitFor()
  const snapshot=await (await response).json()
  assert.equal(snapshot.entries.length,14)
  assert.equal(await rows.count(),14)
  assert(snapshot.entries.every((e,i,all)=>!i||e.deadlineAt>=all[i-1].deadlineAt))
  assert.equal(await page.locator('.tickets time').count(),14)
  assert.equal(await page.locator('.heading .replays').count(),0)
  assert.match(await rows.first().innerText(),/紧急/)
  assert.match(await rows.first().innerText(),/申请 \d\d-\d\d \d\d:\d\d/)
  assert.match(await page.locator('.service-time').innerText(),/首轮处理/)
  if(process.argv[2])await page.screenshot({path:process.argv[2]+'-queue.png'})
  await click('.queue-rule')
  await page.locator('dialog.deadlines[open]').waitFor()
  await click('button[aria-label="关闭队列规则"]')
  for(const priority of ['URGENT','HIGH']){
    await click('.triage .'+priority)
    assert.equal(await rows.count(),snapshot.entries.filter(e=>e.priority===priority).length)
    assert.equal(await page.locator('.task.'+priority).count(),await rows.count())
  }
  await click('.queue nav button:has-text("争议")')
  assert.equal(await rows.count(),2)
  await click('.tickets button:has-text("R03-A")')
  await page.locator('.heading:has-text("R03-A")').waitFor()
  await click('.queue nav button:has-text("全部")')
  await page.locator('.search input').fill('P03-A')
  assert.equal(await rows.count(),1)
  await page.locator('.search input').press('Enter')
  await page.locator('.heading:has-text("P03-A")').waitFor()
  await click('[aria-label="清空搜索"]')
  await click('.triage .READY')
  assert.equal(await rows.count(),14)
  for(const width of [1366,1180,1024,961,960,768,390,320]){
    await page.setViewportSize({width,height:830})
    const bad=await page.evaluate(()=>['html','header','.queue','.queue nav','.triage','.tickets>button','.breadcrumb','.service-time']
      .filter(s=>{const el=document.querySelector(s);return el.scrollWidth>el.clientWidth+1}))
    assert.deepEqual(bad,[],'Overflow at '+width+': '+bad.join(', '))
    if(width===390&&process.argv[2])await page.screenshot({path:process.argv[2]+'-narrow.png'})
  }
  assert.equal(created,0)
  assert.deepEqual(errors,[])
  console.log('PASS: 14 direct cases, deadlines, priority and seat filters, 8 widths, no new runs')
}finally{await browser.close()}
