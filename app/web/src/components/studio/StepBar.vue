<template>
  <div class="step-bar">
    <button
      v-for="item in steps"
      :key="item.id"
      class="step-item"
      :class="item.status"
      type="button"
      @click="$emit('open', item.station)"
    >
      <span class="step-dot"></span>
      <span>{{ item.name }}</span>
    </button>
  </div>
</template>

<script setup lang="ts">
defineProps<{ steps: { id: string; name: string; station: string; status: string }[] }>();
defineEmits<{ open: [station: string] }>();
</script>
