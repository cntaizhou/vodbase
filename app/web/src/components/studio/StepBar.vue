<template>
  <div class="step-bar">
    <button
      v-for="(item, index) in steps"
      :key="item.id"
      class="step-item"
      :class="item.status"
      type="button"
      :title="stepLabel(item)"
      @click="$emit('open', item.station)"
    >
      <span class="step-num">{{ item.status === "done" ? "✓" : index + 1 }}</span>
      <span>{{ stepLabel(item) }}</span>
    </button>
  </div>
</template>

<script setup lang="ts">
import { t } from "../../i18n";

defineProps<{ steps: { id: string; name: string; station: string; status: string }[] }>();
defineEmits<{ open: [station: string] }>();

function stepLabel(item: { id: string; name: string }) {
  const key = `step.${item.id}`;
  const value = t(key);
  return value === key ? item.name : value;
}
</script>
