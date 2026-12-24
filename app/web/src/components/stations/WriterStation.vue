<template>
  <div>
    <section class="card">
      <div class="row" style="margin-bottom: 10px">
        <button
          v-for="item in tabs"
          :key="item.id"
          type="button"
          :class="item.id === tab ? '' : 'secondary'"
          @click="tab = item.id"
        >
          {{ item.name }}
        </button>
      </div>

      <div v-if="tab === 'idea'">
        <h2>想法与小说</h2>
        <p class="muted">这里是立项时写下的想法和导入的小说。需要改写时，可以在陈景天对话里说「改成……」。</p>
        <label>想法</label>
        <pre class="plain">{{ ws.payload.value.idea || "还没有填写想法。" }}</pre>
        <label>小说或参考稿</label>
        <pre class="plain">{{ ws.payload.value.novel || "还没有导入小说。" }}</pre>
      </div>

      <div v-else-if="tab === 'structure'">
        <h2>结构</h2>
        <p class="muted">结构由编剧环节写出，确认剧本前可以回改。</p>
        <pre class="plain">{{ ws.payload.value.plan || "还没有写出结构。可以回到主工作台用陈景天或一键生成先写策划。" }}</pre>
      </div>

      <div v-else-if="tab === 'script'">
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
      </div>

      <div v-else>
        <h2>视觉设定</h2>
        <p class="muted">视觉设定和连戏锁在数字资产台与导演拍摄台维护。</p>
        <pre class="plain">{{ ws.payload.value.visual_bible || "还没有写出视觉设定。确认剧本并做出定妆后会出现在这里。" }}</pre>
        <div class="row" style="margin-top: 10px">
          <button class="secondary" type="button" @click="$emit('open', 'assets')">去数字资产台</button>
          <button class="secondary" type="button" @click="$emit('open', 'director')">去导演拍摄台</button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

defineEmits<{ open: [station: string] }>();

const ws = useWorkspace();
const tabs = [
  { id: "idea", name: "想法 / 小说" },
  { id: "structure", name: "结构" },
  { id: "script", name: "剧本" },
  { id: "visual", name: "视觉设定" },
];
const tab = ref("script");
</script>
