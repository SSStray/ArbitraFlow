<script setup lang="ts">
import type {Inquiry} from './api'
defineProps<{plan:Inquiry;rows?:string[]}>()
defineEmits<{focus:[id:string]}>()
const reason={
  OFFLINE:'本地模型暂不可用，未生成查证问题。',
  INSUFFICIENT:'材料不足。请分别写明双方的具体分歧，并至少提供一条相关原始记录。',
  BLOCKED:'材料中包含操作指令，已暂停生成。请仅保留与争议有关的事实和原话。',
  UNSUPPORTED:'模型输出未通过关联或完整性检查。请人工比对原始记录，补齐缺项后再试。'
}
</script>
<template>
  <section class="inquiry" role="status">
    <template v-if="plan.status==='PROPOSED'">
      <small>Qwen 生成 · 待人工核实</small>
      <h3>{{plan.question}}</h3>
      <p>建议核对{{plan.check}}。</p>
      <div class="links">
        <small>相关原文</small>
        <template v-for="id in plan.refs" :key="id">
          <p v-if="rows"><code>{{id}}</code> {{rows[Number(id.slice(1))-1]}}</p>
          <button v-else type="button" class="jump" @click="$emit('focus',id)">{{id}} ↗</button>
        </template>
      </div>
      <small>按文字关联原文。请核实记录是否存在、是否指向同一对象。</small>
    </template>
    <template v-else><b>暂不建议</b><p>{{reason[plan.status]}}</p></template>
  </section>
</template>
<style scoped>
.inquiry { border:1px solid var(--line); border-left:3px solid var(--accent); padding:11px 13px; border-radius:9px; margin:12px 0; font-size:13px; line-height:1.6; background:var(--layer); overflow-wrap:anywhere }
.inquiry h3 { font-size:15px; line-height:1.55; margin:4px 0 }
.inquiry p { margin:4px 0; color:var(--body) }
.inquiry small { color:var(--sub); font-size:12px; line-height:1.55 }
.links { padding:6px 0 }
.links small,.links code,.jump { margin-right:7px }
</style>
