<script setup>
import { computed } from 'vue';
defineOptions({ inheritAttrs: false });
const props = defineProps({ name: String });
const ext = computed(() => (props.name.includes('.') ? props.name.split('.').at(-1).toLowerCase() : ''));
const def = computed(
  () =>
    ({
      pdf: ['PDF', '#ee5153'],
      docx: ['W', '#3577e8'],
      doc: ['W', '#3577e8'],
      xlsx: ['X', '#17a06f'],
      xls: ['X', '#17a06f'],
      csv: ['CSV', '#17a06f'],
      pptx: ['P', '#f2783c'],
      ppt: ['P', '#f2783c'],
      zip: ['ZIP', '#d99928'],
      jpg: ['JPG', '#9062e6'],
      jpeg: ['JPG', '#9062e6'],
      png: ['PNG', '#9062e6'],
    })[ext.value] || [ext.value.toUpperCase().slice(0, 3) || 'FILE', '#7489a7'],
);
</script>
<template>
  <span class="doc" :style="{ '--color': def[1] }"
    ><i :class="{ large: def[0].length === 1 }">{{ def[0] }}</i></span
  >
</template>
