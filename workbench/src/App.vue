<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { RotateCw, ListChecks, Clock3, ChevronRight, Download, Sun, Moon, Keyboard, X, Search,
  ChevronDown, ArrowRight, ArrowUpRight, UserRound, Store, FileText, GitCompareArrows,
  LayoutDashboard, LockKeyhole, LoaderCircle, CircleDot, Timer, Layers3, PanelLeft,
  ArrowUp, ClipboardCheck, ReceiptText, BookOpen, BadgeCheck } from 'lucide-vue-next'
import Investigation from './Investigation.vue'
import Deliberation from './Deliberation.vue'
import DraftText from './DraftText.vue'
import {checkPrompt,writingSource,completeSearch,acceptSearch} from './guidance'
import type {Brief,PriorReview} from './api'
import Preview from './Preview.vue'
import FlowMark from './FlowMark.vue'
import Ruling from './Ruling.vue'
import { ApiError, login, request, money, seats, labels, audience, type Ticket, type Detail, type Report, type Board, type Outcome, type Usage } from './api'
import Experiment from './Experiment.vue'
import Materials from './Materials.vue'
import {useQueue,handler,stamp,remaining,priorityName,disputed,titleFor} from './queue'
import './materials.css'

const preview=ref<InstanceType<typeof Preview>>()
const data=ref<Detail>(), seat=ref('agent1')
const {queue,rows,filter,attention,search,now,limits,stale,counters,syncQueue,tickQueue,filterBy}=useQueue(seat)
const queueRules=ref<HTMLDialogElement>()
const busy=ref(false), error=ref(''), page=ref('evidence'), highlight=ref('')
const report=ref<Report>(), warning=ref(''), analyzing=ref(false)
const ticket=computed(()=>data.value?.ticket)
const searchBox=ref<HTMLInputElement>(), shortcuts=ref<HTMLDialogElement>()
const dark=ref(document.documentElement.dataset.theme!=='light')
const largeText=ref(false)
const transcript=ref(true)
try {
  largeText.value=localStorage.getItem('arbitraflow.largeText')==='true'
  transcript.value=localStorage.getItem('arbitraflow.transcript')!=='false'
} catch {/* Private storage is optional. */}
watch([largeText,transcript],()=>{
  try {
    localStorage.setItem('arbitraflow.largeText',String(largeText.value))
    localStorage.setItem('arbitraflow.transcript',String(transcript.value))
  } catch {/* Private storage is optional. */}
})
const currentRow=computed(()=>queue.value.find(t=>t.id===ticket.value?.id&&t.version===ticket.value.version))
const help=[['/','搜索工单'],['J','下一张工单'],['K','上一张工单'],['E','查看证据'],['F','全卷检索'],['A','输入查证重点'],['D','人工处理'],['T','切换明暗模式'],['?','查看快捷键']]
function toggleTheme(){
  dark.value=!dark.value
  const value=dark.value?'dark':'light'
  document.documentElement.dataset.theme=value
  try{localStorage.setItem('arbitraflow.theme',value)}catch{/* Private storage is optional. */}
}
function scrollToPart(selector:string){
  document.querySelector(selector)?.scrollIntoView({block:'start'})
}
async function evidence(){
  page.value='evidence'
  await nextTick()
  scrollToPart('.materials')
}
async function switchPage(target:'evidence'|'history'){
  const stuck=(document.querySelector('.materials')?.getBoundingClientRect().top??0)<(window.innerWidth<=960?0:60)
  page.value=target
  await nextTick()
  if(stuck)scrollToPart('.materials')
}
function shortcut(e:KeyboardEvent){
  if(e.isComposing||e.altKey||e.metaKey||e.ctrlKey||e.defaultPrevented||document.querySelector('dialog[open]'))return
  if((e.target as HTMLElement)?.closest('input,textarea,select,[contenteditable]'))return
  switch(e.key.toLowerCase()){
    case '?': shortcuts.value?.showModal();break
    case 't': toggleTheme();break
    case 'e': evidence();break
    case 'a': if(canAnalyze.value)selectPane('assistant',true);break
    case 'd': selectPane('ruling');break
    case 'f': searchMaterials();break
    case '/': searchBox.value?.focus();break
    case 'j':case 'k': {
      if(trial.value||busy.value||e.repeat)return
      const i=rows.value.findIndex(t=>t.id===ticket.value?.id)
      const row=rows.value[i<0?0:i+(e.key.toLowerCase()==='j'?1:-1)]
      if(row)open(row.id)
      break
    }
    default:return
  }
  e.preventDefault()
}
function openFirst(){
  if(!rows.value.length)return
  searchBox.value?.blur()
  open(rows.value[0].id)
}
const trial=computed(()=>ticket.value?.state.startsWith('TEST')??false)
const board=ref<Board>({completed:0,active:false,scores:[]})
const experiment=ref<InstanceType<typeof Experiment>>()
const ruling=ref<InstanceType<typeof Ruling>>()
const materials=ref<InstanceType<typeof Materials>>()
const pane=ref<'assistant'|'ruling'>('ruling')
const editing=computed(()=>trial.value||(ticket.value?.state==='REVIEW'&&ticket.value.owner===seat.value))
const selected=computed(()=>ruling.value?.refs??[])
const split=computed(()=>editing.value&&canAnalyze.value)
const reading=ref(false)
const brief=ref<Brief>(),reasoning=ref(false),briefError=ref('')
const searchHint=computed(()=>completeSearch(search.value,queue.value.flatMap(t=>[t.scenario,titleFor(t),t.id])))
const briefKey=computed(()=>{
  const t=ticket.value
  if(!t||trial.value)return ''
  const eligible=t.state==='REVIEW'&&seat.value===t.owner||
    t.state==='APPROVAL'&&seat.value.startsWith('senior')&&seat.value!==t.owner
  return eligible?[t.id,t.version,t.dossier,seat.value].join('/'):''
})
let briefGeneration=0
let lastSeen:PriorReview|undefined
watch([()=>ticket.value?.id,seat],()=>{lastSeen=undefined},{flush:'sync'})
async function prewrite(){
  const key=briefKey.value,n=++briefGeneration
  brief.value=undefined
  briefError.value=''
  reasoning.value=!!key
  if(!key)return
  try{
    const result=await request<Brief>(root(ticket.value!.id)+'/reasoning',{})
    if(n!==briefGeneration||key!==briefKey.value||result.dossier!==ticket.value?.dossier)return
    if(lastSeen&&lastSeen.dossier<result.dossier)result.previous=lastSeen
    lastSeen={dossier:result.dossier,state:result.comparison.state}
    brief.value=result
  }catch{
    if(n===briefGeneration)briefError.value='假设对照暂不可用，仍可人工处理。'
  }finally{if(n===briefGeneration)reasoning.value=false}
}
watch(briefKey,prewrite,{flush:'sync'})

