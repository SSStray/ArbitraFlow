<script setup lang="ts">
import {computed} from 'vue'
import type {Comparison,PriorReview} from './api'

const props=defineProps<{plan:Comparison;rows?:string[];reviewed?:string;version?:number;previous?:PriorReview}>()
defineEmits<{focus:[id:string]}>()
const guide=computed(()=>props.plan.guides[0])
const states={
  BUYER_LEAD:'出现支持买家的线索，需核实反证',
  MERCHANT_LEAD:'出现支持商家的线索，需核实反证',
  GAP:'关键证据仍缺失',
  CONFLICT:'记录有更正或冲突',
  UNVERIFIED:'原文来源未核实'
}
const paths=computed(()=>{
  const p=props.plan,g=guide.value
  return [
    {title:'买家说法成立',expect:g.buyer,ids:p.buyer,against:p.merchant},
    {title:'商家说法成立',expect:g.merchant,ids:p.merchant,against:p.buyer},
    {title:'暂时无法区分',expect:g.open,ids:p.gaps,against:[]}
  ]
})
const live=computed(()=>!!props.rows)
</script>
<template>
  <section class="hypotheses">
    <div class="line"><b>三种假设</b><small>{{version?'材料 v'+version:'临时材料'}}</small></div>
    <p class="problem">{{guide.question}}</p>
    <div v-if="previous" class="change">
      v{{previous.dossier}} {{states[previous.state]}}<br>
      <b>→ v{{version}} {{previous.state===plan.state?'补证后线索方向未变':states[plan.state]}}</b>
    </div>
    <small>{{previous?'本轮查证':states[plan.state]}} · {{plan.via==='MODEL'?'Qwen 选题':'本地检索'}}</small>
    <div class="branch" v-for="(row,i) in paths" :key="row.title">
      <b><code>0{{i+1}}</code> {{row.title}}</b>
      <p>{{i===2?'仍缺判断依据的情形':'应能核实'}}　{{row.expect}}</p>
      <div class="links" v-if="row.ids.length">
        <small>{{i===2?'缺口线索':live?'文字相关':'先看'}}</small>
        <template v-for="id in row.ids" :key="id">
          <details v-if="rows"><summary>{{id}}</summary>{{rows[Number(id.slice(1))-1]}}</details>
          <button v-else type="button" class="jump" @click="$emit('focus',id)">{{id}} ↗</button>
        </template>
      </div>
      <div class="links" v-if="row.against.length&&!live"><small>找反证</small>
        <button v-for="id in row.against" :key="id" type="button" class="jump" @click="$emit('focus',id)">{{id}} ↗</button>
      </div>
    </div>
    <div v-if="reviewed" class="experience">
      <b>专员经验 · 相似材料曾被优先核对</b>
      <p>{{reviewed}}</p>
      <div class="links"><small>本案匹配</small>
        <button v-for="id in plan.promoted" :key="id" class="jump" type="button" @click="$emit('focus',id)">{{id}} ↗</button>
      </div>
    </div>
    <details class="guides">
      <summary>本地核查指引 · {{guide.title}}</summary>
      <p v-for="g in plan.guides" :key="g.id"><small>{{g.id}} · {{g.title}}</small><br>{{g.rule}}</p>
      <small>演示指引仅帮助选择问题，需以本案适用规则和原件为准。</small>
    </details>
  </section>
</template>
<style scoped>
.hypotheses { margin:12px 0; font-size:13px; line-height:1.55; overflow-wrap:anywhere }
.problem { margin:7px 0 3px; font-size:15px; font-weight:600 }
.branch { margin-top:10px; border-top:1px solid var(--line); padding-top:9px }
.branch code,.experience b { color:var(--accent); font-size:12px }
.branch p,.experience p { margin:4px 0; color:var(--body) }
.links { display:flex; gap:5px; flex-wrap:wrap; align-items:baseline; margin-top:4px }
.links .jump { font-size:11px; padding:3px 5px }
.links details[open] { flex-basis:100%; color:var(--body) }
.change { background:var(--soft); padding:7px 10px; border-radius:7px; margin:7px 0; color:var(--sub); font-size:12px }
.change b { color:var(--accent); font-weight:550 }
.experience { background:var(--soft); padding:10px; border-radius:7px; margin-top:10px }
.guides { margin-top:11px; color:var(--body) }
summary { color:var(--sub); cursor:pointer }
</style>
