<script setup lang="ts">
import {computed,ref,nextTick,onUnmounted} from 'vue'

const props=defineProps<{modelValue:string;suggestion?:string;source?:string}>()
const emit=defineEmits<{'update:modelValue':[value:string];accept:[value:string]}>()
const value=computed({get:()=>props.modelValue,set:v=>emit('update:modelValue',v)})
let blurTimer:number|undefined
function enter(){
  window.clearTimeout(blurTimer)
  focused.value=true
  hidden.value=false
}
function leave(){
  composing.value=false
  // Avoid moving the next control between pointer-down and click.
  blurTimer=window.setTimeout(()=>focused.value=false,180)
}
const area=ref<HTMLTextAreaElement>(),focused=ref(false),composing=ref(false),hidden=ref(false)
let undo:{before:string;after:string}|undefined
const completion=computed(()=>{
  const given=value.value, hint=props.suggestion?.trim()
  if(undo?.after===given||(props.source==='填写结构'&&given)||!hint||(given.length>5&&hint.endsWith(given))||hidden.value||!focused.value||composing.value||given.includes(hint))return ''
  const suffix=hint.startsWith(given)?hint.slice(given.length):(given.endsWith('\n')?'':'\n')+hint
  const max=area.value?.maxLength??-1
  return max>0&&given.length+suffix.length>max?'':suffix
})
// A late model response must not undo an explicit dismissal or reopen an accepted draft.
onUnmounted(()=>window.clearTimeout(blurTimer))
function accept(){
  const el=area.value
  if(!el||!completion.value||el.selectionStart!==value.value.length||el.selectionEnd!==value.value.length)return false
  const after=value.value+completion.value
  undo={before:value.value,after}
  value.value=after
  emit('accept',after)
  hidden.value=true
  nextTick(()=>{el.focus();el.setSelectionRange(after.length,after.length)})
  return true
}
function key(e:KeyboardEvent){
  if(e.isComposing||composing.value||e.keyCode===229)return
  if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&e.key.toLowerCase()==='z'&&undo&&value.value===undo.after){
    e.preventDefault()
    value.value=undo.before
    undo=undefined
    hidden.value=false
    return
  }
  if(e.altKey||e.shiftKey||e.ctrlKey||e.metaKey)return
  if(e.key==='Escape'&&completion.value){e.preventDefault();e.stopImmediatePropagation();hidden.value=true}
  if(e.key==='Tab'&&accept())e.preventDefault()
}
</script>
<template>
  <textarea ref="area" v-model="value" @focus="enter" @blur="leave"
    @compositionstart="composing=true" @compositionend="composing=false" @input="undo=undefined;hidden=false" @keydown="key" v-bind="$attrs"/>
  <span v-if="completion" class="draft-hint" role="button" tabindex="-1" aria-label="采纳补全"
    @mousedown.prevent @click.prevent="accept">
    <span><kbd>Tab</kbd> {{source||'草稿'}} · Esc 忽略</span>{{completion}}
  </span>
</template>
<style scoped>
.draft-hint { display:block; padding:8px 10px; font-size:12px; font-weight:400; line-height:1.6; color:var(--body); background:var(--soft); border-radius:8px; cursor:pointer; margin-top:4px; white-space:pre-wrap; overflow-wrap:anywhere }
.draft-hint>span { display:block; color:var(--accent); font-weight:550; margin-bottom:3px }
.draft-hint kbd { padding-inline:4px; color:var(--accent) }
</style>