async function selectPane(target:'assistant'|'ruling',write=false){
  if(target==='assistant'&&split.value)usage.viewed++
  pane.value=target
  await nextTick()
  if(split.value){
    document.querySelector('.inspector')?.scrollTo(0,0)
    if(window.innerWidth<=960)scrollToPart('.inspector')
  }else scrollToPart('.'+target)
  if(write)document.querySelector<HTMLTextAreaElement>('.askbox textarea')?.focus()
}
async function prepare(suggestion:string,target='MERCHANT'){
  await selectPane('ruling')
  ruling.value?.prepare(suggestion,target)
}
async function searchMaterials(){
  page.value='evidence'
  await nextTick()
  materials.value?.openSearch()
}
function overview(){
  if(window.innerWidth<=960)scrollToPart('.case')
  else document.querySelector('.case')?.scrollTo(0,0)
}
const focusText=ref('')
const canAnalyze=computed(()=>!trial.value||['TEST_B','TEST_C'].includes(ticket.value?.state??''))
const rulesOnly=computed(()=>ticket.value?.state==='TEST_B')
const flagged=computed(()=>!!report.value?.plan.alerts.length)
const shortReport=computed(()=>{
  const r=report.value
  if(brief.value)return '三种假设 · '+brief.value.comparison.guides[0].title
  if(analyzing.value)return '正在查证本单材料…'
  if(warning.value)return '查证暂不可用，可人工处理'
  if(ticket.value?.scenario.includes('03-'))return '综合研判 · 对照双方说法和证据缺口'
  if(!r)return '查看审理助手'
  if(r.plan.alerts.includes('UNLINKED'))return '补证归属待核，查看原文'
  if(flagged.value)return '有更正或冲突线索，查看原文'
  if(r.modelTopic&&r.modelTopic!==r.topic)return '模型与规则有分歧，请复查'
  return (r.plan.ranker==='rules'?'规则查证':'学习排序')+' · '+r.plan.groups.length+' 组相关记录'
})
const question=ref('')
const duration=ref(0)
const primaryId=ref('')
function stats(){
  run(async()=>{
    board.value=await request<Board>('/trials')
    experiment.value?.open()
  })
}
function startTrial(){
  run(async()=>{
    const test=await request<Detail>('/trials/next',{})
    duration.value=Math.max(0,Math.floor((Date.now()-test.ticket.createdAt)/1000))
    primaryId.value=ticket.value?.id??''
    experiment.value?.hide()
    show(test)
  })
}
function newUsage():Usage{
  return {activeMs:0,viewed:0,located:0,adopted:0,drafts:0,edited:0,failed:0}
}
let usage=newUsage(), trialStarted=0, originalDraft=''
const carry=ref<string[]>([])
function recordDraft(value:string){
  originalDraft=value
  usage.drafts++
}
function adopt(id:string){
  if(!selected.value.includes(id))usage.adopted++
  ruling.value?.cite(id)
}
function locate(id:string){
  usage.located++
  void focus(id)
}
const actors:Record<string,string>={...seats,demo:'样例',worker:'模拟执行',system:'系统','demo:BUYER':'买家','demo:MERCHANT':'商家'}
const time=(at:number)=>new Date(at).toLocaleTimeString('zh-CN',{hour12:false})
const root=(id:string)=>'/cases/'+id

