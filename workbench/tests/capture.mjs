import { chromium } from 'playwright'
import { mkdir } from 'node:fs/promises'
import assert from 'node:assert/strict'

// Render the same Vue records that a reviewer sees. Use only the isolated six-scenario demo.
const browser=await chromium.launch({channel:'chrome',headless:true})
try {
  const page=await browser.newPage({viewport:{width:1450,height:920},deviceScaleFactor:2})
  await page.goto('http://127.0.0.1:18091/')
  await page.evaluate(async()=>{ const pic=new Image(); pic.src='/records/catalog.png'; await pic.decode() })
  await mkdir('public/records',{recursive:true})
  for (const [code,key,tabs] of [['P01-A','shoe',['ORD','CART']],['R01-A','clothes',['ORD']]]) {
    await page.locator('.tickets button').filter({hasText:code}).first().click()
    await page.locator('.heading').filter({hasText:code}).waitFor()
    for (const tab of tabs) {
      await page.locator('[data-tab="'+tab+'"]').click()
      const record=page.locator('.mobile')
      assert.match(await record.innerText(),/自建样例/)
      await record.screenshot({path:'public/records/'+key+'-'+tab+'.png'})
    }
  }
} finally {await browser.close()}
