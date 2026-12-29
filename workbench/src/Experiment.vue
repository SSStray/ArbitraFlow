<script setup lang="ts">
import {computed,ref} from 'vue'
import { X } from 'lucide-vue-next'
import OfflineBench from './OfflineBench.vue'
import FeedbackBoard from './FeedbackBoard.vue'
import type {Board, Score} from './api'
const props=defineProps<{data:Board;seat:string;busy:boolean;practice?:string}>()
defineEmits<{start:[];close:[];replay:[]}>()
const modal=ref<HTMLDialogElement>()
defineExpose({open:()=>{tab.value='trial';modal.value?.showModal()},hide:()=>modal.value?.close()})
const kind=ref(''), tab=ref('trial')
const eligible=computed(()=>props.data.scores.filter(s=>s.scenario.startsWith(kind.value)))
const all=computed(()=>eligible.value.filter(s=>!s.interrupted&&!s.resumed))
const matched=computed(()=>{
  const groups=new Map<string,Set<string>>()
  for(const s of all.value){
    const key=s.round+'-'+s.scenario
    if(!groups.has(key))groups.set(key,new Set())
    groups.get(key)!.add(s.arm)
  }
  return all.value.filter(s=>groups.get(s.round+'-'+s.scenario)?.size===3)
})
const rate=(rows:Score[],fn:(s:Score)=>boolean)=>rows.length?(100*rows.filter(fn).length/rows.length).toFixed(0)+'%':'—'
function quantile(rows:Score[],p:number,key:'activeMs'|'elapsedMs'|'firstMs'='activeMs'){
  if(!rows.length)return null
  const sorted=rows.map(s=>s[key]).sort((a,b)=>a-b)
  const k=(sorted.length-1)*p, i=Math.floor(k)
  return (sorted[i]+(sorted[Math.ceil(k)]-sorted[i])*(k-i))/1000
}
const stats=computed(()=>['A','B','C'].map(arm=>{
  const rows=matched.value.filter(s=>s.arm===arm)
  const total=rows.reduce((n,s)=>n+s.expectedKeys,0)
  const hit=rows.reduce((n,s)=>n+s.citedKeys,0)
  const avg=(key:'requests'|'redundant'|'modelCalls'|'located'|'adopted'|'reports')=>rows.length?(rows.reduce((sum,r)=>sum+r[key],0)/rows.length).toFixed(1):'—'
  const time=(key:'elapsedMs'|'firstMs')=>rows.length?quantile(rows,.5,key)!.toFixed(1)+' s':'—'
  const tools=rows.filter(s=>s.reports>0)
  return {arm,recall:total?(100*hit/total).toFixed(0)+'%':'—',
    cost:tools.length?(tools.reduce((n,s)=>n+s.assistantMs,0)/tools.length/1000).toFixed(1)+' s':'—',n:rows.length,median:quantile(rows,.5),p90:quantile(rows,.9),
    final:rate(rows,s=>s.finalMatched),first:time('firstMs'),wall:time('elapsedMs'),
    useful:rate(rows.filter(s=>s.asked),s=>s.firstUseful),requests:avg('requests'),redundant:avg('redundant'),
    reads:rate(rows,s=>s.viewed>0),adopt:rate(rows,s=>s.adopted>0),failed:rate(rows,s=>s.failed>0),
    used:rate(rows,s=>s.ranker.startsWith('af-rank')),calls:avg('modelCalls'),
    correct:rate(rows,s=>s.matched),cite:rate(rows,s=>s.keyEvidence),ask:rate(rows,s=>s.asked),
    model:rate(rows,s=>s.engine==='Qwen3-0.6B'),
    routes:rows.reduce((n,s)=>n+s.lookups,0),semantic:rows.reduce((n,s)=>n+s.semanticHits,0),
    unrouted:rows.reduce((n,s)=>n+s.abstained,0)}
}))
const delta=computed(()=>{
  const [a,b,c]=stats.value.map(s=>s.median)
  if(!a||!b||c===null)return ''
  const change=(base:number,value:number)=>value===base?'相同':(value<base?'缩短 ':'增加 ')+(Math.abs(base-value)*100/base).toFixed(1)+'%'
  return '在席时间中位数　B 相比 A '+change(a,b)+'　·　C 相比 B '+change(b,c)
})
function download(){
  const fields=['round','participant','scenario','arm','elapsedMs','action','matched','keyEvidence','asked','engine','interrupted','citedKeys','expectedKeys','citedCount','assistantMs',
    'activeMs','firstMs','lastAction','finalMatched','requests','firstUseful','redundant','ranker',
    'viewed','located','adopted','drafts','edited','failed','resumed','reports','modelCalls','lookups','semanticHits','abstained'] as const
  const lines=props.data.scores.map(s=>fields.map(k=>s[k]).join(','))
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob(['\uFEFF'+[fields.join(','),...lines].join('\r\n')],{type:'text/csv;charset=utf-8'}))
  a.download='review-experiment.csv'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
