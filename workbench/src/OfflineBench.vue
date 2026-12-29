<script setup lang="ts">
import { computed, ref } from 'vue'
import benchmark from '../../docs/experiments/v4/benchmark.json'
import selection from '../../docs/experiments/v4/selection.json'
import audit from '../../docs/experiments/v4/validation-summary.json'
import rawUrl from '../../docs/experiments/v4/observations.csv?url'

const links=audit.links
const extra=(links.C.totalMs-links.B.totalMs)/1000
const useful=links.C.exact-links.B.exact
const errors=audit.lookup.combined.wrong-audit.lookup.rules.wrong
const saved=ref<number|''>(''), correction=ref<number|''>('')
const estimate=computed(()=>{
  const gain=saved.value,cost=correction.value
  if(typeof gain!=='number'||typeof cost!=='number'||gain<0||cost<0)return ''
  const net=useful*gain-errors*cost-extra
  if(!Number.isFinite(net))return ''
  if(Math.abs(net)<.05)return '按输入假设，两组总用时基本相同。'
  return '按输入假设，'+links.C.n+' 次查询合计'+(net>0?'少用 ':'多用 ')+Math.abs(net).toFixed(1)+' 秒。'
})
const methods={rules:'业务规则',model:'仅 Qwen',combined:'规则 + Qwen'}
const total=(mode:'rules'|'priority',field:'total_reads'|'visible')=>
  Object.values(audit.dossiers).reduce((n,d)=>n+d[mode][field],0)
const scope=ref<keyof typeof benchmark.paired>('ALL')
const paired=computed(()=>benchmark.paired[scope.value])
const labels={input:'原始顺序',rules:'业务规则',learned:'学习排序',qwen:'Qwen 选首组'}
const rows=computed(()=>Object.entries(labels).map(([key,name])=>{
  const row=benchmark.summary[key as keyof typeof labels]
  return {key,name,...row.scores[scope.value],ms:row.p50_ms}
}))
const saving=computed(()=>100*(1-rows.value[2].reads/rows.value[1].reads))
const pct=(v:number)=>(v*100).toFixed(1)+'%'
</script>
<template>
  <article class="offline">
    <div class="line">
      <h2>找到目标证据要看几组</h2>
      <select v-model="scope" aria-label="离线案型"><option value="ALL">全部案型</option><option value="PRICE">价保</option><option value="RETURN">合并退货</option></select>
    </div>
    <p>每题 4 组同对象材料，顺序查看直到找全原文。{{paired.families}} 种目标措辞各扰动 {{benchmark.repeats}} 次，共 {{paired.families*benchmark.repeats}} 题。数据均为合成。</p>
    <div class="result">
      <div><small>相比业务规则，平均少看</small><strong>{{saving.toFixed(1)}}<i>%</i></strong></div>
      <div class="chart">
        <div v-for="r in rows" :key="r.key" :class="{winner:r.key==='learned'}">
          <span>{{r.name}}</span><div class="track"><i :style="{width:r.reads*25+'%'}"/></div><b>{{r.reads.toFixed(2)}}</b>
        </div>
      </div>
    </div>
    <p>按措辞配对，{{paired.wins}} 种改善、{{paired.ties}} 种持平、{{paired.losses}} 种退步。平均差 {{paired.mean_delta.toFixed(2)}} 组，95% 重采样区间 [{{paired.ci95.map(x=>x.toFixed(2)).join('，')}}]。</p>
    <div class="wtable accuracy"><table>
      <thead><tr><th>方法</th><th>首组命中</th><th>前三覆盖</th><th>错对象</th><th>排序 P50 · 全集</th></tr></thead>
      <tbody><tr v-for="r in rows" :key="r.key" :class="{winner:r.key==='learned'}"><td>{{r.name}}</td><td>{{pct(r.top1)}}</td><td>{{pct(r.top3)}}</td><td>{{pct(r.wrong)}}</td><td>{{r.ms.toPrecision(3)}} ms</td></tr></tbody>
    </table></div>
    <details class="mobile-times"><summary>算法耗时及错对象率</summary>
      <div v-for="r in rows" :key="r.key" class="line"><span>{{r.name}}</span><span>{{r.ms.toPrecision(3)}} ms · {{pct(r.wrong)}}</span></div>
      <small>耗时为全集 P50，错对象率按上方案型计算。</small>
    </details>
    <p>检索先生成相同候选，耗时只计后续排序。Qwen 只选第一组，其余沿用规则。阅读量是离线代理指标，无法推算真人节时。</p>
    <div class="audit">
      <b>换成 18 份完整卷宗</b>
      <p>按顺序读完关键材料，共 {{total('rules','total_reads')}} → {{total('priority','total_reads')}} 组。自动展开更正和交接记录后，目标组直接可见的工单为 {{total('rules','visible')}} → {{total('priority','visible')}} 单。</p>
    </div>
    <details class="link-study">
      <summary>查证原文 · 完整命中 {{links.B.exact}} → {{links.C.exact}} / {{links.C.positive}}</summary>
      <p>在浏览器复测同一批问题。要点齐指定原件才记为命中。缺少对应事实的 {{links.C.missing}} 句仍计入分母，其中 {{links.C.suggestedOnMissing}} 句两组都给了相关入口，需人工辨别。</p>
      <div class="wtable"><table>
        <thead><tr><th>方案</th><th>找齐</th><th>首条相关</th><th>等待 P50</th><th>等待 P90</th></tr></thead>
        <tbody><tr v-for="(r,k) in {B:links.B,C:links.C}" :key="k">
          <td>{{k==='B'?'规则':'AI 辅助'}}</td><td>{{r.exact}}</td><td>{{r.first}}</td><td>{{r.p50}} ms</td><td>{{r.p90}} ms</td>
        </tr></tbody>
      </table></div>
      <p>含 {{links.C.negative}} 个范围外问题，AI 组在 {{links.C.n}} 次查询中多等 {{extra.toFixed(2)}} 秒，多找齐 {{useful}} 次，多错指 {{errors}} 次。仅抵消等待，每次新增命中要省约 {{(extra/useful).toFixed(2)}} 秒。表内等待从点击计到结果呈现。</p>
      <div class="assumptions">
        <label>找齐一次可省多少秒<input aria-label="假设每次命中节约秒数" type="number" min="0" step="any" placeholder="待实测" v-model.number="saved"></label>
        <label>纠正一次错指花多少秒<input aria-label="假设每次纠正错指秒数" type="number" min="0" step="any" placeholder="待实测" v-model.number="correction"></label>
        <output aria-live="polite">{{estimate||'填写两项非负假设即可试算。'}} 不计其他差异，未测真人工时。</output>
      </div>
    </details>
    <details>
      <summary>问句原始实验 · 类别命中 {{audit.lookup.rules.correct}} → {{audit.lookup.combined.correct}} / {{audit.lookup.rules.n}}</summary>
      <p>60 个合成问句，另有 20 个范围外问题。只核对材料类别，未评估判断是否正确或实际节时。</p>
      <div class="wtable"><table>
        <thead><tr><th>方法</th><th>正确</th><th>错指</th><th>未定位</th><th>范围外误指</th></tr></thead>
        <tbody><tr v-for="(label,key) in methods" :key="key"><td>{{label}}</td>
          <td>{{audit.lookup[key].correct}}</td><td>{{audit.lookup[key].wrong}}</td><td>{{audit.lookup[key].abstain}}</td>
          <td>{{audit.lookup[key].false_routes}} / {{audit.lookup[key].negatives}}</td>
        </tr></tbody>
      </table></div>
      <p>相对规则，正确率增加 {{((audit.lookup.combined.correct-audit.lookup.rules.correct)/audit.lookup.rules.n*100).toFixed(0)}} 个百分点。按问句重采样的 95% 区间为 {{audit.correctGainCI.map(x=>(100*x).toFixed(1)).join(' 至 ')}} 个百分点。</p>
    </details>
    <details><summary>查看 RSI 选择记录 · {{benchmark.version}}</summary>
      <p>使用 {{selection.train}} 题训练，{{selection.selection}} 题选择。每轮用训练失败样本更新排序参数。候选不会自动上线。</p>
      <div v-for="r in selection.history" :key="r.round" class="stage">
        <b>第 {{r.round}} 轮</b>
        <span>错误 {{r.training_misses.PRICE+r.training_misses.RETURN}} 题 · {{r.candidates.length}} 个候选</span>
        <span>{{r.picked?'选择集降至 '+r.candidates.find(c=>c.scale===r.picked)?.result.ALL.reads.toFixed(3)+' 组':'未通过，保留父版本'}}</span>
      </div>
      <p>门槛要求总体少读、两案型均无退化，且不能串单或漏召回。上方终测使用另外编写的措辞。</p>
    </details>
    <div class="line"><small>排序实验 · {{benchmark.version}}</small><a :href="rawUrl" download="evidence-rank-v4.csv">下载逐题记录</a></div>
  </article>
