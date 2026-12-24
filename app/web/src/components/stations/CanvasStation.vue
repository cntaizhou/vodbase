<template>
  <section class="card">
    <h2>画布</h2>
    <p class="muted">节点是能力或镜头，连线表示引用。保存后写入本作品画布文件，和分镜同源。</p>
    <div class="row">
      <button class="secondary" type="button" @click="addCapability">加上能力节点</button>
      <button class="secondary" type="button" @click="seed">按分镜铺开</button>
      <button type="button" @click="save" :disabled="busy">保存画布</button>
    </div>
    <p v-if="note" class="muted">{{ note }}</p>
    <div class="canvas-wrap">
      <VueFlow v-model:nodes="nodes" v-model:edges="edges" fit-view-on-init>
        <Background />
        <Controls />
      </VueFlow>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { VueFlow } from "@vue-flow/core";
import { Background } from "@vue-flow/background";
import { Controls } from "@vue-flow/controls";
import "@vue-flow/core/dist/style.css";
import "@vue-flow/core/dist/theme-default.css";
import "@vue-flow/controls/dist/style.css";
import { api } from "../../api/client";
import { useWorkspace } from "../../workspace/context";

type FlowNode = { id: string; position: { x: number; y: number }; data: Record<string, unknown>; [key: string]: unknown };
type FlowEdge = { id: string; source: string; target: string; [key: string]: unknown };

const ws = useWorkspace();
// Vue Flow 的节点/连线类型泛型很深，这里只按千幕自己用到的字段做宽松约束。
const nodes = ref<any[]>([]);
const edges = ref<any[]>([]);
const busy = ref(false);
const note = ref("");

function apply(data: { nodes?: FlowNode[]; edges?: FlowEdge[] }) {
  nodes.value = (data.nodes || []) as FlowNode[];
  edges.value = (data.edges || []) as FlowEdge[];
}

async function load() {
  const data = await api<{ nodes?: FlowNode[]; edges?: FlowEdge[] }>(`/api/projects/${ws.projectId.value}/canvas`);
  apply(data);
}

function addCapability() {
  const id = "node-" + Date.now();
  nodes.value = [
    ...nodes.value,
    {
      id,
      position: { x: 80 + nodes.value.length * 24, y: 80 + nodes.value.length * 24 },
      data: { label: "能力节点" },
    },
  ];
}

async function seed() {
  busy.value = true;
  try {
    apply(await api<{ nodes?: FlowNode[]; edges?: FlowEdge[] }>(`/api/projects/${ws.projectId.value}/canvas/seed`, { method: "POST" }));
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
    apply(
      await api<{ nodes?: FlowNode[]; edges?: FlowEdge[] }>(`/api/projects/${ws.projectId.value}/canvas`, {
        method: "POST",
        body: JSON.stringify({ nodes: nodes.value, edges: edges.value }),
      }),
    );
    note.value = "画布已保存。";
    await ws.loadWorkspace("canvas");
  } catch (err) {
    note.value = err instanceof Error ? err.message : "画布没有保存";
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
</script>