</script>
<template>
<dialog ref="modal" class="experiment" @cancel.prevent="$emit('close')">
  <div class="line"><h1>对照评测</h1><button class="icon" aria-label="关闭" :disabled="busy" @click="$emit('close')"><X :size="16"/></button></div>
  <nav aria-label="评测方式">
    <button :class="{active:tab==='trial'}" @click="tab='trial'">整单试验</button>
    <button :class="{active:tab==='offline'}" @click="tab='offline'">离线验证</button>
    <button v-if="seat.startsWith('senior')" :class="{active:tab==='feedback'}" @click="tab='feedback'">排序复核</button>
    <button v-if="practice" :class="{active:tab==='practice'}" @click="tab='practice'">练习回放</button>
  </nav>
  <section v-if="tab==='practice'" class="practice">
    <div><b>{{practice}} · {{practice?.startsWith('P')?'双十一价保':'合并退货'}}</b>
      <p>从当前练习的初始材料开始，创建一份独立副本。原工单的记录和进度保持不变，回放不计入三组评测。</p>
    </div>
    <button :disabled="busy" @click="$emit('replay')">创建练习副本</button>
  </section>
  <OfflineBench v-else-if="tab==='offline'"/>
  <FeedbackBoard v-else-if="tab==='feedback'&&seat.startsWith('senior')"/>
  <template v-else>
  <p>三个席位各做六题，每组两题。补证会即时回放，处理或转交才算完成。全程不通知客户、不结算。</p>
  <section>
    <div><b>{{seat.startsWith('senior')?'专员只读':'当前席位 · 第 '+(Math.floor(data.completed/6)+1)+' 轮'}}</b>
      <div class="round" v-if="!seat.startsWith('senior')">
        <div class="progress"><i v-for="n in 6" :key="n" :class="{done:n<=data.completed%6,currentStep:data.active&&n===data.completed%6+1}"/></div>
        <small>{{data.completed%6}} / 6</small>
      </div>
      <p>切出标签暂停在席计时。刷新恢复和跳过的题单独记录。</p>
    </div>
    <button class="primary" :disabled="busy||seat.startsWith('senior')" @click="$emit('start')">{{data.active?'继续当前题':data.completed&&data.completed%6===0?'开始下一轮':'开始下一题'}}</button>
  </section>
  <div class="line"><h2>同轮同题对比</h2><select v-model="kind" aria-label="比较案型"><option value="">全部案型</option><option value="P">价保</option><option value="R">合并退货</option></select></div>
  <div class="wtable"><table>
    <thead><tr><th>分组</th><th>样本</th><th>在席中位数</th><th>在席 P90</th><th>首步匹配</th><th>终步匹配</th><th>完整引用</th><th>平均补证</th><th>首次有效</th></tr></thead>
    <tbody><tr v-for="s in stats" :key="s.arm">
      <td><code>{{s.arm}}</code>{{s.arm==='A'?'纯人工':s.arm==='B'?'规则查证':'AI 辅助'}}</td><td>{{s.n}}</td>
      <td>{{s.median===null?'—':s.median.toFixed(1)+' s'}}</td><td>{{s.p90===null?'—':s.p90.toFixed(1)+' s'}}</td>
      <td>{{s.correct}}</td><td>{{s.final}}</td><td>{{s.cite}}</td><td>{{s.requests}}</td><td>{{s.useful}}</td>
    </tr></tbody>
  </table></div>
  <b>{{delta||'三席做完同轮同题后才纳入比较。'}}</b>
  <p>有效提交 {{all.length}} 题，{{all.length-matched.length}} 题待配齐。分配到 C 组但未用模型的题仍保留。模板标签仅用于核对样例。</p>
  <details><summary>查看在席时间、查证使用与统计口径</summary>
    <div class="wtable"><table>
      <thead><tr><th>组</th><th>首步中位数</th><th>全程中位数</th><th>关键召回</th><th>无新增轮次/单</th><th>补证率</th><th>查看</th><th>引用</th><th>查证异常</th><th>学习排序</th><th>Qwen 使用</th><th>Qwen 报告/单</th><th>查证均耗</th><th>语义建议/问句</th><th>未定位</th></tr></thead>
      <tbody><tr v-for="s in stats" :key="s.arm"><td>{{s.arm}}</td><td>{{s.first}}</td><td>{{s.wall}}</td><td>{{s.recall}}</td><td>{{s.redundant}}</td><td>{{s.ask}}</td><td>{{s.reads}}</td><td>{{s.adopt}}</td><td>{{s.failed}}</td><td>{{s.used}}</td><td>{{s.model}}</td><td>{{s.calls}}</td><td>{{s.cost}}</td><td>{{s.routes?s.semantic+' / '+s.routes:'—'}}</td><td>{{s.routes?s.unrouted:'—'}}</td></tr></tbody>
    </table></div>
    <p>在席时间按页面前台可见时长累加，含可见的查证等待，无法识别离席。首步和全程按服务器时钟。首次有效仅在发过补证的题中计算，关键召回按跨轮命中原文条数计算。</p>
    <p>查看与引用指进入查证栏、从中添加原文的题目比例。Qwen 报告包含复查和语义查询，一份报告可能调用模型多次。查证均耗按返回过报告的题统计，仅含助手处理时间。</p>
    <p>问句只计收到报告的查询，语义建议需人工核对。未定位包含模型弃答和规则未匹配。查证异常包括范围拦截、连接失败和模型降级。跳过和恢复题保留在明细里。</p>
  </details>
  <div class="line"><small>跳过 {{eligible.filter(s=>s.interrupted).length}} 题 · 恢复 {{eligible.filter(s=>s.resumed).length}} 题</small><button class="export-trials" :disabled="!data.scores.length" @click="download">导出全部测评明细</button></div>
  </template>