</template>
<style scoped>
.offline { margin-top:20px; font-size:13px }
.mobile-times { display:none }
.mobile-times .line { margin:6px 0 }
.result { background:var(--layer); border:1px solid var(--line); border-radius:10px; padding:22px; display:grid; grid-template-columns:1fr 2fr; gap:24px; align-items:center }
strong { display:block; font-size:42px; font-weight:500; line-height:1.35; letter-spacing:-1px; color:var(--accent) }
strong i { font-size:22px; font-style:normal }
.chart>div { display:grid; grid-template-columns:96px 1fr 44px; align-items:center; gap:9px; padding-block:4px; font-size:13px }
.chart b { text-align:right; font:13px var(--mono) }
.track { height:8px; border-radius:2px; background:var(--raised) }
.track i { display:block; border-radius:2px; height:100%; background:var(--quiet) }
.winner .track i { background:var(--accent) }
.winner,.winner td,a { color:var(--accent) }
p { margin:14px 0; color:var(--sub); line-height:1.7 }
td,th { white-space:nowrap; padding:10px; text-align:right }
td:first-child,th:first-child { text-align:left }
.audit { padding:11px 14px; border-radius:9px; background:var(--layer); margin-bottom:16px }
.audit p { margin:4px 0 0 }
.assumptions { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; padding:14px; background:var(--layer); border-radius:9px }
.assumptions label { display:grid; gap:7px; color:var(--body) }
.assumptions input { width:100% }
.assumptions output { grid-column:1/-1; font-size:12px; color:var(--sub); line-height:1.6 }
.link-study summary { line-height:1.6 }
.link-study .wtable { overflow-x:auto }
details { margin:0; border-top:1px solid var(--line); padding:12px 0 }
details:last-of-type { margin-bottom:12px; border-bottom:1px solid var(--line) }
summary { cursor:pointer }
.stage { display:flex; gap:12px; flex-wrap:wrap; padding:6px 0 }
select { font-size:13px; padding:6px }
@media(max-width:620px){
  .assumptions { grid-template-columns:minmax(0,1fr) }
  .mobile-times { display:block }
  .accuracy :is(th,td):nth-child(n+4) { display:none }
  td,th { padding:10px 5px; font-size:12px }
  h2 { font-size:14px }
  .result { grid-template-columns:1fr; padding:12px; gap:8px }
  strong { font-size:32px }
}
</style>
