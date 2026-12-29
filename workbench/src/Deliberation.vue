<script setup lang="ts">
import {computed,ref} from 'vue'
import {ApiError,request,type Detail,type Inquiry} from './api'
import InquiryCard from './InquiryCard.vue'
import {requestDraft} from './guidance'
import Hypotheses from './Hypotheses.vue'
import type {Brief} from './api'

type Assessment={
  dossier:number
  focus:'BUYER'|'MERCHANT'|'BOTH'|'UNCLEAR'|'OFFLINE'
  step:'ASK_BUYER'|'ASK_MERCHANT'|'VERIFY'|'ESCALATE'
  refs:Record<string,string[]>
  inquiry:Inquiry
}
const props=defineProps<{data:Detail;brief?:Brief;loading:boolean}>()
const emit=defineEmits<{focus:[id:string];prepare:[text:string,target:string]}>()
const result=ref<Assessment>(),busy=ref(false),error=ref('')
const price=computed(()=>!!props.data.sample.price)
const focusText={
  BUYER:'Qwen 建议先核买家推论',MERCHANT:'Qwen 建议先核商家推论',BOTH:'Qwen 建议双向核对',
  UNCLEAR:'Qwen 未给出稳定顺序',OFFLINE:'本轮未获得模型核查顺序'
}
const keys=computed(()=>result.value?.refs??{})
function ids(...groups:string[]){return [...new Set(groups.flatMap(k=>keys.value[k]??[]))]}
const readings=computed(()=>{
  const f=keys.value
  const buyer={name:'买家',point:price.value
    ? f.exchange?'核对所问商品和完整答复。其他款式或活动下的答复不能直接套用。':'未匹配到同款售前问答，需人工检查原文。'
    : f.weight?'只有计费重，无法据此确认袋内有几件。':'申请记录不能单独证明实际装入的商品。',
    refs:price.value?ids('exchange','other','proof'):ids('parcel','weight','proof')}
  const merchant={name:'商家',point:price.value
    ? f.refund?'已退流水与是否另有约定要分开核对。':'请核对退款状态，申请记录不能证明款项到账。'
    : f.reversal?'有更正记录，请复查补扫的最终归属。':f.trace?'有同包补扫线索，需交叉核对原片和入库记录。':
      f.gap?'发现画面缺口或暂记线索，需核实包裹归属。':'核对面单到开箱是否完整，并查找异常入库记录。',
    refs:price.value?ids('refund','cart','scope'):ids('normal','gap','intake','refund')}
  return result.value?.focus==='MERCHANT'?[merchant,buyer]:[buyer,merchant]
})
const action=computed(()=>{
  const f=keys.value
  if(f.reversal)return '补扫存在撤销或更正。先交专员核对更正后的归属，暂停引用原补扫。'
  if(!f.policy||!f.refund)return '缺少对应规则或成功流水，请专员复查原始记录。'
  switch(result.value?.step){
    case 'ASK_MERCHANT':return price.value
      ? f.registration?'登记或送审不等于明确承诺。核对登记内容、适用范围和审批结果。':'请商家核对付款时的活动细则及本款是否另有明确承诺。'
      : '请核对面单、完整开箱记录与争议商品的补扫明细。留意其他包裹的相似条码。'
    case 'ASK_BUYER':return '已收到商家对活动的补充说明。向买家核对是否另有承诺，已有截图无需重复提交。'
    case 'VERIFY':return price.value?'已有同款答复线索。核实完整上下文、适用条件和已退范围，再由人工判断。':
      '核对原片、交接单与条码，确认补扫未撤销、争议商品未退后，再提交人工复核。'
    case 'ESCALATE':return f.scope&&f.proof
      ? '双方都已回应，仍需核对例外是否成立。停止重复催证，交专员核对。'
      : '存在更正或材料不足，交专员复核。避免重复催证或直接归责。'
    default:return ''
  }
})
const target=computed(()=>result.value?.step==='ASK_BUYER'?'BUYER':'MERCHANT')
async function assess(){
  const {id,dossier}=props.data.ticket
  busy.value=true
  error.value=''
  try{
    const a=await request<Assessment>('/cases/'+id+'/assessment',{guide:props.brief?.comparison.guides[0].id??''})
    if(a.dossier===dossier)result.value=a
    else error.value='材料已更新，请重新研判。'
  }catch(e){error.value=e instanceof ApiError?e.message:'无法研判，可继续人工查证。'}
  finally{busy.value=false}
}
</script>
<template>
  <section class="deliberation">
    <div class="line">
      <b>双方争点 · v{{data.ticket.dossier}}</b>
      <button class="assess" :disabled="busy||loading" @click="assess">{{busy?'核对中…':result?'重新研判':'综合研判'}}</button>
    </div>
    <p v-if="error" class="warn" role="alert">{{error}}</p>
    <small v-if="loading">正在检索指引、比对假设并准备草稿…</small>
    <small v-else-if="busy">正在交换双方陈述顺序，复查推论…</small>
    <template v-if="result">
      <InquiryCard :plan="result.inquiry" @focus="emit('focus',$event)"/>
      <small>{{focusText[result.focus]}}{{result.focus==='OFFLINE'?'':' · 已交换顺序复查'}}</small>
      <section class="reading" v-for="r in readings" :key="r.name">
        <p><b>{{r.name}}</b>　{{r.point}}</p>
        <button class="jump" v-for="id in r.refs" :key="id" @click="emit('focus',id)">{{id}} ↗</button>
      </section>
      <div class="action">
        <b>下一步 · 规则建议</b>
        <p>{{action}}</p>
        <button class="jump" v-for="id in ids('trace','reversal','policy')" :key="id" @click="emit('focus',id)">{{id}} ↗</button>
        <button v-if="result.step.startsWith('ASK_')" class="prepare" @click="emit('prepare',requestDraft(data,target),target)">查看{{target==='BUYER'?'买家':'商家'}}补证草稿</button>
      </div>
      <details>
        <summary>给买家的进度说明 · 参考话术</summary>
        <p>已收到您的反馈。我们会核对{{price?'商品适用的活动条件、下单前的沟通记录和已退明细':'退货运单、仓库验收情况和各件商品的退款明细'}}，核实后再向您反馈。</p>
      </details>
    </template>
    <Hypotheses v-if="brief" :plan="brief.comparison" :reviewed="brief.reviewedQuestion" :version="brief.dossier" :previous="brief.previous" @focus="emit('focus',$event)"/>
    <InquiryCard v-if="!result&&brief?.phrasing.status==='PROPOSED'" :plan="brief.phrasing" @focus="emit('focus',$event)"/>
  </section>
</template>
<style scoped>
.deliberation { margin-top:14px; padding:12px; border-radius:12px; border:1px solid var(--line); font-size:13px }
.assess { color:var(--accent); background:var(--soft); border:none; padding:6px 11px; font-size:13px }
small { display:block; margin-top:6px; line-height:1.55 }
.reading { border-top:1px solid var(--line); margin-top:11px; padding-top:10px }
p { line-height:1.65; margin:4px 0 }
.jump { font-size:12px; margin-right:8px; padding-block:4px }
.action { background:var(--soft); margin-top:10px; padding:11px; border-radius:9px }
.action>b { color:var(--accent) }
.prepare { margin-top:9px; width:100%; font-size:13px; background:var(--raised) }
details { margin:12px 0 0; line-height:1.6 }
summary { cursor:pointer; color:var(--sub) }
</style>
