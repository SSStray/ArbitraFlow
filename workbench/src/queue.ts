import { computed, ref, type Ref } from 'vue'
import { labels, request, seats, type Ticket } from './api'

type Priority='URGENT'|'HIGH'|'NORMAL'|'WAITING'|'QUEUED'|'CLOSED'
type Entry={ticket:Ticket;stage:string;deadlineAt:number|null;priority:Priority;actionable:boolean;requested:number}
type Snapshot={now:number;urgentMinutes:number;priorityMinutes:number;entries:Entry[]}
export type Row=Ticket & Omit<Entry,'ticket'>
export const priorities:Record<Priority,string>={URGENT:'紧急',HIGH:'优先',NORMAL:'常规',WAITING:'补证',QUEUED:'待回执',CLOSED:'已结案'}
export const priorityName=(row:Row)=>priorities[row.priority]
export const titleFor=(t:Ticket)=>t.scenario.startsWith('P')?'运动鞋 · 双十一价保':'上衣与长裤 · 合并退货'
export const disputed=(t:Ticket)=>t.scenario.includes('03-')
export function handler(row:Row){
  if(['APPROVAL','EXPIRED'].includes(row.state))return '其他专员'
  if(row.state==='ESCALATED')return '专员接手'
  return row.owner?seats[row.owner]?.split(' · ')[1]:'未分配'
}
const pad=(n:number)=>String(n).padStart(2,'0')
export function stamp(ms:number){
  const d=new Date(ms)
  return pad(d.getMonth()+1)+'-'+pad(d.getDate())+' '+pad(d.getHours())+':'+pad(d.getMinutes())
}
export function remaining(row:Row,now:number){
  if(!row.deadlineAt)return row.stage
  const diff=row.deadlineAt-now
  if(diff<=0&&row.state==='WAITING')return '已到期 · 待转回'
  const minutes=Math.ceil(Math.abs(diff)/60000)
  const hours=Math.floor(minutes/60)
  const elapsed=hours>=24?Math.floor(hours/24)+'天'+(hours%24?hours%24+'时':''):
    hours?hours+'时'+(minutes%60?minutes%60+'分':''):minutes+'分'
  return diff===0?'已到时':(diff<0?'超时 ':'剩 ')+elapsed
}

export function useQueue(seat:Ref<string>){
  const queue=ref<Row[]>([]),filter=ref('ALL'),attention=ref(''),search=ref('')
  const now=ref(Date.now()),limits=ref({urgent:0,high:0}),stale=ref(false)
  const filtered=computed(()=>{
    const query=search.value.trim().toLowerCase()
    return queue.value.filter(t=>{
      const f=filter.value
      const matches=f==='ALL'||(f==='MINE'?t.owner===seat.value&&t.state!=='CLOSED':
        f==='DISPUTE'?disputed(t):t.scenario.startsWith(f))
      if(!matches||!query)return matches
      const text=[t.scenario,'#'+t.id,titleFor(t),labels[t.state],handler(t),t.owner&&seats[t.owner],
        disputed(t)?'争议版':'',priorityName(t),t.stage,stamp(t.createdAt),remaining(t,now.value)].join(' ')
      return text.toLowerCase().includes(query)
    })
  })
  const match=(t:Row,key:string)=>key==='READY'?t.actionable:t.priority===key
  const counters=computed(()=>Object.entries({URGENT:'紧急',HIGH:'优先',READY:'可处理'}).map(([key,label])=>({
    key,label,count:filtered.value.filter(t=>match(t,key)).length
  })))
  const rows=computed(()=>attention.value?filtered.value.filter(t=>match(t,attention.value)):filtered.value)
  let generation=0,refreshAt=0,offset=0
  async function syncQueue(required=false){
    const current=++generation
    refreshAt=Date.now()+15000
    try{
      const data=await request<Snapshot>('/queue')
      if(current!==generation)return
      limits.value={urgent:data.urgentMinutes,high:data.priorityMinutes}
      offset=data.now-Date.now()
      now.value=data.now
      queue.value=data.entries.map(({ticket,...meta})=>({...ticket,...meta}))
      stale.value=false
    }catch(e){
      if(current!==generation)return
      stale.value=true
      if(required)throw e
    }
  }
  function tickQueue(){
    if(document.hidden)return
    now.value=Date.now()+offset
    if(Date.now()>=refreshAt)void syncQueue()
  }
  function filterBy(value:string){
    filter.value=value
    attention.value=''
  }
  return {queue,rows,filter,attention,search,now,limits,stale,counters,syncQueue,tickQueue,filterBy}
}
