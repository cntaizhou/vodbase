<template>
  <div>
    <section class="card">
      <h2>能力库</h2>
      <p class="muted">勾选本作品要用的技能、模板和预设。看图校对、防翻车纪律和确认点不能关闭。没勾选的环节由系统补齐。</p>
      <div class="banner">
        <div>当前模式：{{ ws.workspace.value?.combo.mode === "custom" ? "自定义组合" : "一键生成" }}<span v-if="ws.workspace.value?.combo.flow_name"> · 我的流程「{{ ws.workspace.value?.combo.flow_name }}」</span></div>
        <div v-if="selectedNames.length" class="muted">用户勾选：{{ selectedNames.join("、") }}</div>
        <div class="muted">系统补齐：{{ systemNames.length ? systemNames.join("、") : "无" }}（看图校对、防翻车纪律和指挥接口不能关）</div>
      </div>
      <div class="row" style="margin: 10px 0">
        <input v-model="query" placeholder="按名称或说明筛选能力" style="max-width: 280px" />
        <select v-model="filterStation" style="max-width: 200px">
          <option value="">全部环节</option>
          <option v-for="name in stationNames" :key="name" :value="name">{{ name }}</option>
        </select>
      </div>
      <div v-for="group in groups" :key="group.station" style="margin: 14px 0">
        <h3>{{ group.station }}</h3>
        <div v-for="item in group.items" :key="item.id" class="cue-row">
          <label class="row" style="margin: 0; align-items: flex-start">
            <input
              type="checkbox"
              style="width: auto; margin-top: 4px"
              :checked="enabled.includes(item.id) || item.locked"
              :disabled="item.locked || !item.closable"
              @change="toggle(item.id)"
            />
            <span>
              <strong>{{ item.name }}</strong>
              <span class="muted"> · {{ item.kind }} · {{ item.stage }} · {{ item.available ? "可用" : "不可用" }}</span>
              <div class="muted">{{ item.can }}</div>
              <div class="muted">限制：{{ item.limits }}</div>
              <div class="muted">来源：{{ item.source }} · 许可证：{{ item.license }}</div>
              <div class="muted">入口：{{ item.station }}{{ item.locked ? " · 不能关闭" : item.closable ? "" : " · 不能关闭" }}</div>
              <div v-if="!item.available" class="muted">不可用原因：{{ item.unavailable_reason || item.status }}。系统会改用：{{ item.fallback || "备用做法" }}</div>
              <div v-else-if="item.fallback" class="muted">备用做法：{{ item.fallback }}</div>
            </span>
          </label>
        </div>
      </div>
      <h3>预留路线</h3>
      <div v-for="item in reserved" :key="item.id" class="cue-row">
        <strong>{{ item.name }}</strong>
        <span class="muted"> · {{ item.status }} · 不可用</span>
        <div class="muted">{{ item.note }}</div>
        <div class="muted">系统会改用：{{ item.fallback || "现有能力替代" }}</div>
      </div>
      <label>流程名称</label>
      <input v-model="flowName" placeholder="例如：广告短片流程" />
      <div class="row" style="margin-top: 10px">
        <button @click="saveProjectCombo" :disabled="!ws.projectId.value">交给这部作品</button>
        <button class="secondary" @click="saveFlow">保存为我的流程</button>
      </div>
      <p v-if="note" class="muted">{{ note }}</p>
      <details>
        <summary>内部路由（默认收起）</summary>
        <div v-for="item in items" :key="'r-' + item.id" class="muted">{{ item.id }} · {{ item.entry }}</div>
      </details>
    </section>
    <section class="card">
      <h2>我的流程</h2>
      <p v-if="!flows.length" class="muted">还没有保存流程。</p>
      <div v-for="item in flows" :key="item.id" class="row" style="justify-content: space-between; margin: 6px 0">
        <span>{{ item.name }} <span class="muted">（{{ item.enabled.length }} 项能力）</span></span>
        <div class="row">
          <button class="secondary" @click="useFlow(item)">用到这部作品</button>
          <button class="secondary" @click="removeFlow(item.id)">删掉</button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api } from "../../api/client";
import { useWorkspace } from "../../workspace/context";

type CapItem = {
  id: string;
  name: string;
  kind: string;
  stage: string;
  can: string;
  limits: string;
  source: string;
  license: string;
  entry: string;
  station: string;
  status: string;
  available: boolean;
  unavailable_reason?: string;
  fallback?: string;
  locked: boolean;
  closable: boolean;
};

type ReservedItem = { id: string; name: string; status: string; note: string; fallback?: string };
type FlowItem = { id: string; name: string; enabled: string[] };

const ws = useWorkspace();
const items = ref<CapItem[]>([]);
const reserved = ref<ReservedItem[]>([]);
const locked = ref<string[]>([]);
const enabled = ref<string[]>([]);
const flows = ref<FlowItem[]>([]);
const flowName = ref("");
const note = ref("");
const query = ref("");
const filterStation = ref("");

const stationNames = computed(() => {
  const names: string[] = [];
  for (const item of items.value) {
    if (!names.includes(item.station)) names.push(item.station);
  }
  return names;
});
const groups = computed(() => {
  const q = query.value.trim().toLowerCase();
  const map = new Map<string, CapItem[]>();
  for (const item of items.value) {
    if (filterStation.value && item.station !== filterStation.value) continue;
    if (q && !`${item.name} ${item.can} ${item.id}`.toLowerCase().includes(q)) continue;
    const list = map.get(item.station) || [];
    list.push(item);
    map.set(item.station, list);
  }
  return Array.from(map.entries()).map(([station, list]) => ({ station, items: list }));
});
const nameById = computed(() => Object.fromEntries(items.value.map((item) => [item.id, item.name])));
const selectedNames = computed(() =>
  (ws.workspace.value?.combo.user_selected || []).map((id) => nameById.value[id] || id),
);
const systemNames = computed(() =>
  (ws.workspace.value?.combo.system_added || []).map((id) => nameById.value[id] || id),
);

function toggle(id: string) {
  if (locked.value.includes(id)) return;
  enabled.value = enabled.value.includes(id) ? enabled.value.filter((item) => item !== id) : [...enabled.value, id];
}

async function reload() {
  const data = await api<{
    items: CapItem[];
    reserved: ReservedItem[];
    locked: string[];
    flows: FlowItem[];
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

async function useFlow(item: FlowItem) {
  enabled.value = [...item.enabled];
  await ws.saveCombo(item.enabled, "custom", item.name);
  note.value = "已按我的流程交给这部作品。";
}

async function removeFlow(id: string) {
  await api(`/api/workspace/flows/${id}`, { method: "DELETE" });
  note.value = "已删掉这个流程。";
  await reload();
}

onMounted(() => {
  void reload();
});
</script>
