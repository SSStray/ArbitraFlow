<script setup lang="ts">
import {computed,ref,watch,nextTick} from 'vue'
import {ChevronLeft, ChevronRight, MoreHorizontal, MapPin, BatteryFull, Wifi, Signal, ZoomIn, X, Store, UserRound, Search, ArrowLeft, ChevronUp, ChevronDown, List, MessageSquare} from 'lucide-vue-next'
import {type Detail, money, audience, evidenceOf} from './api'
import MatchText from './MatchText.vue'
import {completeSearch,acceptSearch} from './guidance'
const props=defineProps<{data:Detail;highlight:string;editing:boolean;selected:string[];largeText:boolean;transcript:boolean}>()
const emit=defineEmits<{cite:[id:string];focus:[id:string];'update:transcript':[enabled:boolean]}>()
const library=ref<HTMLElement>(), searchBox=ref<HTMLInputElement>()
function quote(id:string){
  const selected=props.selected.includes(id)
  const action=(selected?'移除引用 ':'引用 ')+id
  return {type:'button' as const,class:'quote',title:action,'aria-label':action,'aria-pressed':selected,
    onClick:()=>emit('cite',id)}
}
const price=computed(()=>!!props.data.sample.price)
const list=computed(()=>props.data.sample.sources)
const get=(id:string)=>list.value.find(s=>s.id===id)!
const messages=computed(()=>list.value.filter(s=>s.id.startsWith('M')))
const replies=computed(()=>props.data.rounds)
const shop=computed(()=>price.value?'逐岸运动专营店':'岸禾衣橱')
const warehouseReply=computed(()=>[...replies.value].reverse().find(r=>r.target==='MERCHANT'))
const warehouse=computed(()=>list.value.filter(s=>s.type==='INTAKE'&&s.id!=='SCAN'))
const search=ref('')
const query=computed(()=>search.value.trim().toLowerCase())
const searching=ref(false), cursor=ref(0)
const hint=computed(()=>props.data.ticket.state.startsWith('TEST')?'':completeSearch(search.value,
  [props.data.sample.disputedLine,props.data.sample.tracking??'',...list.value.flatMap(s=>[s.id,s.label])]))
