<template>
  <div class="canvas-node">
    <Handle type="target" :position="Position.Left" />
    <div class="canvas-node-title">{{ data.label || data.name || id }}</div>
    <div class="canvas-node-kind">{{ data.kindLabel || data.kind || "" }}</div>
    <Handle type="source" :position="Position.Right" />
  </div>
</template>

<script setup lang="ts">
import { Handle, Position } from "@vue-flow/core";

defineProps<{ id: string; data: Record<string, any> }>();
</script>
