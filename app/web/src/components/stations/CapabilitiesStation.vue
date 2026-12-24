<template>
  <div>
    <section class="card">
      <h2>能力库</h2>
      <p class="muted">勾选本作品要用的技能、模板和预设。看图校对、防翻车纪律和确认点不能关闭。没勾选的环节由系统补齐。</p>
      <div v-for="item in items" :key="item.id" class="row" style="margin: 6px 0">
        <label class="row">
          <input type="checkbox" :checked="enabled.includes(item.id) || locked.includes(item.id)" :disabled="locked.includes(item.id)" @change="toggle(item.id)" />
          <span>{{ item.name }} · {{ item.status }}</span>
        </label>
        <span class="muted">{{ item.can }}</span>
      </div>
      <div v-for="item in reserved" :key="item.id" class="muted">预留：{{ item.name }} · {{ item.note }}</div>
      <label>流程名称</label>
      <input v-model="flowName" placeholder="例如：广告短片流程" />
      <div class="row" style="margin-top: 10px">
        <button @click="saveProjectCombo" :disabled="!ws.projectId.value">交给这部作品</button>
        <button class="secondary" @click="saveFlow">保存为我的流程</button>
      </div>
      <p v-if="note" class="muted">{{ note }}</p>
      <details>
        <summary>内部路由（默认收起）</summary>
        <div v-for="item in items" :key="'r-' + item.id" class="muted">{{ item.id }}</div>
      </details>
    </section>
    <section class="card">
      <h2>我的流程</h2>
      <p v-if="!flows.length" class="muted">还没有保存流程。</p>
      <div v-for="item in flows" :key="item.id" class="row" style="justify-content: space-between">
        <span>{{ item.name }}</span>
        <button class="secondary" @click="useFlow(item)">用到这部作品</button>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../../api/client";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const items = ref<{ id: string; name: string; can: string; status: string }[]>([]);
const reserved = ref<{ id: string; name: string; note: string }[]>([]);
const locked = ref<string[]>([]);
const enabled = ref<string[]>([]);
const flows = ref<{ id: string; name: string; enabled: string[] }[]>([]);
const flowName = ref("");
const note = ref("");

function toggle(id: string) {
  if (locked.value.includes(id)) return;
  enabled.value = enabled.value.includes(id) ? enabled.value.filter((item) => item !== id) : [...enabled.value, id];
}

async function reload() {
  const data = await api<{
    items: { id: string; name: string; can: string; status: string }[];
    reserved: { id: string; name: string; note: string }[];
    locked: string[];
    flows: { id: string; name: string; enabled: string[] }[];
  }>("/api/workspace/capabilities");
  items.value = data.items || [];
  reserved.value = data.reserved || [];
  locked.value = data.locked || [];
  flows.value = data.flows || [];
  enabled.value = [...(ws.workspace.value?.combo?.enabled || locked.value)];
}

async function saveProjectCombo() {
  await ws.saveCombo(enabled.value, "custom", flowName.value);
  note.value = "组合已交给调度器。确认点和质检仍然开着。";
}

async function saveFlow() {
  await api("/api/workspace/flows", {
    method: "POST",
    body: JSON.stringify({ name: flowName.value || "未命名流程", enabled: enabled.value }),
  });
  note.value = "已保存为我的流程。";
  await reload();
}

async function useFlow(item: { id: string; name: string; enabled: string[] }) {
  enabled.value = [...item.enabled];
  await ws.saveCombo(item.enabled, "custom", item.name);
  note.value = "已按我的流程交给这部作品。";
}

onMounted(() => {
  void reload();
});
</script>
