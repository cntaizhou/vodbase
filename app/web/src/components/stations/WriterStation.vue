<template>
  <div>
    <section class="card" v-if="ws.payload.value.plan">
      <h2>看策划</h2>
      <pre class="plain">{{ ws.payload.value.plan }}</pre>
    </section>
    <section class="card">
      <h2>确认剧本</h2>
      <button class="secondary" @click="ws.saveAsTemplate" :disabled="ws.busy.value">{{ t("project.saveTemplate") }}</button>
      <p v-if="!ws.payload.value.script_confirmed && ws.payload.value.script" class="muted">{{ ws.scriptConfirmHint.value }}</p>
      <textarea v-model="ws.script.value" rows="14" @input="ws.dirty.value = true"></textarea>
      <p v-if="ws.payload.value.spoken_seconds" class="muted">旁白和口播按真实配音对照：{{ ws.payload.value.spoken_seconds }} 秒。目标时长 {{ ws.payload.value.duration }} 秒。系统不编造语速。</p>
      <div class="row" style="margin-top: 10px">
        <button class="secondary" @click="ws.saveScript">保存修改</button>
        <button class="secondary" @click="ws.revert">退回上一版</button>
        <button @click="ws.confirmScript" :disabled="ws.payload.value.script_confirmed || !ws.script.value.trim() || ws.busy.value">确认剧本</button>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
</script>