// Measure time spent viewing one's own active review in this tab only.
const elapsed=ref<Record<string,number>>({}), used=ref(new Set<string>())
const watching=computed(()=>ticket.value?.state==='REVIEW'&&ticket.value.owner===seat.value?ticket.value.id:'')
let previous='', start=0, timer:number, polling=false
function measure() {
  const now=performance.now()
  if(trialStarted)usage.activeMs+=now-trialStarted
  trialStarted=trial.value&&!document.hidden?now:0
  if(previous)elapsed.value[previous]=(elapsed.value[previous]??0)+(now-start)
  previous=document.hidden?'':watching.value
  start=now
}
watch(watching,measure)
// Record only submissions made here. Never include chat text, case IDs, personnel or notes.
const samples=ref<string[][]>([])
const failures=new Set<string>()
function record(detail:Detail) {
  measure()
  const {ticket,decision,events}=detail
  if(!decision)return
  const count=(kind:string)=>String(events.filter(e=>e.kind===kind).length)
  samples.value.push([
    ticket.scenario,String(ticket.dossier),String(Math.round(elapsed.value[ticket.id]??0)),
    used.value.has(ticket.id)?'是':'否',failures.has(ticket.id)?'是':'否',
    count('REQUEST'),count('SEND_BACK'),decision.result,String(decision.amount),decision.evidence_refs
  ])
}
function download() {
  const columns=['样例','材料版本','本页累计在席毫秒','本单曾返回报告','助手曾失败','补证轮数','退回次数','本次提交','金额分','证据编号']
  const csv=[columns,...samples.value].map(row=>row.map(s=>'"'+s.replaceAll('"','""')+'"').join(',')).join('\r\n')
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}))
  link.download='review-session.csv'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
