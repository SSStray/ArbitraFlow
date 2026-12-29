<script setup lang="ts">
import {onMounted,ref} from 'vue'
import {ApiError,request} from './api'

type Pending={id:string;kind:string;first:string[];preferred:string[];canReview:boolean;queries:string[]}
type Example={query:string;preferred:string[];alternative:string[];ranker:string;dossier:number}
type Board={pending:Pending[];approved:number;rejected:number;legacy:number;examples:Example[];reviewedFiles:number}
const queries=ref<Record<string,string>>({})
const board=ref<Board>(),error=ref(''),busy=ref(false)
async function update(id?:string,approve?:boolean){
  busy.value=true
  error.value=''
  try{
    if(id)await request('/rank-feedback/'+id+'/review',{approve,query:queries.value[id]})
    board.value=await request<Board>('/rank-feedback')
    for(const row of board.value.pending)queries.value[row.id]??=row.queries[0]
  }catch(e){error.value=e instanceof ApiError?e.message:'无法加载复核记录'}
  finally{busy.value=false}
}
onMounted(()=>update())
async function download(mode:'train'|'pairs'|'evidence'='train'){
  busy.value=true
  error.value=''
  try{
    const jsonl=mode!=='train'
    const rows=mode==='evidence'?await request<unknown[]>('/rank-feedback/reviewed-evidence'):board.value!.examples
    const result=jsonl?rows.map(x=>JSON.stringify(x)).join('\n')+'\n'
      :JSON.stringify(await request('/rank-feedback/export'),null,2)
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([result],{type:jsonl?'application/x-ndjson':'application/json'}))
    a.download={pairs:'arbitraflow-query-pairs.jsonl',train:'arbitraflow-feedback.json',evidence:'arbitraflow-unlabeled.jsonl'}[mode]
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  }catch(e){error.value=e instanceof ApiError?e.message:'无法导出'}
  finally{busy.value=false}
}
</script>
<template>
  <article class="review-notes">
    <p>比较系统首组与客服标记的整组原文。只保留更适合优先阅读、对象明确的材料。复核不改变本单处理或当前模型。</p>
    <p role="alert" v-if="error" class="warn">{{error}}</p>
    <template v-if="board">
      <div class="line">
        <b>待复核 {{board.pending.length}}　·　已保留 {{board.approved}}　·　已排除 {{board.rejected}}</b>
        <button class="export-feedback" :disabled="busy||!board.approved" @click="download()">导出训练样本</button>
      </div>
      <p v-if="!board.pending.length" class="empty">暂无待复核反馈。经办人可在练习工单的审理助手中展开其他证据组，标记应优先阅读的原文。</p>
      <section v-for="(row,i) in board.pending" :key="row.id">
        <h2>{{row.kind==='PRICE'?'价保':'合并退货'}} · {{i+1}}</h2>
        <div class="compare">
          <div><small>系统首组</small><p v-for="(s,j) in row.first" :key="j">{{s}}</p></div>
          <div><small>客服标记</small><p v-for="(s,j) in row.preferred" :key="j">{{s}}</p></div>
        </div>
        <label v-if="row.canReview">核对问题
          <select v-model="queries[row.id]"><option v-for="q in row.queries" :key="q">{{q}}</option></select>
        </label>
        <div class="actions" v-if="row.canReview">
          <button :disabled="busy" @click="update(row.id,false)">排除</button>
          <button class="primary" :disabled="busy" @click="update(row.id,true)">保留为训练样本</button>
        </div>
        <p v-else>你提交了这条反馈，请由另一位专员复核。</p>
      </section>
      <p v-if="board.legacy">另有 {{board.legacy}} 条历史复核没有原文快照，已隔离，不进入训练集。</p>
      <section v-if="board.examples.length" class="archive">
        <div class="line"><b>已复核快照 · {{board.examples.length}} 组</b><button class="pairs" :disabled="busy" @click="download('pairs')">导出检索偏好 JSONL</button></div>
        <p>供后续检索训练使用。保留原排序、核对问题和复核选组，未采纳的首组仍可能有参考价值。</p>
        <details v-for="(sample,i) in board.examples" :key="i">
          <summary>{{sample.query}} · {{sample.ranker}} · 材料 v{{sample.dossier}}</summary>
          <div class="compare">
            <div><small>原首组</small><p v-for="(s,j) in sample.alternative" :key="j">{{s}}</p></div>
            <div><small>复核选组</small><p v-for="(s,j) in sample.preferred" :key="j">{{s}}</p></div>
          </div>
        </details>
      </section>
      <small>训练集仅包含合成聊天或仓内记录，重复标记会去重。离线训练须另外运行，结果需独立验证。</small>
      <section class="files">
        <div class="line"><b>业务复核留档 · {{board.reviewedFiles}} 次</b>
          <button :disabled="busy||!board.reviewedFiles" @click="download('evidence')">导出待标注材料</button>
        </div>
        <p>专员通过处理决定后，自动保存双方陈述与所引原文。导出时去重，排除处理结论和人工输入。仍需单独标注，不能直接当作检索偏好。</p>
      </section>
    </template>
  </article>
</template>
<style scoped>
.review-notes { margin-top:18px; font-size:13px }
p { color:var(--sub); margin:10px 0; line-height:1.7 }
.compare { display:grid; grid-template-columns:1fr 1fr; gap:14px; margin:12px 0 }
.compare>div { background:var(--layer); padding:12px; border-radius:8px }
.compare p { color:var(--body); font-size:14px; overflow-wrap:anywhere }
section { display:block; border-bottom:1px solid var(--line); margin-block:14px; padding-bottom:14px }
.actions { display:flex; justify-content:flex-end; gap:12px; margin-top:10px }
label { display:grid; gap:6px }
select { width:100% }
summary { cursor:pointer; padding-block:8px; line-height:1.5 }
.actions button { width:auto }
@media(max-width:600px){.compare{grid-template-columns:1fr}.line{flex-wrap:wrap; gap:10px}}
</style>
