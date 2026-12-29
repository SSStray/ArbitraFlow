export type Ticket = {
  id: string; scenario: string; state: string; version: number; dossier: number
  owner: string | null; senior: boolean; pendingTarget?: string; createdAt: number
}
export type Guide = {id:string;title:string;rule:string;question:string;buyer:string;merchant:string;open:string}
export type Comparison = {
  state:'BUYER_LEAD'|'MERCHANT_LEAD'|'GAP'|'CONFLICT'|'UNVERIFIED'
  via:'MODEL'|'RETRIEVAL'
  guides:Guide[]
  buyer:string[];merchant:string[];gaps:string[];history:string;promoted:string[]
}
export type PriorReview = {dossier:number;state:Comparison['state']}
export type Brief = {previous?:PriorReview;dossier:number;comparison:Comparison;reviewedQuestion:string;phrasing:Inquiry}
export type Inquiry = {
  comparison?:Comparison
  status:'PROPOSED'|'INSUFFICIENT'|'OFFLINE'|'BLOCKED'|'UNSUPPORTED'
  check:string;question:string;refs:string[]
}
export type Source = { id: string; label: string; body: string; type:string }
export type Reply = {id:string;target:string;question:string;reply:string;version:number}
export type Group = {refs:string[]; flags:string[]}
export type Plan = {modelFallback:boolean;route:{tool:string;via:string};ranker:string;changed:boolean;alerts:string[];groups:Group[]}
export type Report = { dossier: number; topic: string; citations: { id: string; body: string }[]
  plan:Plan; modelTopic:string|null; engine:string; steps:{tool:string;refs:string[]}[]; elapsedMs:number }
export type Usage = {activeMs:number;viewed:number;located:number;adopted:number;drafts:number;edited:number;failed:number}
export type Score = Usage & {round:number;participant:string;scenario:string;arm:string;elapsedMs:number;
  action:string;matched:boolean;keyEvidence:boolean;asked:boolean;engine:string;interrupted:boolean
  citedKeys:number;expectedKeys:number;citedCount:number;assistantMs:number
  firstMs:number;lastAction:string;finalMatched:boolean;requests:number;firstUseful:boolean
  redundant:number;ranker:string;resumed:boolean;reports:number;modelCalls:number;lookups:number;semanticHits:number;abstained:number}
export type Outcome = {score:Score|null;next:Detail|null}
export type Board = {completed:number;active:boolean;scores:Score[]}
export type Detail = {
  checks:string[]
  rounds:Reply[]
  cues:{field:string;state:string;source:string}[]
  ticket: Ticket
  sample: {
    tracking:string|null; title: string; buyer: string; merchant: string; disputedLine: string; requested: number
    price: { listing: number; coupon: number; elapsedDays: number; validDays: number } | null
    sources: Source[]
    lines: {id:string;item:string;paid:number;refunded:number}[]
  }
  items: { lineId: string; item: string; paid: number; refunded: number; reserved: number }[]
  events: { kind: string; body: string; audience: string; actor: string; at: number }[]
  decision: { reason: string; amount: number; result: string; reviewer: string; evidence_refs: string } | null
  settlements: { operation_id: string; status: string; receipt: string; attempts: number }[]
  limit: number
}
export const evidenceOf=(data:Detail):Source[]=>data.sample.sources.concat(data.rounds.map(r=>({
  id:r.id,label:audience[r.target]+'补证 · v'+r.version,type:'NOTE',body:r.question+' / '+r.reply
})))
export const money=(n:number)=>'¥'+(n/100).toFixed(2)
export const seats: Record<string,string> = { agent1:'客服 · 林晓', agent2:'客服 · 陈宁', agent3:'客服 · 顾遥', senior:'专员 · 徐泉', senior2:'专员 · 周安' }
export const labels: Record<string,string> = {
  OPEN:'待领取', REVIEW:'审理中', WAITING:'待补证', ESCALATED:'待专员接手',
  APPROVAL:'待复核', EXPIRED:'待重新授权', QUEUED:'待回执', CLOSED:'已结案'
}
export const audience: Record<string,string> = { BUYER:'买家', MERCHANT:'商家', INTERNAL:'内部' }
export class ApiError extends Error {
  constructor(public status: number, msg:string) { super(msg) }
}
let token=''
export async function request<T>(path:string, body?:unknown, key?:string):Promise<T> {
  const res=await fetch('/api/v2'+path,{
    method:body===undefined?'GET':'POST',
    headers:{'Content-Type':'application/json', Authorization:'Bearer '+token,...(key?{'Idempotency-Key':key}:{})},
    body:body===undefined?undefined:JSON.stringify(body)
  })
  const data=await res.json().catch(()=>null)
  if(!res.ok)throw new ApiError(res.status,data?.message??'请求未完成，请刷新后核对')
  return data as T
}
export async function login(seat:string) {
  token=(await request<{token:string}>('/demo/sessions',{seat})).token
}
