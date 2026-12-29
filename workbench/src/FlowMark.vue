<script setup lang="ts">
// Cross sections of two folded ribbons. Only the transform animates.
defineProps<{parcel:boolean}>()
function ribbon(t:number, parcel:boolean){
  const bend=Math.sin(t*Math.PI)
  return parcel
    ? ['M -10',114+50*t,'C 66',122-52*t,'119',22+143*t,'220',98+15*t,
        'S',324+76*t,190-246*t,410+32*t,101-42*t,'S 535',30+118*t,'602',13+88*t].join(' ')
    : ['M -6',120+49*t,'C 110',141-110*t,102+85*t,19+159*t,221+52*t,113-32*t,
       'C',309+48*t,186-156*t+30*bend,340+104*t,-37+183*t-32*bend,440+35*t,46+50*t,
       'S 553',87-127*t,'594',139-158*t].join(' ')
}
const paths=[false,true].map(parcel=>Array.from({length:55},(_,i)=>ribbon(i/54,parcel)))
</script>
<template>
  <svg class="current" viewBox="0 0 556 180" preserveAspectRatio="none" fill="none" aria-hidden="true">
    <defs>
      <linearGradient id="thread">
        <stop stop-color="#ff5333" stop-opacity="0"/>
        <stop offset=".25" stop-color="#ff5129" stop-opacity=".55"/>
        <stop offset=".6" stop-color="#ff743b"/>
        <stop offset=".74" stop-color="#ffb376"/>
        <stop offset=".89" stop-color="#ff5725"/>
        <stop offset="1" stop-color="#ff4b24" stop-opacity=".5"/>
      </linearGradient>
      <pattern id="dots" x="8" y="6" width="16" height="16" patternUnits="userSpaceOnUse">
        <circle cx="1" cy="1" r=".84" fill="currentColor" opacity=".26"/>
      </pattern>
    </defs>
    <rect width="556" height="180" fill="url(#dots)"/>
    <g stroke="currentColor" opacity=".5" stroke-width=".8">
      <path v-for="(point,i) in ['105 103','169 39','297 55','409 151','505 23']" :key="i" :transform="'translate('+point+')'" d="M-4 0H4M0-4V4"/>
    </g>
    <g class="ribbon" :key="String(parcel)" stroke="url(#thread)" stroke-width=".92" stroke-linecap="round">
      <path v-for="(line,i) in paths[parcel?1:0]" :key="i" :d="line" :opacity=".48+.48*Math.pow(Math.cos(i/54*Math.PI),2)"/>
    </g>
  </svg>
</template>
<style scoped>
.current { position:absolute; right:0; top:0; height:100%; width:63%; pointer-events:none; color:#cc9877; mask-image:linear-gradient(to right,transparent 1%,#000 35%); }
.ribbon { transform-origin:65% 50%; animation:unfold .72s cubic-bezier(.2,.75,.2,1); transition:transform 1.1s cubic-bezier(.2,.75,.2,1) }
.heading:hover .ribbon { transform:scale(1.035,1.09) translate(-5px,1px) }
@keyframes unfold { from{opacity:0;transform:translateX(18px) scaleY(.55)} }
@media(max-width:640px) { .current{width:64%; opacity:.75; mask-image:linear-gradient(to right,transparent 10%,#000 75%)} }
</style>