const records=computed(()=>evidenceOf(props.data).filter(s=>[s.id,s.body,s.label].some(field=>field.toLowerCase().includes(query.value))))
const tabs=computed(()=>[
  ['chat','客服聊天'],['ORD','订单详情'],...(price.value?[['CART','结算截图']]:[['WEIGHT','物流底单'],['SCAN','仓库入库']]),
  ['PAID','退款流水'],['POL','适用规则'],...(replies.value.length?[['SUPPLEMENT','补证']]:[])
])
const active=ref(price.value?'chat':'SCAN')
const shortName:Record<string,string>={chat:'聊天',ORD:'订单',CART:'结算',WEIGHT:'物流',SCAN:'入库',PAID:'退款',POL:'规则',SUPPLEMENT:'补证'}
async function choose(id:string){
  const scrolled=(library.value?.getBoundingClientRect().top??0)<90
  active.value=id
  await nextTick()
  if(scrolled)library.value?.scrollIntoView({block:'start'})
}
// Keep a visible record in place when reflowing text or leaving a search.
function bookmark(){
  const section=library.value
  const bar=section?.querySelector('.index,.archive-search')
  if(!section||!bar||section.getBoundingClientRect().bottom<0||bar.getBoundingClientRect().top>130)return
  const edge=bar.getBoundingClientRect().bottom
  const item=Array.from(section.querySelectorAll<HTMLElement>('[id^="ref-"]'))
    .find(el=>el.getBoundingClientRect().bottom>edge+12)
  if(!item)return
  const {id}=item,top=item.getBoundingClientRect().top
  return ()=>{
    const row=document.getElementById(id)
    if(!row)return
    const amount=row.getBoundingClientRect().top-top
    const scroller=window.innerWidth<=960?window:library.value?.closest('.case')
    scroller?.scrollBy(0,amount)
  }
}
watch([()=>props.transcript,()=>props.largeText],async()=>{
  const restore=bookmark()
  await nextTick()
  restore?.()
})
let origin=active.value,restoreOrigin:ReturnType<typeof bookmark>
function showCursor(){
  library.value?.querySelector('.result.current')?.scrollIntoView({block:'nearest'})
}
async function openSearch(){
  if(!searching.value){
    origin=active.value
    restoreOrigin=bookmark()
    searching.value=true
  }
  active.value='ALL'
  await nextTick()
  library.value?.scrollIntoView({block:'start'})
  showCursor()
  searchBox.value?.focus({preventScroll:true})
  searchBox.value?.select()
}
async function closeSearch(){
  searching.value=false
  await choose(origin)
  restoreOrigin?.()
}
watch(search,async()=>{
  active.value='ALL'
  cursor.value=0
  await nextTick()
  library.value?.scrollIntoView({block:'start'})
})
function moveResult(step:number){
  const size=records.value.length
  if(!size)return
  cursor.value=(cursor.value+step+size)%size
  if(active.value==='ALL')nextTick(showCursor)
  else emit('focus',records.value[cursor.value].id)
}
function searchKey(e:KeyboardEvent){
  if(e.isComposing)return
  switch(e.key){
    case 'Escape':
      if(active.value!=='ALL')openSearch()
      else if(search.value)search.value=''
      else closeSearch()
      break
    case 'ArrowUp':moveResult(-1);break
    case 'ArrowDown':moveResult(1);break
    case 'Enter':
      if(records.value.length)emit('focus',records.value[cursor.value].id)
      break
    default:return
  }
  e.preventDefault()
}
defineExpose({openSearch})
watch(active,async()=>{
  await nextTick()
  const el=library.value?.querySelector<HTMLElement>('.index .on')
  const bar=el?.parentElement
  if(el&&bar)bar.scrollLeft=el.offsetLeft-(bar.clientWidth-el.offsetWidth)/2
})
const pic=ref<HTMLDialogElement>()
const shot=computed(()=>'/records/'+(price.value?'shoe':'clothes')+'-'+active.value+'.png')
const receipt=computed(()=>get(active.value))
watch(()=>props.highlight,async key=>{
  if(!key)return
  if(searching.value){
    const index=records.value.findIndex(s=>s.id===key)
    if(index>=0)cursor.value=index
    else searching.value=false
  }
  active.value=key.startsWith('SUPPLEMENT')?'SUPPLEMENT':key.startsWith('M')?'chat':key==='PARCEL'?'WEIGHT':get(key)?.type==='INTAKE'?'SCAN':key
  await nextTick()
  document.getElementById('ref-'+key)?.scrollIntoView({block:'center'})
},{immediate:true})
const orderId=computed(()=>price.value?'2411078236407781':'2411030627481653')
</script>