let generation=0
function show(detail:Detail) {
  const t=detail.ticket
  const review=(t.state==='REVIEW'&&t.owner===seat.value)||['TEST_B','TEST_C'].includes(t.state)
  if(ticket.value?.id!==t.id||t.owner!==ticket.value.owner||!['REVIEW','WAITING','TEST_A','TEST_B','TEST_C'].includes(t.state))carry.value=[]
  if(t.state.startsWith('TEST')&&(ticket.value?.id!==t.id||ticket.value.version!==t.version)){
    usage=newUsage()
    originalDraft=''
    trialStarted=document.hidden?0:performance.now()
  }else if(!t.state.startsWith('TEST'))trialStarted=0
  const auto=review&&(t.id!==ticket.value?.id||t.dossier!==ticket.value.dossier||ticket.value.state!==t.state)
  if(auto||!review)pane.value='ruling'
  if(ticket.value?.id!==detail.ticket.id||ticket.value.dossier!==detail.ticket.dossier){
    page.value='evidence'
    reading.value=false
    report.value=undefined
    warning.value=''
    analyzing.value=false
    generation++
    highlight.value=''
    question.value=''
    focusText.value=''
    nextTick(()=>{
      document.querySelector('.case')?.scrollTo(0,0)
      document.querySelector('.inspector')?.scrollTo(0,0)
    })
  }
  data.value=detail
  if(auto)void analyze('',true)
  if(!trial.value&&!currentRow.value&&queue.value.some(row=>row.id===t.id))void syncQueue()
}
async function run(work:()=>Promise<void>) {
  if(busy.value)return
  busy.value=true
  error.value=''
  try { await work() }
  catch(e){error.value=e instanceof ApiError?e.message:'连接失败，请刷新以核对最新进度'}
  finally { busy.value=false }
}
function refresh(as=seat.value) {
  run(async()=>{
    await login(as)
    seat.value=as
    if(trial.value){show(await request<Detail>('/trials/next',{}));return}
    await syncQueue(true)
    const id=queue.value.find(t=>t.id===ticket.value?.id)?.id??queue.value.find(t=>t.actionable)?.id??queue.value[0]?.id
    if(id)show(await request<Detail>(root(id)))
  })
}
function open(id:string) {
  if(id!==ticket.value?.id&&ruling.value?.hasDraft&&!window.confirm('工单还有未提交的内容，切换后将丢失。继续切换吗？'))return
  run(async()=>{
    show(await request<Detail>(root(id)))
    await nextTick()
    document.querySelector('.tickets .selected')?.scrollIntoView({block:'nearest',inline:'nearest'})
    if(window.innerWidth<=960)scrollToPart('.case')
  })
}
function replay(){
  const code=ticket.value!.scenario
  if(ruling.value?.hasDraft&&!window.confirm('还有未提交的内容，切换回放会丢失。继续吗？'))return
  experiment.value?.hide()
  run(async()=>{
    const detail=await request<Detail>('/demo/scenarios/'+code+'/runs',{})
    search.value=''
    filterBy('ALL')
    show(detail)
    await syncQueue()
    await nextTick()
    document.querySelector('.tickets .selected')?.scrollIntoView({block:'nearest',inline:'nearest'})
  })
}
let pending={input:'',key:''}
function submit(action:string,payload:Record<string,unknown>={}) {
  run(async()=>{
    const t=ticket.value!
    const path=root(t.id)+'/'+action
    const body={version:t.version,dossier:t.dossier,...payload}
    if(trial.value){
      measure()
      const edited=Number(action==='evidence-requests'&&!!originalDraft&&originalDraft!==payload.text)
      const outcome=await request<Outcome>('/trials/'+t.id+'/'+action,{request:body,
        usage:{...usage,activeMs:Math.round(usage.activeMs),edited}})
      if(outcome.next){
        carry.value=[...selected.value]
        show(outcome.next)
        await focus(outcome.next.rounds.at(-1)!.id)
        return
      }
      show(await request<Detail>(root(primaryId.value)))
      board.value=await request<Board>('/trials')
      experiment.value?.open()
      return
    }
    const input=JSON.stringify([seat.value,path,body])
    if(pending.input!==input)pending={input,key:crypto.randomUUID()}
    const detail=await request<Detail>(path,body,pending.key)
    if(action==='decisions')record(detail)
    if(action==='evidence-requests')carry.value=[...selected.value]
    show(detail)
    pending.input=''
    if(action==='replay'&&detail.rounds.length)await focus(detail.rounds.at(-1)!.id)
  })
}
async function analyze(query=question.value.trim(),prioritizeOnly=false) {
  if(!ticket.value||!canAnalyze.value||analyzing.value)return
  const n=++generation
  const id=ticket.value!.id
  analyzing.value=true
  warning.value=''
  try {
    const result=await request<Report>(root(id)+'/analyses',{focus:query,prioritizeOnly})
    if(n===generation && ticket.value?.dossier===result.dossier) {
      focusText.value=query
      report.value=result
      if(result.plan.modelFallback){usage.failed++;failures.add(id)}
      used.value.add(id)
    }
  } catch(e) {
    if(n===generation){
      failures.add(id)
      usage.failed++
      warning.value=e instanceof ApiError?e.message:'助手未连接，可继续人工审理'
    }
  } finally { if(n===generation)analyzing.value=false }
}
async function focus(id:string) {
  page.value='evidence'
  highlight.value=''
  await nextTick()
  highlight.value=id
  await nextTick()
  document.getElementById('ref-'+id)?.scrollIntoView({block:'center'})
}
async function tick() {
  measure()
  const t=ticket.value
  if(!trial.value&&!busy.value)tickQueue()
  if(trial.value&&t)duration.value=Math.max(0,Math.floor((Date.now()-t.createdAt)/1000))
  if(!t||busy.value||polling||!['QUEUED','APPROVAL','WAITING','ESCALATED','EXPIRED'].includes(t.state))return
  polling=true
  try {
    const detail=await request<Detail>(root(t.id))
    if(!busy.value&&t===ticket.value) show(detail)
  } catch { error.value='进度同步失败，请刷新工单' }
  finally { polling=false }
}
onMounted(()=>{
  refresh()
  window.addEventListener('keydown',shortcut)
  timer=window.setInterval(tick,1000)
  document.addEventListener('visibilitychange',measure)
})
onUnmounted(()=>{
  clearInterval(timer)
  window.removeEventListener('keydown',shortcut)
  document.removeEventListener('visibilitychange',measure)
})
</script>

