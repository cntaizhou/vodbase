<template>
  <nav class="station-nav">
    <button
      v-for="item in TOOL_STATIONS"
      :key="item.id"
      type="button"
      class="station-link"
      :class="{ active: item.id === current }"
      @click="$emit('open', item.id)"
    >
      {{ stationLabel(item.id, item.name) }}
    </button>
  </nav>
</template>

<script setup lang="ts">
import { stationLabel, TOOL_STATIONS } from "../../workspace/stations";

defineProps<{ current: string }>();
defineEmits<{ open: [station: string] }>();
</script>