<template>
<div class="library" ref="library" :class="{archive:searching}">
  <div v-if="searching" class="archive-search" role="search" aria-label="全卷检索">
    <button v-if="active!=='ALL'" class="back-results" title="返回检索结果" aria-label="返回检索结果" @click="openSearch"><ArrowLeft :size="15"/><span>结果</span></button>
    <Search v-else :size="16"/>
    <input ref="searchBox" v-model="search" placeholder="搜索货号、包裹号或关键词" aria-label="搜索卷宗" @keydown="searchKey" @keydown.tab="acceptSearch($event,hint,v=>search=v)"/>
    <kbd v-if="hint" class="search-hint">Tab {{hint}}</kbd>
    <small role="status">{{records.length?cursor+1:0}} / {{records.length}}</small>
    <button class="icon" :disabled="records.length<2" aria-label="上一条结果" title="上一条结果 (↑)" @click="moveResult(-1)"><ChevronUp :size="16"/></button>
    <button class="icon" :disabled="records.length<2" aria-label="下一条结果" title="下一条结果 (↓)" @click="moveResult(1)"><ChevronDown :size="16"/></button>
    <button class="icon" title="退出检索" aria-label="退出检索" @click="closeSearch"><X :size="16"/></button>
  </div>
  <div v-else class="index" role="group" aria-label="证据分类">
    <button v-for="[id,title] in tabs" :key="id" :class="{on:active===id}" :aria-pressed="active===id" :aria-label="title" @click="choose(id)" :data-tab="id"><span>{{title}}</span><span class="short">{{shortName[id]}}</span></button>
  </div>
  <div v-if="active==='ALL'" class="results">
    <p v-if="!records.length" class="empty">没有匹配的材料，试试更短的关键词</p>
    <section v-for="(s,i) in records" :key="s.id" :id="'ref-'+s.id" class="source result" :class="{current:cursor===i}">
      <button v-if="editing" v-bind="quote(s.id)">{{s.id}}</button>
      <button class="source-link" :aria-current="cursor===i" @focus="cursor=i" @click="emit('focus',s.id)">
        <span class="result-label"><code v-if="!editing"><MatchText :value="s.id" :query="query"/></code>
          <span><MatchText :value="s.label" :query="query"/></span><ChevronRight :size="14"/>
        </span>
        <span class="result-body"><MatchText :value="s.body" :query="query"/></span>
      </button>
    </section>
  </div>
  <div v-else-if="active==='chat'" class="chat" :class="{transcript}">
    <div class="chathead">
      <Store :size="15"/><b>{{shop}}</b><small>11 月 {{price?'7':'9'}}{{data.ticket.scenario.includes('03-')?'、11':''}} 日 · {{messages.length}} 条</small>
      <div role="group" aria-label="聊天布局">
        <button :aria-pressed="!transcript" title="对话气泡" aria-label="对话气泡" @click="emit('update:transcript',false)"><MessageSquare :size="14"/><span>对话</span></button>
        <button :aria-pressed="transcript" title="逐条阅读" aria-label="逐条阅读" @click="emit('update:transcript',true)"><List :size="15"/><span>逐条</span></button>
      </div>
    </div>
    <div class="stream">
      <div v-for="m in messages" :id="'ref-'+m.id" :key="m.id" class="message" :class="{right:m.type==='BUYER',highlight:m.id===highlight}">
        <span v-if="!transcript" class="face"><UserRound v-if="m.type==='BUYER'" :size="15"/><Store v-else :size="15"/></span>
        <small class="sender">{{m.type==='BUYER'?(transcript?'买家':'阿**7'):(transcript?'客服':(price?'小周':'阿梨')+' · 店铺客服')}}</small>
        <time>{{m.label.includes('售后')?'11/11 · ':''}}{{m.label.split(' · ').at(-1)}}</time>
        <button v-if="editing" v-bind="quote(m.id)">{{m.id}}</button><code v-else>{{m.id}}</code>
        <p>{{m.body}}</p>
      </div>
    </div>
  </div>
  <div v-else-if="active==='ORD'||active==='CART'" class="photo" :id="'ref-'+active">
    <button class="zoom" @click="pic?.showModal()"><ZoomIn :size="15"/>查看截图</button>
    <div class="mobile">
      <div class="phonebar"><b>{{active==='CART'?'09:32':price?'20:18':'12:23'}}</b><Signal :size="14"/><Wifi :size="14"/><BatteryFull :size="18"/></div>
      <div class="phonehead"><ChevronLeft :size="20"/>{{active==='CART'?'确认订单':'订单详情'}}<MoreHorizontal :size="18"/></div>
      <div class="address"><MapPin :size="17"/><div><b>顾**　138 **** 0617</b><p>浙江省 杭州市 拱墅区　湖墅街道 ** 号</p></div></div>
      <div class="goods">
        <b>{{shop}}  <ChevronRight :size="12"/></b>
        <div class="product" v-for="item in data.sample.lines" :key="item.id">
          <span class="product-picture" :style="{backgroundPosition:price?'left':item.id==='SH-01'?'center':'right'}" aria-hidden="true"></span>
          <div>{{price?'轻量缓震跑步鞋 秋冬网面款':item.id==='SH-01'?'毛圈棉圆领卫衣 宽松版':'直筒休闲长裤 常规款'}}<br><small>{{price?'黑白 / 42':item.id==='SH-01'?'花灰 / M':'黑色 / M'}}</small></div>
          <div>{{money(active==='CART'?data.sample.price!.listing:item.paid)}}<br><small>× 1</small></div>
        </div>
        <p>商品金额<span>{{money(active==='CART'?data.sample.price!.listing:data.sample.lines.reduce((n,l)=>n+l.paid,0))}}</span></p>
        <p>运费<span>免运费</span></p>
        <p v-if="active==='CART'">平台通用券 <span class="coupon">−{{money(data.sample.price!.coupon)}}</span></p>
        <div class="total">{{active==='CART'?'合计':'实付款'}}　<b>{{money(active==='CART'?data.sample.price!.listing-data.sample.price!.coupon:data.sample.lines.reduce((n,l)=>n+l.paid,0))}}</b></div>
      </div>
      <div v-if="active==='ORD'" class="info">
        订单编号　{{orderId}}<br>付款时间　2024-{{price?'11-07 20:16:32':'11-03 12:21:09'}}<br>订单服务　七天无理由退货{{price?' · 7 天价保':''}}
      </div>
      <div v-else class="info">配送方式　普通快递<br>优惠明细　双十一平台券 · 满 300 减 40</div>
      <small class="water">自建样例 · {{active==='ORD'?'订单快照':'下单前预览，未支付'}}</small>
    </div>
    <div class="caption" :class="{highlight:highlight===active}"><button v-if="editing" v-bind="quote(active)">{{active}}</button><code v-else>{{active}}</code>　{{receipt.body}}</div>
    <dialog ref="pic"><button @click="pic?.close()" aria-label="关闭截图"><X :size="16"/></button><img :src="shot" alt="脱敏样例截图"></dialog>
  </div>
  <div v-else-if="active==='WEIGHT'" class="photo">
    <section class="waybill" id="ref-WEIGHT" :class="{highlight:highlight==='WEIGHT'}">
      <div><strong>青桐速运</strong>　寄件人存根 <span>11/09 16:48</span></div>
      <div class="bars"></div><center>QT 779 308 427 619</center>
      <div class="route">杭州拱墅　 →　 嘉兴海宁</div>
      <div><b>寄</b>　顾**　138 **** 0617<br>　　杭州市拱墅区湖墅街道 ** 号</div>
      <div><b>收</b>　岸禾退货仓　0573-**** 3162<br>　　海宁市许村镇 ** 园 3 幢 B 区</div>
      <div>品名　衣物 <span>包裹数　1</span><br>计费重　1.00 kg <span>实重　未录入</span><br>寄付　¥8.00 <span>揽件员　HZ-064</span></div>
      <small>演示联 · 条码无效 · 不可用于寄递</small>
    </section>
    <p class="caption" v-if="editing"><button v-bind="quote('WEIGHT')">WEIGHT</button> 引用底单</p>
    <p class="caption" id="ref-PARCEL" :class="{highlight:highlight==='PARCEL'}"><button v-if="editing" v-bind="quote('PARCEL')">PARCEL</button> {{get('PARCEL').body}}</p>
  </div>
  <div v-else-if="active==='SCAN'" class="wms">
    <div class="line"><b>退货入库查询</b><small>海宁退货仓 / 03 库区 / W-31</small></div>
    <dl class="shipment">
      <div><dt>运单</dt><dd>QT779308427619</dd></div>
      <div><dt>容器</dt><dd>RP-01</dd></div>
      <div><dt>批次</dt><dd>IN241111-07</dd></div>
    </dl>
    <div id="ref-SCAN" :class="{highlight:highlight==='SCAN'}">
    <div class="wtable">
      <table><thead><tr><th>11 月 11 日</th><th>动作</th><th>条码 / 数量</th><th>操作岗</th></tr></thead>
        <tbody>
          <tr><td>10:03:29</td><td>整包签收</td><td>RP-01 / 1 包</td><td>RC-08</td></tr>
          <tr><td>10:08:03</td><td>正品入库</td><td>SH-01 / 1 件</td><td>QC-31</td></tr>
        </tbody></table>
    </div>
    <button v-if="editing" v-bind="quote('SCAN')">SCAN</button><small v-else>SCAN</small>
    <small>　{{get('SCAN').body}}</small>
    </div>
    <section v-for="s in warehouse" :key="s.id" :id="'ref-'+s.id" :class="{highlight:highlight===s.id}">
      <b>{{s.label}}</b>　<button v-if="editing" v-bind="quote(s.id)">{{s.id}}</button><small v-else>{{s.id}}</small><p>{{s.body}}</p>
    </section>
    <section v-if="warehouseReply"><b>商家补证</b><p>{{warehouseReply.reply}}</p></section>
  </div>
  <div v-else-if="active==='SUPPLEMENT'" class="followups">
    <section v-for="r in replies.slice().reverse()" :key="r.id" :id="'ref-'+r.id" class="source" :class="{highlight:highlight===r.id}">
      <button v-if="editing" v-bind="quote(r.id)">{{r.id}}</button>
      <b>{{audience[r.target]}}补证 · v{{r.version}}</b> <small v-if="r.version===data.ticket.dossier">本轮新增</small>
      <p class="question">索取　{{r.question}}</p><p>回复　{{r.reply}}</p>
    </section>
  </div>
  <section v-else class="source" :class="{highlight:highlight===active}" :id="'ref-'+active">
    <button v-if="editing" v-bind="quote(active)">{{active}}</button><small v-else>{{active}}</small><b>{{receipt.label}}</b><p>{{receipt.body}}</p>
    <small v-if="active==='PAID'">关联原单 {{orderId}}　·　支付渠道　原支付账户</small>
  </section>
</div>
</template>
