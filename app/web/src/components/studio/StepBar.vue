<template>
  <t-steps class="step-bar" :current="currentIndex">
    <t-step-item
      v-for="(item, index) in steps"
      :key="item.id"
      :title="stepLabel(item)"
      :status="statusOf(item)"
      :class="{ 'step-clickable': item.station !== currentStation }"
      @click="openStep(index)"
    />
  </t-steps>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { t } from "../../i18n";

const props = defineProps<{
  steps: { id: string; name: string; station: string; status: string }[];
  currentStation?: string;
}>();
const emit = defineEmits<{ open: [station: string] }>();

const currentIndex = computed(() => {
  const index = props.steps.findIndex((item) => item.status === "current" || item.station === props.currentStation);
  return index >= 0 ? index : 0;
});

function statusOf(item: { status: string; station: string }) {
  if (item.status === "done" || item.status === "finish") return "finish";
  if (item.status === "current" || item.status === "process") return "process";
  if (item.station === props.currentStation) return "process";
  return "default";
}

function openStep(index: number) {
  const step = props.steps[index];
  if (step && step.station) emit("open", step.station);
}

function stepLabel(item: { id: string; name: string }) {
  const key = `step.${item.id}`;
  const value = t(key);
  return value === key ? item.name : value;
}
</script>

<style scoped>
.step-bar :deep(.t-steps-item) {
  cursor: pointer;
}
</style>
