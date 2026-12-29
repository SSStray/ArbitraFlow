<script setup lang="ts">
import {computed,ref,watch} from 'vue'
import {ApiError,request as post,money, evidenceOf, type Group, type Report, type Detail} from './api'
import {requestDraft,risks,writingSource} from './guidance'
import DraftText from './DraftText.vue'
import type {Brief} from './api'
const props=defineProps<{report:Report;brief?:Brief;data:Detail;editing:boolean;focusText:string;current:boolean;selected:string[]}>()
const emit=defineEmits<{focus:[id:string];cite:[id:string];prepare:[request:string]}>()
const flags:Record<string,string>={MULTI:'连续问答',CORRECTION:'有更正',HANDOFF:'交接关联',CHECK_SKU:'待核同款',REVERSAL:'有撤销'}
const sources=computed(()=>new Map(evidenceOf(props.data).map(s=>[s.id,s])))
const whole=(g:Group)=>g.refs.every(id=>props.selected.includes(id))
function add(g:Group){
  for(const id of g.refs)if(!props.selected.includes(id))emit('cite',id)
}
const marked=computed(()=>props.report.plan.groups.filter(g=>g.flags.some(f=>f==='CORRECTION'||f==='REVERSAL')))
const recorded=ref(props.data.events.some(e=>e.kind==='RANK_NOTE'))
const sending=ref(false),feedbackError=ref('')
async function prefer(g:Group){
  const {id,dossier,version}=props.data.ticket
  sending.value=true
  feedbackError.value=''
  try{
    await post('/cases/'+id+'/rank-feedback',{version,dossier,preferred:g.refs})
    recorded.value=true
  }catch(e){feedbackError.value=e instanceof ApiError?e.message:'反馈连接失败，请重试。'}
  finally{sending.value=false}
}
const disputed=computed(()=>props.data.ticket.scenario.includes('03-'))
const hasRisk=computed(()=>!!props.report.plan.alerts.length)
// Preserve the measured order. Expand chains and retractions even if ranked lower.
const pinned=(g:Group)=>g.flags.some(f=>['REVERSAL','HANDOFF','CORRECTION'].includes(f))
const linked=computed(()=>props.report.plan.groups.find(g=>g.flags.includes('HANDOFF')))
const expanded=(g:Group,i:number)=>(!intent.value||intent.value===primary.value)
  &&(pinned(g)||(i===0&&!linked.value))
