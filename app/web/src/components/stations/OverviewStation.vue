<template>
  <div>
    <section class="card">
      <div class="banner">
        <div>现在在：{{ ws.stepText.value }}</div>
        <div>系统：{{ ws.project.value?.status }}</div>
        <div>你现在只需要：{{ ws.userNeed.value }}</div>
        <div>下一步：{{ ws.nextText.value }}</div>
      </div>
      <p v-if="ws.error.value" class="muted">{{ ws.error.value }}</p>
      <p v-if="ws.payload.value.last_error" class="muted">{{ ws.payload.value.last_error }}</p>
      <p v-if="ws.fallbackNote.value" class="muted">{{ ws.fallbackNote.value }}</p>
      <ul v-if="ws.riskNotes.value.length" class="muted">
        <li v-for="(note, index) in ws.riskNotes.value" :key="index">{{ note }}</li>
      </ul>
      <div class="row">
        <button @click="ws.oneClick" :disabled="ws.busy.value">一键生成</button>
        <button class="secondary" @click="$emit('open', 'capabilities')">自定义组合</button>
      </div>
      <p class="muted">一键生成接到原来的自动调度。确认剧本、确认预览、确认成片仍要你点头。看图校对和防翻车不能关。</p>
    </section>
    <section class="card">
      <h2>当前确认</h2>
      <p>剧本：{{ ws.workspace.value?.confirm.script ? "已确认" : "未确认" }}</p>
      <p>预览：{{ ws.workspace.value?.confirm.preview ? "已确认" : "未确认" }}</p>
      <p>成片：{{ ws.workspace.value?.confirm.film ? "已确认" : "未确认" }}</p>
      <p>三维：头部 {{ ws.workspace.value?.confirm.head ? "已确认" : "未确认" }} · 全身 {{ ws.workspace.value?.confirm.body ? "已确认" : "未确认" }}</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { useWorkspace } from "../../workspace/context";

defineEmits<{ open: [station: string] }>();
const ws = useWorkspace();
</script>
