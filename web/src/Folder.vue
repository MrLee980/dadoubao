<script setup>
import { Send, FileSignature, Building2, ShieldCheck, Layers } from 'lucide-vue-next';
defineProps({ i: Number });
</script>
<template>
  <div class="folder" :class="'c' + i">
    <div></div>
    <i></i><b><component :is="[Send, FileSignature, Building2, ShieldCheck, Layers][i]" :size="19" /></b>
  </div>
</template>