const last=computed(()=>props.data.rounds.at(-1))
const price=computed(()=>!!props.data.sample.price)
const primary=computed(()=>price.value?'conversation':'intake')
const titles:Record<string,string>={conversation:'买家与店铺问答',pricing:'订单及结算',refund:'退款与撤销',terms:'适用条款',parcel:'运单与揽收',intake:'拆包与入库',supplement:'本轮补证'}
const advice:Record<string,string[]>={
  INCLUDED:['售前答复有含券承诺','常规条款排除平台券，店铺答复可能扩大了范围。','核实同款和承诺主体后，再决定是否追加补差。','请提供本单下单时适用的含券补差活动页和例外条件。'],
  EXCLUDED:['售前答复排除了平台券','券后价和店铺直降口径不同。','若无其他承诺，可考虑维持原结果并说明已退构成。','请提供付款前完整活动页及是否另有含券承诺的记录。'],
  UNCLEAR:['店铺承诺范围待确认','买家明确问及平台券，回复未明确适用范围。','建议先向商家补证，核实当时的活动口径。','请提供下单时的活动页和完整客服答复，注明平台券是否包含在店铺补差内。'],
  MISSING_LINK:['拆包记录无法对应包裹','入库只见上衣，现有片段不足以确定退回件数。','请仓库补齐面单至拆包的连续记录和异常筐明细。','请提供本包裹面单、封签至开箱的连续视频，以及长裤条码的补扫记录。'],
  SCAN_CONFLICT:['找到长裤补扫线索','正常入库只见上衣，另有长裤补扫记录。','先核对包裹、条码与已退流水，再考虑仅处理长裤。','请确认异常筐补扫的工位、条码、时间及对应运单。'],
  CHECK_SEQUENCE:['退回件数尚有争议','买家称寄回两件，仓库开箱只见一件。','比对封包、揽收实重和连续开箱材料，必要时转专员。','请补充运单对应的称重原始记录及完整开箱视频。']
}
const info=computed(()=>advice[props.report.topic])
const conflict=computed(()=>props.report.modelTopic&&props.report.modelTopic!==props.report.topic)
const collapsed=ref(false)
watch(()=>props.report,()=>collapsed.value=false)
const intent=computed(()=>props.report.plan.route.tool)
const semantic=computed(()=>props.report.plan.route.via==='qwen')
const rows=computed(()=>{
  const result=props.report.steps.map((step,i)=>({
    tool:step.tool, source:props.focusText?(semantic.value&&i===0?'模型匹配':'系统核对'):
      props.report.engine==='rules'?'规则':i<2?'模型选取':'系统核对',
    items:props.report.citations.filter(c=>step.refs.includes(c.id))
  }))
  const priority=intent.value||(price.value?'conversation':'intake')
  return result.sort((a,b)=>Number(b.tool===priority)-Number(a.tool===priority))
})
const reversalContext=computed(()=>{
  if(intent.value!=='intake'||!marked.value.some(g=>g.flags.includes('REVERSAL')))return []
  // Keep the ordinary same-parcel preview alongside retractions. A match still requires a human check.
  return props.report.plan.groups[0].refs.filter(id=>!marked.value.some(g=>g.refs.includes(id)))
})
const lookup=computed(()=>{
  if(!props.focusText||!intent.value||rows.value[0]?.tool!==intent.value)return []
  let ids=rows.value[0].items.map(s=>s.id)
  if(intent.value===primary.value){
    ids=marked.value.length?[...marked.value.flatMap(g=>g.refs),...reversalContext.value]
      :(linked.value||props.report.plan.groups[0]).refs
  }
  return [...new Set(ids)].map(id=>sources.value.get(id)!).filter(Boolean)
})
const others=computed(()=>rows.value.filter(row=>row.tool!==primary.value))
const request=computed(()=>props.data.rounds.length||!price.value?requestDraft(props.data,'MERCHANT'):info.value[3])
const replyText=ref('')
const reply=computed(()=>props.brief?'您好，我们正在核对这笔订单的相关记录。关于“'+props.brief.comparison.guides[0].question+'”这一问题，我们会在核实后向您反馈。':price.value?
  `您好，目前这笔订单记录显示已退 ${money(props.data.items[0].refunded)}。您反馈的差额我们会结合店铺直降、平台券和下单前的客服承诺逐项核实，确认后再向您反馈。`:
  `您好，我们会按合包运单逐件核对入库记录，重点查询长裤是否有漏扫或补扫。上衣和长裤是两笔申请，长裤这笔目前显示已退 ${money(props.data.items[1].refunded)}，核实后再向您反馈。`)
