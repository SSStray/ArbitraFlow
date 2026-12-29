<script setup lang="ts">
import {computed,nextTick,ref,watch} from 'vue'
import {X} from 'lucide-vue-next'
import {ApiError,request,type Inquiry} from './api'
import InquiryCard from './InquiryCard.vue'
import Hypotheses from './Hypotheses.vue'
import DraftText from './DraftText.vue'

const opened=ref(false)
const dialog=ref<HTMLDialogElement>(),buyer=ref(''),merchant=ref(''),records=ref('')
const plan=ref<Inquiry>(),error=ref(''),busy=ref(false)
const rows=computed(()=>records.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean))
const outlines=['我的诉求是…，当时的情况是…','店铺的解释是…，依据是…','材料来源…，记录时间…，原文…']
const incomplete=computed(()=>[buyer.value,merchant.value,...rows.value].some(v=>outlines.includes(v.trim())))
const invalid=computed(()=>rows.value.length>5||rows.value.some(r=>r.length>120))
let version=0
watch([buyer,merchant,records],()=>{version++;plan.value=undefined;error.value=''})
function clear(){
  opened.value=false
  buyer.value=merchant.value=records.value=''
  plan.value=undefined
  error.value=''
  version++
}
async function assess(){
  if(incomplete.value||invalid.value||busy.value)return
  const current=version
  busy.value=true
  error.value=''
  plan.value=undefined
  try{
    const response=await request<Inquiry>('/assessment-preview',{
      buyer:buyer.value.trim(),merchant:merchant.value.trim(),sources:rows.value
    })
    if(version===current)plan.value=response
  }catch(e){
    if(version===current)error.value=e instanceof ApiError?e.message:'研判服务暂不可用，请稍后再试。'
  }finally{busy.value=false}
}
async function open(){
  opened.value=true
  await nextTick()
  dialog.value?.showModal()
}
defineExpose({open})
</script>
<template>
  <dialog v-if="opened" ref="dialog" class="preview" aria-label="新案试研" @close="clear">
    <div class="line">
      <h2>新案试研</h2>
      <button class="icon" aria-label="关闭试研" @click="dialog?.close()"><X :size="18"/></button>
    </div>
    <p>不选案型，直接用双方陈述和原文生成一个核查问题。仅在本机运行，不建工单、不入训练库。请先隐去个人信息。</p>
    <form @submit.prevent="assess">
      <div class="parties">
        <label>买家陈述<DraftText source="填写结构" :suggestion="outlines[0]" v-model="buyer" maxlength="140" required rows="4" placeholder="具体发生了什么？"/></label>
        <label>商家陈述<DraftText source="填写结构" :suggestion="outlines[1]" v-model="merchant" maxlength="140" required rows="4" placeholder="商家如何解释？"/></label>
      </div>
      <label>已有材料 <small>每行一条，最多 5 条，每条不超过 120 字</small>
        <DraftText source="填写结构" :suggestion="outlines[2]" v-model="records" rows="4" maxlength="650" placeholder="粘贴订单快照、聊天原话、操作日志等。注明来源和时间。"/>
      </label>
      <p v-if="incomplete" class="warn">请用实际陈述或材料替换填写示例。</p>
      <p v-else-if="invalid" class="warn">请缩短材料或减少行数。</p>
      <div class="line">
        <small>{{rows.length}} / 5 条材料 · 关闭即清空</small>
        <button class="primary" :disabled="busy||invalid||incomplete||!buyer.trim()||!merchant.trim()">{{busy?'本地研判中…':'生成查证建议'}}</button>
      </div>
    </form>
    <p v-if="error" class="warn" role="alert">{{error}}</p>
    <InquiryCard v-if="plan" :plan="plan" :rows="rows"/>
    <Hypotheses v-if="plan?.comparison" :plan="plan.comparison" :rows="rows"/>
  </dialog>
</template>
<style scoped>
.preview { width:min(640px,94vw); margin:auto; max-height:90dvh; overflow:auto }
.preview p { margin:8px 0; font-size:13px; line-height:1.65; color:var(--sub) }
.preview label { display:block; font-size:13px; margin:6px 0 }
.preview textarea { width:100%; margin-top:6px; font-size:14px; line-height:1.55; resize:vertical }
.parties { display:grid; grid-template-columns:1fr 1fr; gap:14px }
.preview .primary { width:auto; margin:0 }
@media(max-width:550px){.parties{display:block}.preview{padding:15px}.parties textarea{height:76px}}
</style>
