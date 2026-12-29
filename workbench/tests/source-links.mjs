// Run on the isolated 18091 fixture only. All trial cases are deliberately skipped.
// The frozen audit never enters the application bundle, requests contain only the question.
import {chromium} from 'playwright'
import {readFile,writeFile} from 'node:fs/promises'
import assert from 'node:assert/strict'

const {rows}=JSON.parse(await readFile('../docs/experiments/v4/routes.json','utf8'))
assert.equal(new Set(rows.map(r=>r.query)).size,80)
const cases=rows.map(({query,case:code,expected},i)=>({query,code,expected,index:i+1}))
// Reference labels are deliberately independent of the returned category, order, and aliases.
function targets({expected,query,code},sources){
  if(!expected||/说错颜色|异常筐的登记|最后谁|谁把实物/.test(query))return []
  const find=(pattern,kind)=> {
    const match=sources.filter(s=>s.type===kind&&pattern.test(s.label+' '+s.body))
    assert.equal(match.length,1,query+' · '+pattern)
    return match[0].id
  }
  switch(expected){
    case 'conversation':{
      const start=query.startsWith('最早')?sources.findIndex(s=>s.type==='BUYER'):
        sources.findIndex(s=>s.type==='BUYER'&&/我把卫衣和黑裤子|黑白42|42黑白/.test(s.body))
      assert(start>=0)
      const n=code.startsWith('P')&&!query.startsWith('最早')?3:2
      const exchange=sources.slice(start,start+n)
      assert(exchange.slice(1).every(s=>s.type==='SHOP'))
      return exchange.map(s=>s.id)
    }
    case 'pricing':return /两次看的鞋/.test(query)?['ORD','CART']:[/结算页|抵扣|用了那张券/.test(query)?'CART':'ORD']
    case 'refund':return [/哪条流水|撤销/.test(query)?find(/系统撤销/,'REFUND'):'PAID']
    case 'terms':return ['POL']
    case 'parcel':return [/两份售后|两个申请/.test(query)?'PARCEL':'WEIGHT']
    case 'intake':{
      const open=find(/拆包复核 · W-31 .*RP-01(?![0-9])/,'INTAKE')
      if(code==='R04-B')return [open,find(/二次清点/,'INTAKE')]
      if(code==='R04-C'){
        const correction=find(/更正记录/,'INTAKE')
        return query.includes('台位')?[correction]:[open,correction]
      }
      return [open]
    }
    default:throw Error('Missing reference label')
  }
}

function summary(log){
  const rate=(list,p)=>{
    const t=list.map(r=>r.ms).sort((a,b)=>a-b),k=(t.length-1)*p,i=Math.floor(k)
    return t.length?Number((t[i]+(t[Math.ceil(k)]-t[i])*(k-i)).toFixed(1)):null
  }
  const summarize=all=>{
    const pos=all.filter(r=>r.expected),neg=all.filter(r=>!r.expected)
    const noEvidence=pos.filter(r=>!r.target.length)
    return {n:all.length,positive:pos.length,route:pos.filter(r=>r.tool===r.expected).length,
      exact:pos.filter(r=>r.hit).length,first:pos.filter(r=>r.first).length,
      missing:noEvidence.length,suggestedOnMissing:noEvidence.filter(r=>r.buttons.length).length,
      negative:neg.length,negativeLinks:neg.filter(r=>r.buttons.length).length,
      rejected:all.filter(r=>r.via==='blocked').length,links:all.reduce((n,r)=>n+r.buttons.length,0),
      totalMs:Number(all.reduce((n,r)=>n+r.ms,0).toFixed(1)),p50:rate(all,.5),p90:rate(all,.9)}
  }
  const left=log.filter(r=>r.arm==='B'),right=log.filter(r=>r.arm==='C')
  const qwen=right.filter(r=>r.via==='qwen'||r.via==='abstain')
  const paired=left.filter(r=>r.expected).map(b=>{
    const c=right.find(x=>x.index===b.index)
    assert.deepEqual(c.target,b.target)
    return {code:b.code,change:Number(c.hit)-Number(b.hit)}
  })
  return {B:summarize(left),C:summarize(right),model:summarize(qwen),firstModelMs:qwen[0]?.ms,
    wins:paired.filter(x=>x.change>0).length,losses:paired.filter(x=>x.change<0).length,
    byCase:Object.fromEntries([...new Set(left.map(x=>x.code))].sort().map(code=>[code,
      [left,right].map(list=>list.filter(r=>r.code===code&&r.hit).length)]))}
}