</script>
<template>
  <section class="report">
    <button type="button" class="cite" :aria-expanded="!collapsed" @click="collapsed=!collapsed">{{collapsed?'展开':'收起'}}</button>
    <small>{{focusText?'追查 · '+focusText:'预审 · '+data.sample.sources.length+' 条原始材料'}} · 引用 {{report.citations.length}} 条</small>
    <div v-if="focusText&&current" class="direct" role="status">
      <template v-if="lookup.length">
        <div class="line"><b>{{titles[intent]}}</b><small>{{semantic?'Qwen 建议':'关键词匹配'}} · 待核</small></div>
        <button v-for="s in lookup" :key="s.id" type="button" :aria-label="'查看匹配原文 '+s.id" @click="$emit('focus',s.id)">
          <span>{{s.label}}<i>{{s.body}}</i></span><code>{{s.id}} ↗</code>
        </button>
        <small v-if="reversalContext.length">已并列撤销记录与同包首组，请核对两者是否对应。</small>
        <small v-else>仅定位相关记录，所问细节可能尚未记载。</small>
      </template>
      <template v-else>未能可靠定位，请使用全卷检索或换个问法。下方保留本单的常规核对结果。</template>
    </div>
    <template v-if="!disputed">
    <h3>{{hasRisk?'有待复核的记录':info[0]}}</h3>
    <template v-if="hasRisk">
      <p class="warn" v-for="a in report.plan.alerts" :key="a">{{risks[a]}}</p>
      <button v-for="g in marked" :key="g.refs.join()" class="risk-link" @click="$emit('focus',g.refs[g.refs.length-1])">定位更正原文 ↗</button>
    </template>
    <p v-else>{{info[1]}}</p>
    <p v-if="conflict" class="warn">模型和规则意见不同，请先核实原文。<br>模型推测　{{advice[report.modelTopic!][0]}}<br>规则提示　{{info[0]}}</p>
    <p v-if="!hasRisk" class="next"><b>建议</b>　{{conflict?'暂缓采纳建议，复查证据或请专员核对。':info[2]}}</p>
    <p v-if="linked" class="link-note"><b>同一交接单</b>　已关联拆包与复核记录，请核对包裹及条码。</p>
    </template>
    <p v-if="last" class="latest"><button type="button" class="jump" @click="$emit('focus',last.id)">新增 v{{last.version}} ↗</button> {{last.reply}}</p>
    <div v-show="!collapsed">
    <div class="line rank-label"><b>优先核对 · {{report.plan.groups.length}} 组</b>
      <small :title="report.plan.ranker">{{report.plan.ranker==='rules'?'规则排序':report.plan.changed?'学习排序 · 已调整':'学习排序 · 同规则'}}</small>
    </div>
    <details v-for="(g,i) in report.plan.groups" :key="g.refs.join()" class="trace priority" :open="expanded(g,i)">
      <summary><span>{{i+1}}　{{sources.get(g.refs[0])?.label}}</span><small>{{g.flags.map(f=>flags[f]).join(' · ')||g.refs.length+' 条'}}</small></summary>
      <div class="excerpt" v-for="id in g.refs" :key="id">
        <button type="button" class="jump" :aria-label="'定位原文 '+id" @click="$emit('focus',id)">{{id}} ↗</button>
        <button v-if="editing" type="button" class="cite" :aria-pressed="selected.includes(id)" @click="$emit('cite',id)">{{selected.includes(id)?'✓ 已引用':'＋ 引用'}}</button>
        <p>{{sources.get(id)?.body}}</p>
      </div>
      <div class="group-actions" v-if="editing">
        <button class="add-group" type="button" @click="add(g)" :disabled="whole(g)">{{whole(g)?'已完整引用':'引用本组 '+g.refs.length+' 条'}}</button>
        <button v-if="i>0&&data.ticket.state==='REVIEW'&&!recorded" class="prefer" type="button" :disabled="sending" @click="prefer(g)" title="仅提交这组原文给专员复核，不改变工单或模型">这组应优先</button>
      </div>
    </details>
    <p v-if="recorded" class="recorded" role="status">已记录排序反馈，仅供专员复核。</p>
    <p v-if="feedbackError" class="warn" role="alert">{{feedbackError}}</p>
    <details class="trace" v-for="row in others" :key="focusText+row.tool" :open="intent===row.tool">
      <summary>{{titles[row.tool]}} <small>{{row.source}} · {{row.items.length}}</small></summary>
      <div v-for="c in row.items" :key="c.id" class="excerpt">
        <button type="button" class="jump" :aria-label="'定位原文 '+c.id" @click="$emit('focus',c.id)">{{c.id}} ↗</button>
        <button v-if="editing" type="button" class="cite" :aria-pressed="selected.includes(c.id)" @click="$emit('cite',c.id)">{{selected.includes(c.id)?'✓ 已引用':'＋ 引用'}}</button>
        <p>{{c.body}}</p>
      </div>
    </details>
    <button v-if="!disputed&&editing&&(!data.ticket.state.startsWith('TEST')||data.rounds.length<3)" class="prepare" @click="$emit('prepare',request)">查看商家补证草稿</button>
    <details class="reply"><summary>客户回复草稿 · 仅供编辑</summary>
      <textarea v-if="data.ticket.state.startsWith('TEST')" aria-label="客户回复草稿" :value="reply" rows="5"/>
      <DraftText v-else aria-label="客户回复草稿" v-model="replyText" :suggestion="reply" :source="writingSource(brief)" rows="5" placeholder="点击查看可编辑回复建议"/>
    </details>
    <small>建议与文案使用核查模板，须人工确认。</small>
    </div>
  </section>