<template>
<header>
  <span class="brand"><img src="/mark.svg" alt=""/>ArbitraFlow</span>
  <div class="workspace-tabs">
    <span :class="{here:!trial}"><LayoutDashboard :size="16"/>工单审理</span>
    <button class="trial-btn" v-if="!trial" @click="stats" :disabled="busy"><GitCompareArrows :size="17"/>对照评测</button>
    <span class="here" v-else><GitCompareArrows :size="17"/>对照评测</span>
    <button v-if="!trial" class="preview-btn" @click="preview?.open()" :disabled="busy||!data"><Search :size="16"/>新案试研</button>
  </div>
  <button v-if="reading&&ticket&&data" class="case-context" @click="overview" title="回到工单概况">
    <code v-if="!trial">{{ticket.scenario}}</code>
    <span>{{data.sample.price?'双十一价保':'合并退货'}}</span>
    <small>诉求</small><b>{{money(data.sample.requested)}}</b><ArrowUp :size="14"/>
  </button>
  <div class="utilities">
    <span class="demo"><i/>{{trial?'测评中 · 不执行':'本地回放 · 模拟结算'}}</span>
    <button v-if="samples.length&&!trial" class="export icon" @click="download" title="导出本页提交记录" aria-label="导出本页提交记录"><Download :size="17"/></button>
    <button class="refresh icon" :disabled="busy" @click="refresh()" title="刷新工单" aria-label="刷新工单"><RotateCw :size="16" :class="{spin:busy}"/></button>
    <button class="icon type-size" @click="largeText=!largeText" :aria-pressed="largeText" :title="largeText?'恢复标准字号':'放大正文字号'" aria-label="放大正文字号">Aa</button>
    <button class="icon" @click="toggleTheme" :title="dark?'切换浅色':'切换深色'" :aria-label="dark?'切换浅色':'切换深色'"><Sun v-if="dark" :size="18"/><Moon v-else :size="18"/></button>
    <label class="seat">
      <span class="avatar">{{seats[seat].split(' · ')[1][0]}}</span>
      <span class="seat-name">{{seats[seat].split(' · ')[1]}} <small>{{seats[seat].split(' · ')[0]}}</small></span>
      <ChevronDown :size="14"/>
      <select aria-label="演示席位" :value="seat" :disabled="busy||trial" @change="refresh(($event.target as HTMLSelectElement).value)">
        <option v-for="(name,id) in seats" :key="id" :value="id">{{name}}</option>
      </select>
    </label>
  </div>
</header>
<Experiment ref="experiment" :practice="trial?'':ticket?.scenario" @replay="replay" :data="board" :seat="seat" :busy="busy" @start="startTrial" @close="experiment?.hide()"/>
<dialog ref="queueRules" class="shortcut-sheet deadlines" aria-label="队列规则">
  <div class="line"><h2>队列规则</h2><button class="icon" aria-label="关闭队列规则" @click="queueRules?.close()"><X :size="17"/></button></div>
  <p>按处理截止时间从早到晚排列，同一时限按申请先后。超时计入紧急，等待补证、待回执及已结案依次排在人工任务后。</p>
  <div class="key-row"><b class="URGENT">紧急</b>已超时或剩余 ≤ {{limits.urgent}} 分钟</div>
  <div class="key-row"><b class="HIGH">优先</b>剩余 {{limits.urgent}} 分钟以上、{{limits.high}} 分钟以内</div>
  <div class="key-row"><b>常规</b>剩余超过 {{limits.high}} 分钟</div>
  <p>申请后 2 小时内作首轮处理，领取不重新计时。转交专员、待复核、重新授权各限 30 分钟。补证回复、补证超时、专员退回后各有 1 小时复审。</p>
  <p>等待对方补证单独计时 24 小时。“可处理”按当前席位的权限和归属筛选。以上为本地演示时限，超时仅提醒，不自动裁决。</p>
</dialog>
<dialog ref="shortcuts" class="shortcut-sheet" aria-label="键盘快捷键">
  <div class="line"><h2><Keyboard :size="19"/>键盘快捷键</h2><button class="icon" aria-label="关闭快捷键" @click="shortcuts?.close()"><X :size="18"/></button></div>
  <div class="key-row" v-for="[key,action] in help" :key="key">{{action}}<kbd>{{key}}</kbd></div>
