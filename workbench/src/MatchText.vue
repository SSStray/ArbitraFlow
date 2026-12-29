<script setup lang="ts">
import { computed } from 'vue'

const props=defineProps<{value:string;query:string}>()
// Treat both the query and the evidence as literal text.
const pieces=computed(()=>{
  const {value,query}=props
  if(!query)return [value]
  const lower=value.toLowerCase()
  const parts:string[]=[]
  let start=0,at=lower.indexOf(query)
  while(at>=0){
    parts.push(value.slice(start,at),value.slice(at,at+query.length))
    start=at+query.length
    at=lower.indexOf(query,start)
  }
  return [...parts,value.slice(start)]
})
</script>

<template>
  <template v-for="(piece,i) in pieces" :key="i"><mark v-if="i%2">{{piece}}</mark><template v-else>{{piece}}</template></template>
</template>
