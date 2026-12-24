<template>
  <section class="card">
    <h2>画布</h2>
    <p class="muted">节点是能力、资产或镜头，连线表示引用。保存后写入本作品画布文件，和分镜同源。</p>
    <div class="row">
      <button class="secondary" type="button" :disabled="busy" @click="seed">按分镜铺开</button>
      <button type="button" :disabled="busy" @click="save">保存画布</button>
      <button class="secondary" type="button" :disabled="busy" @click="syncClasses">刷新高亮</button>
    </div>
    <div class="row" style="margin-top: 8px">
      <span class="muted">加上节点：</span>
      <button v-for="item in nodeKinds" :key="item.id" class="secondary" type="button" @click="addNode(item)">{{ item.name }}</button>
    </div>
    <div class="row" style="margin-top: 10px">
      <input v-model="rerunText" placeholder="整组重跑时写要改的地方；不填就按当前提示词重跑" style="max-width: 420px" />
      <button class="secondary" type="button" :disabled="busy" @click="rerunSelected">重跑选中的镜头（{{ picked.length }}）</button>
    </div>
    <p v-if="highlightId" class="muted">已定位到 {{ highlightId }}。点镜头节点可以选中，选中的镜头可以整组重跑。</p>
    <p v-if="note" class="muted">{{ note }}</p>
    <div class="canvas-wrap">
      <VueFlow
        v-model:nodes="nodes"
        v-model:edges="edges"
        :node-types="nodeTypes"
        fit-view-on-init
        @connect="onConnect"
        @node-click="onNodeClick"
      >
        <Background />
        <Controls />
      </VueFlow>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, markRaw, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { VueFlow } from "@vue-flow/core";
import { Background } from "@vue-flow/background";
import { Controls } from "@vue-flow/controls";
import "@vue-flow/core/dist/style.css";
import "@vue-flow/core/dist/theme-default.css";
import "@vue-flow/controls/dist/style.css";
import { api } from "../../api/client";
import { useWorkspace } from "../../workspace/context";
import CanvasNode from "./CanvasNode.vue";

type FlowEdge = { id: string; source: string; target: string; [key: string]: any };

const ws = useWorkspace();
const route = useRoute();
// Vue Flow 的节点/连线类型泛型很深，这里只按千幕自己用到的字段做宽松约束。
const nodes = ref<any[]>([]);
const edges = ref<any[]>([]);
const busy = ref(false);
const note = ref("");
const rerunText = ref("");
const picked = ref<string[]>([]);
const nodeTypes: any = { qianmu: markRaw(CanvasNode) };
const nodeKinds = [
  { id: "script", name: "剧本节点" },
  { id: "character", name: "角色节点" },
  { id: "scene", name: "场景节点" },
  { id: "prop", name: "道具节点" },
  { id: "shot", name: "镜头节点" },
  { id: "voice", name: "配音节点" },
  { id: "subtitle", name: "字幕节点" },
];
const highlightId = computed(() => {
  const shot = String(route.query.shot || "").trim();
  return shot ? `shot-${shot}` : "";
});

function syncClasses() {
  const mark = highlightId.value;
  nodes.value = nodes.value.map((node) => {
    const classes = [];
    if (node.id === mark) classes.push("node-highlight");
    if (picked.value.includes(node.id)) classes.push("node-picked");
    return { ...node, class: classes.join(" ") };
  });
}

function apply(data: { nodes?: any[]; edges?: FlowEdge[] }) {
  nodes.value = (data.nodes || []).map((node) => ({
    ...node,
    type: "qianmu",
    class: "",
  }));
  edges.value = (data.edges || []) as FlowEdge[];
  picked.value = [];
  syncClasses();
}

async function load() {
  const data = await api<{ nodes?: any[]; edges?: FlowEdge[] }>(`/api/projects/${ws.projectId.value}/canvas`);
  apply(data);
}

function addNode(kind: { id: string; name: string }) {
  const id = `${kind.id}-${Date.now()}`;
  const index = nodes.value.length;
  nodes.value = [
    ...nodes.value,
    {
      id,
      type: "qianmu",
      position: { x: 80 + (index % 5) * 180, y: 320 + Math.floor(index / 5) * 90 },
      data: { label: kind.name, kind: kind.id, kindLabel: kind.name.replace("节点", "") },
    },
  ];
}

function onConnect(params: any) {
  if (!params?.source || !params?.target) return;
  edges.value = [
    ...edges.value,
    {
      id: `edge-${params.source}-${params.target}-${Date.now()}`,
      source: String(params.source),
      target: String(params.target),
    },
  ];
}

function onNodeClick(event: any) {
  const id = String(event?.node?.id || "");
  if (!id.startsWith("shot-")) return;
  picked.value = picked.value.includes(id) ? picked.value.filter((item) => item !== id) : [...picked.value, id];
  syncClasses();
}

async function seed() {
  busy.value = true;
  try {
    apply(await api<{ nodes?: any[]; edges?: FlowEdge[] }>(`/api/projects/${ws.projectId.value}/canvas/seed`, { method: "POST" }));
    note.value = "已按当前分镜铺开。";
  } catch (err) {
    note.value = err instanceof Error ? err.message : "画布没有铺开";
  } finally {
    busy.value = false;
  }
}

async function save() {
  busy.value = true;
  try {
    const saved = await api<{ nodes?: any[]; edges?: FlowEdge[] }>(`/api/projects/${ws.projectId.value}/canvas`, {
      method: "POST",
      body: JSON.stringify({ nodes: nodes.value, edges: edges.value }),
    });
    apply(saved);
    note.value = "画布已保存。";
    await ws.loadWorkspace("canvas");
  } catch (err) {
    note.value = err instanceof Error ? err.message : "画布没有保存";
  } finally {
    busy.value = false;
  }
}

async function rerunSelected() {
  const ids = picked.value.map((id) => id.replace(/^shot-/, "")).filter(Boolean);
  if (!ids.length) {
    note.value = "先在画布上点选要重跑的镜头节点。";
    return;
  }
  busy.value = true;
  note.value = "";
  try {
    const result = await ws.rerunCanvas(ids, rerunText.value);
    note.value =
      (result.done.length ? `已重跑：${result.done.join("、")}。` : "") +
      (result.errors.length ? ` 没完成：${result.errors.join("；")}` : "");
    await load();
  } catch (err) {
    note.value = err instanceof Error ? err.message : "选中的镜头没有重跑";
  } finally {
    busy.value = false;
  }
}

onMounted(() => {
  void load();
});
watch(
  () => ws.projectId.value,
  () => {
    void load();
  },
);
watch(highlightId, () => {
  syncClasses();
});
</script>
