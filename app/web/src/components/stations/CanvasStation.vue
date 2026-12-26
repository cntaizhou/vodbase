<template>
  <section class="card">
    <h2>{{ t("canvas.title") }}</h2>
    <p class="muted">{{ t("canvas.lead") }}</p>
    <div class="row">
      <t-button theme="default" variant="outline" type="button" :disabled="busy" @click="seed">{{ t("canvas.seed") }}</t-button>
      <t-button theme="primary" variant="base" type="button" :disabled="busy" @click="save">{{ t("canvas.save") }}</t-button>
      <t-button theme="default" variant="outline" type="button" :disabled="busy" @click="syncClasses">{{ t("canvas.refresh") }}</t-button>
    </div>
    <div class="row" style="margin-top: 8px">
      <span class="muted">{{ t("canvas.addNode") }}</span>
      <t-button theme="default" variant="outline" v-for="item in nodeKinds" :key="item.id" type="button" @click="addNode(item)">{{ item.name }}</t-button>
    </div>
    <div class="row" style="margin-top: 10px">
      <t-input v-model="rerunText" :placeholder="t('canvas.rerunPh')" style="max-width: 420px" />
      <t-button theme="default" variant="outline" type="button" :disabled="busy" @click="selectAllShots">{{ t("canvas.selectAll") }}</t-button>
      <t-button theme="default" variant="outline" type="button" :disabled="busy" @click="rerunSelected">{{ t("canvas.rerunSelected", { n: picked.length }) }}</t-button>
    </div>
    <div class="row" style="margin-top: 10px">
      <t-input v-model="assistText" :placeholder="t('canvas.assistPh')" style="max-width: 420px" />
      <t-button theme="default" variant="outline" type="button" :disabled="busy || !assistText.trim()" @click="askAssist">{{ t("canvas.makeProposal") }}</t-button>
      <t-button theme="default" variant="outline" v-if="proposal" type="button" @click="proposal = null">{{ t("canvas.dropProposal") }}</t-button>
    </div>
    <div v-if="proposal" class="cue-row" style="margin-top: 8px">
      <strong>{{ t("canvas.proposal") }}</strong>
      <div class="muted">{{ proposal.summary }}</div>
      <div v-for="node in proposal.nodes" :key="'pn-' + String(node.id)" class="muted">{{ t("canvas.newNode") }}: {{ (node.data as any)?.label || node.id }}</div>
      <div v-for="edge in proposal.edges" :key="'pe-' + String(edge.id)" class="muted">{{ t("canvas.newEdge") }}: {{ edge.source }} → {{ edge.target }}</div>
      <div class="row" style="margin-top: 8px">
        <t-button theme="primary" variant="base" type="button" :disabled="busy" @click="applyProposal">{{ t("canvas.applyProposal") }}</t-button>
      </div>
    </div>
    <p v-if="highlightId" class="muted">{{ t("canvas.located", { id: highlightId }) }}</p>
    <p v-if="note" class="muted">{{ note }}</p>
    <div class="canvas-wrap">
      <VueFlow
        v-model:nodes="nodes"
        v-model:edges="edges"
        :node-types="nodeTypes"
        selection-key-code="Shift"
        :selection-mode="SelectionMode.Partial"
        fit-view-on-init
        @connect="onConnect"
        @node-click="onNodeClick"
        @selection-end="syncFromSelected"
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
import { SelectionMode, VueFlow } from "@vue-flow/core";
import { Background } from "@vue-flow/background";
import { Controls } from "@vue-flow/controls";
import "@vue-flow/core/dist/style.css";
import "@vue-flow/core/dist/theme-default.css";
import "@vue-flow/controls/dist/style.css";
import { api } from "../../api/client";
import { t } from "../../i18n";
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
const assistText = ref("");
const proposal = ref<{ summary: string; nodes: any[]; edges: any[] } | null>(null);
const nodeTypes: any = { qianmu: markRaw(CanvasNode) };
const nodeKinds = computed(() => [
  { id: "script", name: t("canvas.node.script") },
  { id: "character", name: t("canvas.node.character") },
  { id: "scene", name: t("canvas.node.scene") },
  { id: "prop", name: t("canvas.node.prop") },
  { id: "shot", name: t("canvas.node.shot") },
  { id: "preview", name: t("canvas.node.preview") },
  { id: "video", name: t("canvas.node.video") },
  { id: "voice", name: t("canvas.node.voice") },
  { id: "subtitle", name: t("canvas.node.subtitle") },
  { id: "style", name: t("canvas.node.style") },
  { id: "director", name: t("canvas.node.director") },
  { id: "export", name: t("canvas.node.export") },
]);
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
    note.value = t("canvas.seeded");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("canvas.seedFailed");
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
    note.value = t("canvas.saved");
    await ws.loadWorkspace("canvas");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("canvas.saveFailed");
  } finally {
    busy.value = false;
  }
}

async function rerunSelected() {
  const ids = picked.value.map((id) => id.replace(/^shot-/, "")).filter(Boolean);
  if (!ids.length) {
    note.value = t("canvas.pickFirst");
    return;
  }
  busy.value = true;
  note.value = "";
  try {
    const result = await ws.rerunCanvas(ids, rerunText.value);
    note.value =
      (result.done.length ? t("canvas.rerunDone", { ids: result.done.join("、") }) : "") +
      (result.errors.length ? t("canvas.rerunErrors", { errors: result.errors.join("；") }) : "");
    await load();
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("canvas.rerunFailed");
  } finally {
    busy.value = false;
  }
}

function selectAllShots() {
  picked.value = nodes.value.map((node) => String(node.id)).filter((id) => id.startsWith("shot-"));
  syncClasses();
}

function syncFromSelected() {
  const selected = nodes.value
    .filter((node: any) => node.selected && String(node.id).startsWith("shot-"))
    .map((node: any) => String(node.id));
  if (selected.length) picked.value = selected;
  syncClasses();
}

async function askAssist() {
  busy.value = true;
  note.value = "";
  try {
    proposal.value = await ws.canvasAssist(assistText.value);
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("canvas.proposalFailed");
  } finally {
    busy.value = false;
  }
}

async function applyProposal() {
  if (!proposal.value) return;
  busy.value = true;
  try {
    await ws.canvasAssistApply(proposal.value.nodes, proposal.value.edges);
    note.value = t("canvas.proposalApplied");
    proposal.value = null;
    await load();
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("canvas.proposalApplyFailed");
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