</dialog>
<div v-if="error" class="error" role="alert">{{error}} <button @click="refresh()">重新加载</button></div>
<main :class="{'large-text':largeText}">
  <aside v-if="trial" class="trialInfo">
    <h2><GitCompareArrows :size="17"/>{{ticket?.state==='TEST_A'?'A 组 · 纯人工':ticket?.state==='TEST_B'?'B 组 · 规则查证':'C 组 · AI 辅助'}}</h2>
    <div class="trial-count">第 <b>{{board.completed%6+1}}</b> / 6 题</div>
    <div class="progress"><i v-for="n in 6" :key="n" :class="{done:n<=board.completed%6,currentStep:n===board.completed%6+1}"/></div>
    <p class="elapsed"><Timer :size="16"/>计时中　{{duration}} 秒</p>
    <p>请引用依据，完成处理或转交。补证即时回放，本题已问 {{data?.rounds.length}} / 3 轮。全程不执行结算。</p>
    <button @click="submit('skip')" :disabled="busy">跳过并排除本题</button>
  </aside>
  <aside v-else class="queue">
    <div class="queue-title"><h2>工单队列 <small>{{rows.length}}</small></h2>
      <button class="queue-rule" @click="queueRules?.showModal()"><Clock3 :size="14"/>时限规则</button>
    </div>
    <div class="search" role="search">
      <Search :size="15"/>
      <input ref="searchBox" v-model="search" @keydown.tab="acceptSearch($event,searchHint,v=>search=v)" aria-label="搜索工单" placeholder="搜索工单" title="按案型、编号、状态或经办人搜索" @keydown.esc="search='';searchBox?.blur()" @keydown.enter="!$event.isComposing&&openFirst()"/>
      <kbd v-if="searchHint" class="search-hint">Tab {{searchHint}}</kbd>
      <button v-if="search" aria-label="清空搜索" class="icon" @click="search='';searchBox?.focus()"><X :size="14"/></button><kbd v-else>/</kbd>
    </div>
    <nav aria-label="队列筛选">
      <button v-for="(label,f) in {ALL:'全部',MINE:'我的',P:'价保',R:'退货',DISPUTE:'争议'}" :key="f" :aria-pressed="filter===f" :class="{active:filter===f}" @click="filterBy(f)">{{label}}</button>
    </nav>
    <div class="triage" aria-label="按优先级或权限筛选">
      <button v-for="c in counters" :key="c.key" :class="c.key" :aria-pressed="attention===c.key"
        @click="attention=attention===c.key?'':c.key">{{c.label}} <b>{{c.count}}</b></button>
      <button class="compact-rule" aria-label="时限规则" @click="queueRules?.showModal()"><Clock3 :size="14"/></button>
    </div>
    <small v-if="stale" class="queue-warning" role="status">队列未同步，请刷新工单</small>
    <div class="tickets">
      <button v-for="t in rows" :key="t.id" :class="{selected:t.id===ticket?.id}" :aria-current="t.id===ticket?.id?'true':undefined" :disabled="busy" @click="open(t.id)">
        <span class="ticket-line">
          <strong>{{t.scenario.startsWith('P')?'双十一价保':'合并退货'}}<i v-if="disputed(t)">争议</i></strong>
          <small :class="'status '+t.state">{{labels[t.state]}}</small>
        </span>
        <span class="ticket-line task" :class="t.priority" :title="t.stage+(t.deadlineAt?' · '+stamp(t.deadlineAt)+' 截止':'')">
          <span v-if="t.deadlineAt"><b>{{priorityName(t)}}</b> {{remaining(t,now)}}</span>
          <span v-else>{{t.state==='QUEUED'?'等待回执':'处理完成'}}</span>
          <small>{{money(t.requested)}}</small>
        </span>
        <span class="ticket-line filed"><time :datetime="new Date(t.createdAt).toISOString()">申请 {{stamp(t.createdAt)}}</time><span>{{handler(t)}}</span></span>
        <span class="ticket-line meta"><code>{{t.scenario}}</code><small>#{{t.id.slice(0,6)}}</small><small v-if="t.deadlineAt">{{t.stage}}</small></span>
      </button>
      <p v-if="!rows.length" class="muted">{{busy?'加载中…':'当前没有匹配工单'}}</p>
    </div>
    <div class="queue-foot"><kbd>J</kbd><kbd>K</kbd> 切换工单 <button @click="shortcuts?.showModal()">快捷键 <kbd>?</kbd></button></div>
  </aside>
  <template v-if="data&&ticket">
    <section class="case" aria-label="工单详情" @scroll="reading=($event.target as HTMLElement).scrollTop>190">
      <div class="heading">
        <div class="line breadcrumb">
          <small><strong>{{trial?(data.sample.price?'价保':'合并退货'):ticket.scenario}}</strong><ChevronRight :size="13"/>#{{ticket.id.slice(0,6)}}<ChevronRight :size="13"/>材料 v{{ticket.dossier}}</small>
          <button v-if="currentRow&&!trial" class="case-deadline" :class="currentRow.priority" @click="queueRules?.showModal()">
            <Clock3 :size="14"/>{{currentRow.deadlineAt?priorityName(currentRow)+' · '+remaining(currentRow,now):currentRow.stage}}
          </button>
        </div>
        <div v-if="currentRow&&!trial" class="service-time">
          <span>申请于 {{new Date(currentRow.createdAt).getFullYear()}}-{{stamp(currentRow.createdAt)}}</span>
          <span v-if="currentRow.deadlineAt">{{currentRow.stage}} · {{stamp(currentRow.deadlineAt)}} 截止</span>
        </div>
        <div class="dossier">
          <div class="cover">
            <FlowMark :parcel="!data.sample.price"/>
            <h1>{{data.sample.title}}</h1>
            <div class="request"><span>本次诉求</span><strong><i>¥</i>{{Math.floor(data.sample.requested/100)}}<em>.{{money(data.sample.requested).split('.')[1]}}</em></strong></div>
          </div>
          <div class="figures">
            <div v-if="data.sample.price" class="ledger">
              <div><small>原单实付</small><b>{{money(data.items[0].paid)}}</b></div>
              <div><small>同款店铺价</small><b>{{money(data.sample.price.listing)}}</b></div>
              <div><small>平台优惠券</small><b>{{money(data.sample.price.coupon)}}</b></div>
              <div><small>累计已退</small><b>{{money(data.items[0].refunded)}}</b></div>
            </div>
            <table v-else>
              <thead><tr><th>商品 / 申请</th><th>实付</th><th>已退</th><th>本案范围</th></tr></thead>
              <tbody><tr v-for="line in data.items" :key="line.lineId">
                <td>{{line.item}}</td><td>{{money(line.paid)}}</td><td>{{money(line.refunded)}}</td>
                <td>{{line.lineId===data.sample.disputedLine?'本次争议':'只读'}}</td>
              </tr></tbody>
            </table>
            <p class="math" v-if="data.sample.price&&!trial&&ticket.state!=='REVIEW'">
              <span>第 {{data.sample.price.elapsedDays}} 天 / {{data.sample.price.validDays}} 天价保</span>
              <span>券后 {{money(data.sample.price.listing-data.sample.price.coupon)}}</span>
              <span>直降 {{money(data.items[0].paid-data.sample.price.listing)}}</span>
              <span>平台券需另核店铺承诺</span>
            </p>
          </div>
        </div>
      </div>
      <details v-if="data.checks.length&&(trial||ticket.state==='REVIEW')" class="baseline" :key="ticket.id" :open="trial">
        <summary><BadgeCheck :size="16"/>规则核对<span>{{data.checks[0]}}</span><ChevronDown :size="15"/></summary>
        <p v-for="c in data.checks.slice(1)" :key="c">{{c}}</p>
      </details>
      <article class="statements" aria-label="双方陈述">
        <p><strong><UserRound :size="15"/>买家</strong>{{data.sample.buyer}}</p>
        <p><strong><Store :size="15"/>商家</strong>{{data.sample.merchant}}</p>
      </article>
      <article class="materials">
        <nav aria-label="卷宗导航">
          <button :class="{active:page==='evidence'}" :aria-pressed="page==='evidence'" @click="switchPage('evidence')"><ListChecks :size="16"/>证据与规则<small class="count">{{data.sample.sources.length+data.rounds.length}}</small></button>
          <button :class="{active:page==='history'}" :aria-pressed="page==='history'" @click="switchPage('history')"><Clock3 :size="15"/>办理记录</button>
          <button class="find" title="全卷检索 (F)" aria-label="全卷检索" @click="searchMaterials"><Search :size="15"/><span>全卷检索</span><kbd>F</kbd></button>
          <button v-if="reading" class="top-link" @click="overview" title="回到工单概况" aria-label="回到工单概况"><ArrowUp :size="16"/></button>
        </nav>
        <Materials ref="materials" v-show="page==='evidence'" :key="ticket.id+ticket.dossier" :data="data" :highlight="highlight"
          :selected="selected" :editing="editing" :large-text="largeText" v-model:transcript="transcript"
          @cite="ruling?.cite($event)" @focus="focus"/>
        <template v-if="page==='history'">
          <section class="source measurement">本页在席 {{Math.floor((elapsed[ticket.id]??0)/1000)}} 秒 · 补证 {{data.events.filter(e=>e.kind==='REQUEST').length}} 轮 · {{used.has(ticket.id)?'本单曾返回报告':'本单未返回报告'}}</section>
          <ol class="history">
            <li v-for="(event,i) in data.events" :key="i">
              <div><b>{{actors[event.actor]??event.actor}}</b><small>{{audience[event.audience]}}</small><code>{{time(event.at)}}</code></div>
              <p>{{event.kind==='SEND_BACK'?'退回重审 · ':''}}{{event.kind==='RANK_NOTE'?'已提交证据排序反馈':event.body}}</p>
            </li>
          </ol>
        </template>
      </article>
    </section>

    <aside class="inspector" :class="{working:split}" aria-label="审理操作">
      <div class="pane-head" v-if="split">
        <nav aria-label="处理与查证">
          <button data-pane="ruling" :aria-pressed="pane==='ruling'" @click="selectPane('ruling')" title="人工处理 (D)">
            <ClipboardCheck :size="16"/>人工处理<small class="count" v-if="selected.length">{{selected.length}}</small>
          </button>
          <button data-pane="assistant" :aria-pressed="pane==='assistant'" @click="selectPane('assistant')" title="审理助手 (A)">
            <LoaderCircle v-if="analyzing" class="spin" :size="16"/><CircleDot v-else :size="16"/>{{rulesOnly?'规则查证':'审理助手'}}
          </button>
        </nav>
        <button v-if="pane==='ruling'" class="brief" type="button" @click="selectPane('assistant')">
          <i :class="{waiting:analyzing,errorDot:warning||flagged||report?.modelTopic&&report.modelTopic!==report.topic}"/>
          <span aria-live="polite">{{shortReport}}</span>
          <ChevronRight :size="14"/>
        </button>
      </div>
      <Ruling ref="ruling" :brief="brief" v-show="!split||pane==='ruling'" :key="[ticket.id,seat,ticket.version].join('/')" :data="data" :seat="seat" :busy="busy" :initial="carry" :report="canAnalyze?report:undefined"
        @submit="submit" @focus="focus" @draft="recordDraft"/>
      <article v-if="canAnalyze" v-show="!split||pane==='assistant'" class="assistant">
        <div class="line" v-if="!split">
          <h2>
            <svg width="22" height="22" viewBox="0 0 24 24" stroke="currentColor" fill="none" aria-hidden="true">
              <ellipse v-for="n in 6" :key="n" cx="12" cy="12" rx="4.75" ry="10" :transform="'rotate('+n*30+' 12 12)'"/>
            </svg>
            审理助手
          </h2>
          <small><LockKeyhole :size="12"/>只读</small>
        </div>
        <div class="askbox" :class="{scanning:analyzing}">
          <DraftText :suggestion="!trial&&editing?checkPrompt(data,brief):''" :source="writingSource(brief,true)" aria-label="查证重点" rows="2" maxlength="120" v-model="question" :disabled="analyzing"
            @keydown.enter.exact="!$event.isComposing&&($event.preventDefault(),!analyzing&&!busy&&analyze())"
            @keydown.esc="($event.target as HTMLTextAreaElement).blur()"
            :placeholder="data.sample.price?'例如，店铺承诺补平台券差价吗？':'例如，哪件商品有补扫记录？'"/>
          <div class="line"><small>{{report?(report.engine==='rules'?(report.plan.ranker==='rules'?'本地规则':'本地排序'):report.engine)+' · '+(report.elapsedMs<100?(report.elapsedMs||'＜1')+' ms':(report.elapsedMs/1000).toFixed(1)+' s'):'本单材料'}}<kbd v-if="!report">A</kbd></small>
            <button @click="analyze()" :disabled="analyzing||busy">{{analyzing?'查证中':question.trim()?'查找原文':rulesOnly?'规则查证':report?'Qwen 复查':'开始查证'}}<LoaderCircle v-if="analyzing" class="spin" :size="14"/><ArrowUpRight v-else :size="14"/></button>
          </div>
        </div>
        <p v-if="warning" class="warn">{{warning}} {{report?'下方保留上次结果。':''}}</p>
        <p v-if="report?.plan.modelFallback" class="warn">Qwen 暂不可用，以下为本地查证结果。</p>
        <p v-if="briefError&&editing&&!trial" class="warn">{{briefError}} <button type="button" @click="prewrite">重试</button></p>
        <details v-if="editing&&!trial" :open="!focusText">
          <summary v-show="focusText">对照三种假设和综合研判</summary>
          <Deliberation :brief="brief" :loading="reasoning" :key="ticket.id+'-'+ticket.version" :data="data"
            @prepare="prepare" @focus="locate"/>
        </details>
        <Investigation v-if="report" :brief="brief" :key="ticket.id+'-'+ticket.dossier" :report="report" :data="data" :focus-text="focusText" :current="!analyzing&&!warning"
          :editing="editing" :selected="selected"
          @prepare="prepare" @focus="locate" @cite="adopt"/>
      </article>
      <section v-if="!trial&&!report&&ticket.state!=='REVIEW'" class="pins">
        <h3>材料速览</h3>
        <button v-for="s in data.sample.sources.filter(s=>['ORD','PAID','POL'].includes(s.id))" :key="s.id" @click="focus(s.id)">
          <FileText v-if="s.id==='ORD'" :size="16"/><ReceiptText v-else-if="s.id==='PAID'" :size="16"/><BookOpen v-else :size="16"/>
          {{s.label.split(' · ')[0]}}<code>{{s.id}}</code><ArrowUpRight :size="14"/>
        </button>
      </section>
    </aside>
    <div class="mobile-dock">
      <button @click="scrollToPart(trial?'.trialInfo':'.queue')"><PanelLeft :size="17"/>{{trial?'进度':'队列'}}</button>
      <button @click="overview"><Layers3 :size="17"/>概况</button>
      <button @click="evidence"><ListChecks :size="17"/>证据</button>
      <button v-if="canAnalyze" @click="selectPane('assistant')"><CircleDot :size="17"/>查证</button>
      <button @click="selectPane('ruling')"><ArrowRight :size="17"/>处理<sup v-if="selected.length">{{selected.length}}</sup></button>
    </div>
  </template>
</main>
<Preview v-if="!trial" ref="preview"/>
</template>
