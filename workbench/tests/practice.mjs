// Only automated repeat runs need a copy. Normal users can open every scenario from the queue.
export async function practiceCopy(page,code){
  await page.locator('.tickets button').filter({hasText:code}).first().click()
  await page.locator('.heading').filter({hasText:code}).waitFor()
  await page.locator('.trial-btn').click()
  await page.locator('.experiment nav button:has-text("练习回放")').click()
  const next=page.waitForResponse(r=>r.url().endsWith('/'+code+'/runs'))
  await page.locator('.experiment .practice button').click()
  const detail=await (await next).json()
  await page.locator('.heading').filter({hasText:detail.ticket.id.slice(0,6)}).waitFor()
  return detail
}
