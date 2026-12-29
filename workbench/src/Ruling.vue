<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import { ArrowRight, ClipboardCheck, CheckCircle2, AlertCircle, X } from 'lucide-vue-next'
import { type Detail, type Report, money, seats, audience, labels, evidenceOf } from './api'
import {requestDraft,checkCitations,reasoningDraft,writingSource,completeSearch,acceptSearch} from './guidance'
import DraftText from './DraftText.vue'
import type {Brief} from './api'

const props=defineProps<{data:Detail; seat:string; busy:boolean;initial:string[];report?:Report;brief?:Brief}>()
const emit=defineEmits<{submit:[action:string,payload?:Record<string,unknown>]; focus:[ref:string];draft:[value:string]}>()
const ticket=computed(()=>props.data.ticket)
const trial=computed(()=>ticket.value.state.startsWith('TEST'))
const mine=computed(()=>props.seat===ticket.value.owner)
const specialist=computed(()=>props.seat.startsWith('senior'))
const returned=computed(()=>[...props.data.events].reverse().find(e=>e.kind==='SEND_BACK'))
const returnReason=ref('')
const transferReason=ref('')
const tab=ref('decision'), result=ref(''), reason=ref(''), amount=ref(''), confirmed=ref(false)
const refs=ref<string[]>([...props.initial]), second=ref(false), target=ref('MERCHANT'), text=ref('')
const order=computed(()=>props.data.settlements.at(-1))
const price=computed(()=>!!props.data.sample.price)
const product=computed(()=>props.data.items.find(i=>i.lineId===props.data.sample.disputedLine)!)
const validAmount=computed(()=>/^\d+(\.\d{1,2})?$/.test(amount.value)&&Number(amount.value)>0
  && Math.round(Number(amount.value)*100)<=props.data.limit)
const disputed=computed(()=>ticket.value.scenario.includes('03-'))
const needsReview=computed(()=>disputed.value||!!returned.value||second.value)
const basis=computed(()=>props.data.rounds.some(r=>r.target==='MERCHANT'&&refs.value.includes(r.id))||props.data.sample.sources.some(s=>
  refs.value.includes(s.id)&&(price.value?s.type==='SHOP':s.type==='INTAKE')))
const query=ref('')
const sources=computed(()=>evidenceOf(props.data))
const checks:Record<string,string>={SCOPE:'优惠券范围',LINK:'面单与开箱',SCAN:'长裤补扫'}
const states:Record<string,string>={OPEN:'未定位',MENTION:'找到描述',PENDING:'待核实',REVOKED:'有撤销'}
const reviewNote=computed(()=>checkCitations(props.report,refs.value))
const maxRequests=computed(()=>trial.value&&props.data.rounds.length>=3)
const repeat=computed(()=>ticket.value.state!=='TEST_A'&&text.value&&props.data.rounds.some(r=>
  r.target===target.value&&r.question.replace(/\s/g,'')===text.value.replace(/\s/g,'')))