</template>
<style scoped>
.rank-label { margin-top:15px; font-size:13px; color:var(--text) }
.rank-label small { color:var(--accent); font-size:11px }
.priority>summary span { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
.priority>summary small { flex-shrink:0 }
.priority[open]>summary { color:var(--accent) }
.priority[open] .excerpt { border-color:var(--stroke) }
.group-actions { display:flex; align-items:center; gap:8px; margin:6px 0 }
.group-actions button,.risk-link { padding:5px 9px; font-size:12px; color:var(--accent); background:var(--soft); border:none }
.group-actions .prefer { background:none; color:var(--sub) }
.recorded { color:var(--good); font-size:12px; margin-block:10px }
.risk-link { margin:6px 5px 3px 0; background:var(--raised); color:var(--warning) }
.link-note { color:var(--sub); font-size:12px; margin:8px 0 }
.link-note b { color:var(--accent) }
.latest { margin-top:12px; color:var(--body); font-size:var(--dense-copy); line-height:1.7 }
.report { margin-top:14px }
.direct { margin:10px 0 14px; padding:10px 12px; background:var(--soft); border:1px solid var(--stroke); border-radius:9px; color:var(--text) }
.direct .line { margin-bottom:5px; color:var(--accent) }
.direct .line small { font-size:11px; color:var(--sub) }
.direct button { display:flex; width:100%; background:transparent; border:0; text-align:left; padding:7px 0; gap:8px; border-radius:3px; font-size:12px; font-weight:500; color:var(--body) }
.direct button+button { border-top:1px solid var(--line) }
.direct span { min-width:0; flex:1 }
.direct i { display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden; font-style:normal; font-weight:400; font-size:var(--dense-copy); margin-top:3px; color:var(--text) }
.direct code { flex-shrink:0; color:var(--accent); font-size:11px }
h3 { margin:7px 0 }
.next { padding:9px 11px; background:var(--soft); margin:10px 0; border-radius:8px }
.next b { color:var(--accent) }
.report .trace { display:block; border-bottom:1px solid var(--line); padding:9px 1px; margin:0 }
summary { font-size:13px; cursor:pointer; color:var(--body); display:flex; gap:8px; align-items:center; min-height:24px }
summary::-webkit-details-marker { display:none }
summary::before { content:""; width:6px; height:6px; border:solid var(--sub); border-width:0 1.5px 1.5px 0; transform:rotate(-45deg); margin:0 4px 0 2px }
details[open]>summary::before { transform:rotate(45deg); border-color:var(--accent) }
summary small { margin-left:auto; color:var(--quiet) }
.cite { float:right; color:var(--accent); font-size:12px; border:none; padding:3px 6px; background:none }
.cite[aria-pressed=true] { color:var(--good) }
.trace .excerpt { margin-block:10px }
.excerpt p { margin-top:6px; color:var(--body); font-size:var(--dense-copy) }
.warn { margin-top:8px; padding-left:9px; border-left:2px solid var(--warning) }
.reply { margin:12px 0 }
.reply textarea { margin-top:8px; font-size:var(--dense-copy) }
</style>