</dialog>
</template>
<style scoped>
.experiment { width:min(950px,96vw); max-height:92dvh }
h1 { font-size:20px }
nav { flex-wrap:wrap; margin-top:14px; border-bottom:1px solid var(--line); gap:12px }
nav button { padding:9px 6px; border:0; border-bottom:2px solid transparent; border-radius:0; background:none; color:var(--sub) }
nav button.active { color:var(--accent); border-bottom-color:var(--accent) }
p { font-size:13px; color:var(--sub); margin:12px 0 }
section { background:var(--layer); border:1px solid var(--line); border-radius:10px; padding:16px; display:flex; align-items:center; gap:12px; justify-content:space-between; margin:20px 0 }
section p { margin:3px 0 0 }
section button { max-width:120px; flex-shrink:0 }
.wtable { margin:14px 0 20px }
th,td { white-space:nowrap; text-align:right; padding:11px 9px }
th:first-child,td:first-child { position:sticky; left:0; text-align:left; box-shadow:1px 0 var(--line) }
td:first-child { background:var(--panel) }
td code { display:inline-block; padding:1px 5px; border-radius:5px; background:var(--raised); margin-right:7px }
tr:last-child td code { color:var(--accent); background:var(--soft) }
.round { display:flex; align-items:center; gap:12px; margin-top:8px }
.progress { flex:1; max-width:240px }
details { margin-bottom:14px; padding-bottom:14px; border-bottom:1px solid var(--line); color:var(--sub); font-size:12px }
summary { cursor:pointer }
select { padding:6px 10px; font-size:13px }
@media(max-width:560px) {
  .experiment { padding:15px }
  section { align-items:stretch; flex-direction:column }
  section button { max-width:none }
  h1 { font-size:17px }
  h2,select,button { font-size:13px }
}
</style>
