import type { Brief, Detail, Report, Source } from './api'

// Only use facts already visible to this reviewer. Never infer future replies.
export function requestDraft(data:Detail,target:string){
  if(data.sample.price&&data.sample.sources.some(s=>s.type==='SHOP'&&!s.label.includes('售后')&&/登记|审批/.test(s.body)))return target==='BUYER'
    ? '请确认除已有售前登记对话外，是否还收到过本款的含券补差承诺？如有请补充完整对话和商品卡，可遮住账号、地址等无关信息。'
    : '请核对 '+data.sample.disputedLine+' 的平台券差额登记单，提供当时的活动条款、登记时间及活动组审批结果。如未审批请说明进度。'
  if(target==='BUYER')return data.sample.price
    ? '请补充与本次商品有关的其他价保承诺记录。如无其他约定，可直接说明。'
    : '请提供包裹 '+data.sample.tracking+' 封包前后的寄件凭证，如有揽收实重请一并提供。'
  const prior=data.rounds.filter(r=>r.target==='MERCHANT').map(r=>r.reply).join(' ')
  if(data.sample.price)return prior.includes('活动页')
    ? '活动页已收到。请补充本单付款前针对平台券的单独承诺原文，如无请说明。'
    : '请提供本单付款时关于平台优惠券是否计入店铺补差的活动说明。'
  const {tracking,disputedLine}=data.sample
  if(data.cues.some(c=>c.field==='LINK'&&c.state==='MENTION')&&!data.cues.some(c=>c.field==='SCAN'&&c.state==='MENTION'))
    return '已收到 '+tracking+' 的开袋记录。请仅补充异常筐内长裤 '+disputedLine+' 的补扫结果、时间和对应包裹。'
  if(data.cues.some(c=>c.field==='SCAN'&&c.state==='REVOKED'))
    return '请提供 '+tracking+' 的原始开箱片段及 '+disputedLine+' 撤销补扫时对应的交接记录，注明误绑原因。'
  return '请补充 '+tracking+' 从面单到拆包的连续记录以及长裤 '+disputedLine+' 的异常入库或补扫记录。'
}

export function checkPrompt(data:Detail,brief?:Brief){
  if(brief?.phrasing.status==='PROPOSED')return '请核对'+brief.phrasing.check+'。'+brief.phrasing.question
  return brief?.comparison.guides[0].question??(data.sample.price?'下单前是否有针对本款的价保承诺？':'请查本单拆包和入库记录。')
}
export function writingSource(brief?:Brief,generated=false){
  if(generated&&brief?.phrasing.status==='PROPOSED')return '本地模型草稿'
  return brief?.comparison.via==='MODEL'?'模型选题 · 模板草稿':brief?'核查指引 · 模板草稿':'本单模板'
}
export function reasoningDraft(data:Detail,brief:Brief|undefined,mode:'decision'|'transfer'|'return',cited:Source[]){
  const line=data.sample.disputedLine
  const phrase=checkPrompt(data,brief)
  const refs=cited.length?'相关原文见 '+cited.map(s=>s.id).join('、')+'。':''
  if(mode==='return')return '请补充 '+line+' 的证据关联说明，并说明相反材料如何核实。'+phrase
  if(mode==='transfer')return '本单争议商品为 '+line+'，请专员对照双方陈述复核。'+phrase+refs
  const scope='本次仅核对 '+line+'。'
  const excerpt=cited.map(s=>data.rounds.find(r=>r.id===s.id)?.reply??s.body).find(body=>body.length<=110)
  return scope+(excerpt?'所引材料记载“'+excerpt+'”。':'')+phrase+refs
}
export function completeSearch(text:string,items:string[]){
  const q=text.trim().toLowerCase()
  return q?items.find(s=>s.length>q.length&&s.toLowerCase().startsWith(q))??'':''
}
export function acceptSearch(e:KeyboardEvent,hint:string,apply:(text:string)=>void){
  const el=e.target as HTMLInputElement
  if(!hint||e.isComposing||e.altKey||e.shiftKey||e.metaKey||e.ctrlKey||
     el.selectionStart!==el.value.length||el.selectionEnd!==el.value.length)return
  e.preventDefault()
  apply(hint)
}

export const risks:Record<string,string>={
  REVERSAL:'出现撤销或误绑，先核实更正后的记录。',
  CORRECTION:'同一段答复有更正，请连同前文阅读。',
  CONFLICT:'不同答复的口径有冲突，请核实适用范围。',
  UNLINKED:'商家回复缺少本包裹编号，归属待核。'
}

export function checkCitations(report:Report|undefined,selected:string[]){
  if(!report||!selected.length)return ''
  for(const g of report.plan.groups){
    if(g.flags.some(f=>f==='CORRECTION'||f==='REVERSAL')&&!g.refs.every(id=>selected.includes(id)))
      return '有更正或撤销记录尚未完整引用，请复核上下文。'
  }
  if(report.plan.groups.some(g=>g.refs.some(id=>selected.includes(id))&&!g.refs.every(id=>selected.includes(id))))
    return '当前只引用了部分记录，请核对同组上下文。'
  if(report.plan.alerts.includes('CONFLICT'))return risks.CONFLICT
  return ''
}