const evidence=computed(()=>sources.value.filter(s=>[s.id,s.label,s.body].join(' ').toLowerCase().includes(query.value.trim().toLowerCase())))
const cited=computed(()=>refs.value.map(id=>sources.value.find(s=>s.id===id)!))
function cite(id:string){
  if(refs.value.includes(id))refs.value=refs.value.filter(k=>k!==id)
  else refs.value.push(id)
}
const filterHint=computed(()=>trial.value?'':completeSearch(query.value,sources.value.flatMap(s=>[s.id,s.label])))
const notice=computed(()=>{
  if(trial.value)return ''
  const guide=props.brief?.comparison.guides[0]
  const base=requestDraft(props.data,target.value)
  if(props.data.rounds.some(r=>r.target===target.value&&r.question.endsWith(base)))return ''
  return guide&&target.value==='MERCHANT'?guide.question+base:base
})
const pendingStep=computed(()=>{
  if(tab.value==='ask'&&maxRequests.value)return '本题已补证三轮，可转交或完成处理'
  if(tab.value==='ask')return text.value.trim()?'':'请填写补证通知'
  if(tab.value==='transfer')return transferReason.value.trim()?'':'请填写转交原因'
  if(!result.value)return '请选择处理结论'
  if(result.value==='GRANT'){
    if(!validAmount.value)return '请输入有效金额'
    if(!confirmed.value)return '请勾选人工核实项'
    if(!basis.value)return price.value?'请引用售前答复或补证':'请引用拆包记录或补证'
  }
  if(!reason.value.trim())return '请填写处理依据'
  if(!refs.value.some(r=>r!=='POL'))return '请至少引用一条案件证据'
  return ''
})
const submitLabel=computed(()=>{
  if(tab.value==='ask')return trial.value?'提交并查看回复':'确认发起补证'
  if(tab.value==='transfer')return trial.value?'记录转交选择':'转交专员'
  if(trial.value)return '记录处理选择'
  return '提交人工决定'
})
watch(target,()=>text.value='')
function handleSubmit() {
  if(props.busy||pendingStep.value)return
  if(tab.value==='ask'){
    if(text.value.trim())emit('submit','evidence-requests',{target:target.value,text:text.value,refs:refs.value})
    return
  }
  if(tab.value==='transfer'){
    emit('submit','transfer',{reason:transferReason.value,refs:refs.value})
    return
  }
  emit('submit','decisions',{result:result.value,lineId:props.data.sample.disputedLine,
    amountFen:result.value==='GRANT'?Math.round(Number(amount.value)*100):0,reason:reason.value.trim(),
    confirmed:confirmed.value,refs:refs.value,secondReview:needsReview.value})
}
function draft(){
  text.value=requestDraft(props.data,target.value)
  emit('draft',text.value)
}
async function prepare(suggestion?:string,recipient='MERCHANT'){
  tab.value='ask'
  if(!text.value){
    target.value=recipient
    await nextTick()
    if(suggestion){text.value=suggestion;emit('draft',suggestion)}
    else draft()
  }
  await nextTick()
  document.querySelector<HTMLTextAreaElement>('.ruling textarea')?.focus()
}
const hasDraft=computed(()=>!!(result.value||reason.value||transferReason.value||text.value||returnReason.value||refs.value.length))
defineExpose({prepare,hasDraft,cite,refs})
</script>
<template>
<section class="ruling">
  <div class="line section-heading">
    <h2><ClipboardCheck :size="18"/>人工处理</h2>
    <small v-if="!trial" :class="'status '+ticket.state">{{labels[ticket.state]}}</small>
    <small v-else>第 {{data.rounds.length+1}} 次操作</small>
  </div>
  <div class="item-summary" v-if="!trial">
    <div class="item-preview" :class="{trousers:!price}" aria-hidden="true"></div>
    <div><strong>{{price?'轻量缓震跑步鞋':'直筒休闲长裤'}}</strong>
      <small>{{price?'黑白 / 42 码':'黑色 / M 码'}}　× 1</small>
      <code>{{product.lineId}}</code>
    </div>
    <div class="paid"><small>实付</small><b>{{money(product.paid)}}</b></div>
  </div>
  <div v-if="data.decision" class="outcome">
    <h3>{{data.decision.result==='GRANT'?'支持本次申请':'维持原结果'}}</h3>
    <strong v-if="data.decision.amount">{{money(data.decision.amount)}}</strong>
    <p>{{data.decision.reason}}</p>
    <small>{{seats[data.decision.reviewer]}} · 引用 {{data.decision.evidence_refs}}</small>
  </div>
  <template v-if="['OPEN','ESCALATED'].includes(ticket.state)">
    <p class="muted">{{ticket.senior?'转交案件须由专员接手。':'领取后可补证、转交或提交决定。'}}</p>
    <button class="primary" :disabled="busy||(ticket.senior&&!specialist)" @click="emit('submit','claim')">
      {{ticket.senior?'专员接手':'领取工单'}} <ArrowRight :size="16"/>
    </button>
  </template>
  <template v-else-if="['APPROVAL','EXPIRED'].includes(ticket.state)">
    <p v-if="data.decision?.result==='DENY'">请由另一名专员核对维持原结果的依据。通过后结案，不执行赔付。</p>
    <p v-else>请由另一名专员核对决定和金额。未授权前不会执行。</p>
    <button class="primary" :disabled="busy||!specialist||mine" @click="emit('submit',ticket.state==='APPROVAL'?'approve':'renew')">{{data.decision?.result==='DENY'?'确认复核并结案':'确认复核并授权'}}</button>
    <form v-if="ticket.state==='APPROVAL'&&specialist&&!mine" class="send-back" @submit.prevent="emit('submit','send-back',{reason:returnReason})">
      <label>退回原因 · 仅内部可见<DraftText :suggestion="reasoningDraft(data,brief,'return',[])" :source="writingSource(brief,true)" v-model="returnReason" maxlength="1000" placeholder="材料不足或金额不符时，可退回重审"/></label>
      <button :disabled="busy||!returnReason.trim()">退回重审</button>
    </form>
  </template>
  <template v-else-if="ticket.state==='QUEUED'">
    <p>已授权，等待独立模拟执行进程返回回执。</p><small>{{order?.status}} · 尝试 {{order?.attempts}} 次</small>
  </template>
  <template v-else-if="ticket.state==='CLOSED'">
    <h3 class="success"><CheckCircle2 :size="16"/>{{order?.receipt?'模拟结算完成':'已结案，无需执行'}}</h3>
    <small v-if="order?.receipt">{{order.receipt}}</small>
  </template>
  <p v-else-if="!mine">当前由 {{seats[ticket.owner!]}} 办理，请切换至对应席位。</p>
  <template v-else-if="ticket.state==='WAITING'">
    <p>正在等待{{audience[ticket.pendingTarget!]}}补证。超期后会回到人工队列。</p>
    <button class="primary" :disabled="busy" @click="emit('submit','replay')">回放{{audience[ticket.pendingTarget!]}}补证</button>
  </template>
  <template v-else>
    <p v-if="returned" class="warn">专员已退回。{{returned.body}}。再次支持申请须复核。</p>
    <div v-if="data.cues.length" class="reply-checks">
      <div class="line"><b>商家补证核对</b><small>找到描述仍须核实</small></div>
      <div v-for="cue in data.cues" :key="cue.field" class="line" :class="{warn:cue.state!=='MENTION'}">
        <span>{{checks[cue.field]}}</span>
        <button type="button" v-if="cue.source" @click="emit('focus',cue.source)">{{states[cue.state]}} · v{{data.rounds.find(r=>r.id===cue.source)?.version}} ↗</button>
        <small v-else>{{states[cue.state]}}</small>
      </div>
    </div>
    <nav>
      <button :class="{active:tab==='decision'}" @click="tab='decision'">处理决定</button>
      <button :class="{active:tab==='ask'}" @click="tab='ask'">定向补证</button>
      <button v-if="!specialist" :class="{active:tab==='transfer'}" @click="tab='transfer'">转交</button>
    </nav>
    <form @submit.prevent="handleSubmit">
      <template v-if="tab==='ask'">
        <label>接收方<select v-model="target"><option value="MERCHANT">商家</option><option value="BUYER">买家</option></select></label>
        <label>对外补证通知<DraftText :key="target" :suggestion="notice" :source="target==='MERCHANT'?writingSource(brief):'买家补证模板'" @accept="emit('draft',$event)" v-model="text" maxlength="1000" placeholder="仅告知对方需要提供的材料"/></label>
        <button v-if="!text&&ticket.state!=='TEST_A'&&!maxRequests" type="button" @click="draft">使用补证模板</button>
        <small class="warn" v-if="repeat">同样的问题已经问过，请核实已有回复。</small>
      </template>
      <template v-else-if="tab==='transfer'">
        <label>转交原因 · 仅内部可见<DraftText key="transfer" :suggestion="trial?'':reasoningDraft(data,brief,'transfer',cited)" :source="writingSource(brief,true)" v-model="transferReason" maxlength="1000"/></label>
      </template>
      <template v-else>
        <label>处理结论<select v-model="result"><option disabled value="">请选择</option><option value="GRANT">{{price?'追加补差':'退还长裤货款'}}</option><option value="DENY">维持原结果</option></select></label>
        <template v-if="result==='GRANT'">
          <label>本次金额（元） · 上限 {{money(data.limit)}}<input v-model="amount" inputmode="decimal" placeholder="手动输入"/></label>
          <small v-if="amount&&!validAmount" class="warn">请核对可退金额，最多两位小数</small>
          <label class="check"><input type="checkbox" v-model="confirmed"/>{{price?'已核实店铺另行承诺覆盖平台券':'已核实争议长裤的退回依据'}}</label>
        </template>
        <small v-if="result==='GRANT'&&!basis">请引用{{price?'店铺客服答复':'开箱记录'}}或相关补证。</small>
        <label><span>处理依据<small class="private">仅内部可见</small></span><DraftText key="decision" :suggestion="trial?'':reasoningDraft(data,brief,'decision',cited)" :source="writingSource(brief,true)" v-model="reason" maxlength="1000" placeholder="记录你核实的事实和规则"/></label>
      </template>
      <fieldset class="references"><legend>引用证据 <small>已选 {{refs.length}}</small></legend>
        <div v-if="refs.length" class="selected-refs">
          <div v-for="s in cited" :key="s.id">
            <button type="button" :title="s.body||s.label" :aria-label="'定位已引原文 '+s.id" @click="emit('focus',s.id)">
              <code>{{s.id}}</code><span>{{s.label.replace('店铺客服','客服')}}</span>
            </button>
            <button type="button" class="icon" :aria-label="'移除引用 '+s.id" title="移除引用" @click="cite(s.id)"><X :size="14"/></button>
          </div>
        </div>
        <kbd v-if="filterHint" class="search-hint">Tab {{filterHint}}</kbd>
        <input v-model="query" @keydown.tab="acceptSearch($event,filterHint,v=>query=v)" type="search" aria-label="筛选引用" @keydown.enter.prevent placeholder="按编号或关键词筛选"/>
        <div class="ref-list">
          <small v-if="!evidence.length" class="empty">没有匹配的材料</small>
          <div v-for="s in evidence" :key="s.id" class="ref-row" :title="s.body">
            <label class="check"><input type="checkbox" :value="s.id" v-model="refs"/><span>{{s.label.replace('店铺客服','客服')}}</span></label>
            <button type="button" class="jump" :title="'定位原文 '+s.id" @click="emit('focus',s.id)">{{s.id}}</button>
          </div>
        </div>
      </fieldset>
      <small class="warn" v-if="tab==='decision'&&reviewNote">{{reviewNote}}</small>
      <p v-if="tab==='decision'&&disputed" class="hint"><AlertCircle :size="14"/>争议版的两种决定均须另一位专员复核。</p>
      <template v-else-if="tab==='decision'&&result==='GRANT'&&!trial">
        <label v-if="!returned" class="check"><input type="checkbox" v-model="second"/>交由专员二次复核</label>
        <p class="hint"><AlertCircle :size="14"/> {{needsReview?'须复核通过后授权模拟执行':price?'承诺不明确或有更正时，转专员复核':'提交后授权独立模拟执行'}}</p>
      </template>
      <div class="form-actions">
        <small v-if="pendingStep" role="status">{{pendingStep}}</small>
        <button class="primary" :disabled="busy||!!pendingStep">{{submitLabel}}</button>
      </div>
    </form>
  </template>
</section>
</template>