const browser=await chromium.launch({channel:'chrome',headless:true})
const page=await browser.newPage({viewport:{width:1440,height:900}})
const errors=[],log=[]
page.on('pageerror',e=>errors.push(e.message))
page.setDefaultTimeout(24000)
const one=s=>page.locator(s).first(),click=s=>one(s).click(),wait=s=>one(s).waitFor()

async function lookup(q,arm,sources){
  const target=targets(q,sources)
  assert(target.every(id=>sources.some(s=>s.id===id)))
  await one('.askbox textarea').fill(q.query)
  await page.evaluate(query=>{
    window.queryElapsed=null
    document.querySelector('.askbox button').addEventListener('click',()=>{
      const start=performance.now()
      function frame(){
        const header=document.querySelector('.report>small')
        if(header?.textContent.includes(query)||document.querySelector('.assistant > .warn')){
          requestAnimationFrame(()=>{window.queryElapsed=performance.now()-start})
        }else requestAnimationFrame(frame)
      }
      requestAnimationFrame(frame)
    },{once:true,capture:true})
  },q.query)
  const asked=page.waitForResponse(r=>r.url().endsWith('/analyses'))
  await click('.askbox button')
  const response=await asked
  await page.waitForFunction(()=>window.queryElapsed!==null)
  const ms=await page.evaluate(()=>Math.round(window.queryElapsed*10)/10)
  let via='blocked',tool='',buttons=[],assistantMs=null
  if(response.status()===422){
    assert(!q.expected)
    await wait('.assistant > .warn:has-text("仅能查找本单")')
    assert.equal(await page.locator('.direct button').count(),0)
  }else{
    assert.equal(response.status(),200)
    const {plan,elapsedMs}=await response.json()
    assistantMs=elapsedMs
    assert(ms+1>=elapsedMs,'Stale result measured for '+q.query)
    assert(!plan.modelFallback,'Qwen runtime required')
    via=plan.route.via
    tool=plan.route.tool
    await wait('.report>small:has-text("'+q.query+'")')
    buttons=await page.evaluate(()=>Array.from(document.querySelectorAll('.direct button'),b=>b.getAttribute('aria-label').split(' ').at(-1)))
    assert.equal(Boolean(tool),Boolean(buttons.length))
    for(const id of buttons){
      assert(sources.some(s=>s.id===id))
      await click('.direct button[aria-label="查看匹配原文 '+id+'"]')
      await wait('#ref-'+id+'.highlight, #ref-'+id+' .highlight')
    }
  }
  const hit=tool===q.expected&&target.length>0&&target.every(id=>buttons.includes(id))
  log.push({...q,arm,target,via,tool,buttons,hit,first:tool===q.expected&&target.includes(buttons[0]),ms,assistantMs})
}

try{
  await page.goto('http://127.0.0.1:18091/')
  await wait('.heading')
  for(const seat of ['agent1','agent2','agent3']){
    await one('header select').selectOption(seat)
    await click('.trial-btn')
    for(let n=0;n<6;n++){
      const next=page.waitForResponse(r=>r.url().endsWith('/trials/next'))
      await click('.experiment .primary')
      const {ticket,sample}=await (await next).json()
      const code=ticket.scenario,arm=ticket.state.at(-1)
      await wait('.trialInfo')
      if(arm==='A')assert.equal(await page.locator('.assistant').count(),0)
      else{
        await click('[data-pane="assistant"]')
        await wait('.rank-label')
        for(const q of cases.filter(x=>x.code===code))await lookup(q,arm,sample.sources)
        console.log(arm,code,log.length)
      }
      await click('.trialInfo button')
      await wait('.experiment[open]')
    }
    await click('.experiment .icon')
  }
  assert.deepEqual(errors,[])
  assert.equal(new Set(log.map(r=>r.arm+r.query)).size,160)
  const result=summary(log)
  assert.equal(result.B.missing,4)
  assert(result.model.n>0)
  assert.equal(result.B.negativeLinks+result.C.negativeLinks,0)
  if(process.argv[2])await writeFile(process.argv[2],JSON.stringify({summary:result,log},null,2)+'\n',{flag:'wx'})
  console.log(JSON.stringify(result))
}finally{await browser.close()}
