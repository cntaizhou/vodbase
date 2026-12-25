<template>
  <main class="page">
    <FirstRunGuide v-if="showGuide" @done="onGuideDone" />
    <AgentChat @updated="onChatProject" />
    <section class="card">
      <div class="banner">{{ envText }}</div>
      <div v-if="noModels" class="banner row" style="justify-content: space-between; flex-wrap: wrap">
        <span>{{ t("guide.noModelBanner") }}</span>
        <button class="secondary" type="button" @click="showGuide = true">{{ t("guide.openGuide") }}</button>
      </div>
      <h1>{{ t("workbench.title") }}</h1>
      <p class="muted">{{ t("workbench.lead") }}</p>
      <div class="row" style="margin-bottom: 14px">
        <button @click="goMode('oneclick')">{{ t("overview.oneClick") }}</button>
        <button class="secondary" @click="goMode('custom')">{{ t("overview.customCombo") }}</button>
        <span class="muted">{{ t("wb.modeHint") }}</span>
      </div>
      <div class="grid six">
        <button v-for="item in types" :key="item.id" class="card" @click="go(item)">
          {{ kindName(item.id, item.name) }}
          <div class="muted">{{ item.children.map(childName).join("、") }}</div>
        </button>
      </div>
      <div class="row" style="margin-top: 14px">
        <button class="secondary" @click="goKind('promo')">{{ t("workbench.writer") }}</button>
        <button class="secondary" @click="goKind('promo')">{{ t("workbench.promo") }}</button>
        <button class="secondary" @click="goKind('graphic')">{{ t("workbench.graphic") }}</button>
        <button class="secondary" @click="goKind('social')">{{ t("workbench.social") }}</button>
        <button class="secondary" @click="router.push('/templates')">{{ t("workbench.templates") }}</button>
        <button class="secondary" @click="router.push('/assets-library')">{{ t("nav.assets") }}</button>
        <button class="secondary" @click="router.push('/usage')">{{ t("nav.usage") }}</button>
        <button class="secondary" @click="router.push('/cut')">{{ t("workbench.cut") }}</button>
        <button class="secondary" @click="router.push('/multilang')">{{ t("workbench.multilang") }}</button>
      </div>
    </section>

    <div class="grid two">
      <section class="card">
        <h2>{{ t("wb.waiting") }}</h2>
        <p class="muted">{{ t("wb.waitingHint") }}</p>
        <p v-if="!waitingProjects.length" class="muted">{{ t("wb.waitingEmpty") }}</p>
        <div v-for="item in waitingProjects" :key="'wait-' + item.id" class="row" style="justify-content: space-between; margin: 8px 0">
          <div>
            <strong>{{ item.name }}</strong>
            <div class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ t("wb.waitingFor", { name: item.waiting_for || "" }) }}</div>
          </div>
          <router-link class="btn" :to="continuePath(item)">{{ t("workbench.continue") }}</router-link>
        </div>
      </section>
      <section class="card">
        <h2>{{ t("wb.ongoing") }}</h2>
        <p class="muted">{{ t("wb.ongoingHint") }}</p>
        <p v-if="!ongoingProjects.length" class="muted">{{ t("wb.ongoingEmpty") }}</p>
        <div v-for="item in ongoingProjects.slice(0, 8)" :key="'do-' + item.id" class="row" style="justify-content: space-between; margin: 8px 0">
          <div>
            <strong>{{ item.name }}</strong>
            <div class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ deliveryLabel(item.delivery_status) }}</div>
          </div>
          <router-link class="btn secondary" :to="continuePath(item)">{{ t("workbench.continue") }}</router-link>
        </div>
      </section>
    </div>

    <section class="card">
      <h2>{{ t("wb.clients") }}</h2>
      <p class="muted">{{ t("wb.clientsHint") }}</p>
      <p v-if="!clientGroups.length" class="muted">{{ t("wb.clientsEmpty") }}</p>
      <div class="row">
        <button
          v-for="group in clientGroups"
          :key="'cli-' + group.client"
          type="button"
          :class="clientFilter === group.client ? '' : 'secondary'"
          @click="clientFilter = group.client"
        >
          {{ group.client }}（{{ group.count }}）
        </button>
        <button v-if="clientFilter" class="secondary" type="button" @click="clientFilter = ''">{{ t("wb.allClients") }}</button>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("workbench.mine") }}</h2>
      <div class="row" style="margin-bottom: 10px">
        <input v-model="search" :placeholder="t('wb.searchPh')" style="max-width: 240px" />
        <select v-model="kindFilter" style="max-width: 150px">
          <option value="">{{ t("workbench.filterAll") }}</option>
          <option v-for="item in types" :key="item.id" :value="item.id">{{ kindName(item.id, item.name) }}</option>
        </select>
        <select v-model="statusFilter" style="max-width: 160px">
          <option value="">{{ t("wb.allStatus") }}</option>
          <option v-for="item in statusOptions" :key="item" :value="item">{{ item }}</option>
        </select>
        <select v-model="deliveryFilter" style="max-width: 160px">
          <option value="">{{ t("wb.allDelivery") }}</option>
          <option value="制作中">{{ t("wb.delivery.making") }}</option>
          <option value="待客户确认">{{ t("wb.delivery.review") }}</option>
          <option value="已交付">{{ t("wb.delivery.delivered") }}</option>
        </select>
      </div>
      <p v-if="!visibleProjects.length" class="muted">{{ t("workbench.empty") }}</p>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th @click="toggleSort('name')" style="cursor: pointer">{{ t("wb.col.name") }}</th>
              <th>{{ t("wb.col.kind") }}</th>
              <th>{{ t("wb.col.status") }}</th>
              <th>{{ t("wb.col.delivery") }}</th>
              <th>{{ t("wb.col.client") }}</th>
              <th>{{ t("wb.col.deadline") }}</th>
              <th>{{ t("wb.col.updated") }}</th>
              <th>{{ t("wb.col.actions") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in table.getRowModel().rows" :key="row.original.id">
              <td>
                <strong>{{ row.original.name }}</strong>
                <div v-if="row.original.waiting_for" class="muted">{{ t("wb.waitingFor", { name: row.original.waiting_for }) }}</div>
              </td>
              <td>{{ kindName(row.original.kind || "", row.original.kind) }}<span v-if="row.original.subtype"> · {{ row.original.subtype }}</span></td>
              <td>{{ row.original.status }}</td>
              <td>{{ deliveryLabel(row.original.delivery_status) }}</td>
              <td>{{ row.original.client || t("wb.unfilled") }}</td>
              <td>{{ row.original.deadline || t("wb.unfilled") }}</td>
              <td>{{ row.original.updated_at }}</td>
              <td>
                <div class="row">
                  <router-link class="btn" :to="continuePath(row.original)">{{ t("workbench.continue") }}</router-link>
                  <button class="secondary" type="button" @click="archiveProject(row.original.id, true)">{{ t("wb.archive") }}</button>
                  <button class="secondary" type="button" @click="moveToTrash(row.original.id)">{{ t("wb.toTrash") }}</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("wb.flows") }}</h2>
      <p v-if="!flows.length" class="muted">{{ t("wb.flowsEmpty") }}</p>
      <div v-for="item in flows" :key="item.id" class="row" style="justify-content: space-between; margin: 8px 0">
        <div>
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ t("wb.flowMeta", { n: item.enabled.length }) }}</div>
        </div>
        <button class="secondary" type="button" @click="startFlow(item)">{{ t("wb.startFlow") }}</button>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("wb.archived") }}</h2>
      <p class="muted">{{ t("wb.archivedHint") }}</p>
      <p v-if="!archivedProjects.length" class="muted">{{ t("wb.archivedEmpty") }}</p>
      <div v-for="item in archivedProjects" :key="'arch-' + item.id" class="row" style="justify-content: space-between; margin: 8px 0">
        <div>
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ deliveryLabel(item.delivery_status) }} · {{ item.updated_at }}</div>
        </div>
        <div class="row">
          <router-link class="btn secondary" :to="continuePath(item)">{{ t("wb.view") }}</router-link>
          <button class="secondary" type="button" @click="archiveProject(item.id, false)">{{ t("wb.unarchive") }}</button>
        </div>
      </div>
    </section>

    <section class="card" id="trash">
      <h2>{{ t("wb.trash") }}</h2>
      <p class="muted">{{ t("wb.trashHint") }}</p>
      <p v-if="!trash.length" class="muted">{{ t("wb.trashEmpty") }}</p>
      <div v-for="item in trash" :key="'trash-' + item.id" class="row" style="justify-content: space-between; margin: 8px 0">
        <div>
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ t("wb.deletedAt", { time: item.deleted_at }) }}</div>
        </div>
        <div class="row">
          <button class="secondary" type="button" @click="restoreTrash(item.id)">{{ t("wb.restore") }}</button>
          <button class="secondary" type="button" @click="purgeTrash(item.id)">{{ t("wb.purge") }}</button>
        </div>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { createColumnHelper, getCoreRowModel, getSortedRowModel, useVueTable, type SortingState } from "@tanstack/vue-table";
import { api } from "../api/client";
import AgentChat from "../components/AgentChat.vue";
import FirstRunGuide from "../components/FirstRunGuide.vue";
import { childName, kindName, t } from "../i18n";

type TypeItem = { id: string; name: string; children: string[]; phase1: boolean };
type ProjectItem = {
  id: string;
  name: string;
  kind?: string;
  subtype?: string;
  status: string;
  step?: string;
  updated_at: string;
  archived?: boolean;
  delivery_status?: string;
  client?: string;
  deadline?: string;
  waiting_for?: string;
  continue_station?: string;
};
type FlowItem = { id: string; name: string; enabled: string[] };
type TrashItem = { id: string; name: string; kind?: string; status: string; deleted_at: string };

const router = useRouter();
const types = ref<TypeItem[]>([]);
const projects = ref<ProjectItem[]>([]);
const flows = ref<FlowItem[]>([]);
const trash = ref<TrashItem[]>([]);
const clientGroups = ref<{ client: string; count: number }[]>([]);
const envText = ref(t("workbench.envChecking"));
const showGuide = ref(false);
const noModels = ref(false);
const search = ref("");
const kindFilter = ref("");
const statusFilter = ref("");
const deliveryFilter = ref("");
const clientFilter = ref("");

const statusOptions = computed(() => Array.from(new Set(projects.value.map((item) => item.status).filter(Boolean))));
const activeProjects = computed(() => projects.value.filter((item) => !item.archived));
const waitingProjects = computed(() => activeProjects.value.filter((item) => item.waiting_for));
const ongoingProjects = computed(() => activeProjects.value.filter((item) => !item.waiting_for && item.delivery_status !== "已交付"));
const archivedProjects = computed(() => projects.value.filter((item) => item.archived));
const visibleProjects = computed(() => {
  const needle = search.value.trim().toLowerCase();
  return activeProjects.value.filter((item) => {
    if (kindFilter.value && item.kind !== kindFilter.value) return false;
    if (statusFilter.value && item.status !== statusFilter.value) return false;
    if (deliveryFilter.value && (item.delivery_status || "制作中") !== deliveryFilter.value) return false;
    if (clientFilter.value && (item.client || "未指定客户") !== clientFilter.value) return false;
    if (needle && !`${item.name} ${item.client || ""} ${item.subtype || ""}`.toLowerCase().includes(needle)) return false;
    return true;
  });
});

const sorting = ref<SortingState>([]);
const columnHelper = createColumnHelper<ProjectItem>();
const columns = [
  columnHelper.accessor("name", { header: () => t("wb.col.name") }),
  columnHelper.accessor("kind", { header: () => t("wb.col.kind") }),
  columnHelper.accessor("status", { header: () => t("wb.col.status") }),
  columnHelper.accessor("delivery_status", { header: () => t("wb.col.delivery") }),
  columnHelper.accessor("client", { header: () => t("wb.col.client") }),
  columnHelper.accessor("deadline", { header: () => t("wb.col.deadline") }),
  columnHelper.accessor("updated_at", { header: () => t("wb.col.updated") }),
];
const table = useVueTable({
  get data() {
    return visibleProjects.value;
  },
  columns,
  state: {
    get sorting() {
      return sorting.value;
    },
  },
  onSortingChange: (updater) => {
    sorting.value = typeof updater === "function" ? updater(sorting.value) : updater;
  },
  getCoreRowModel: getCoreRowModel(),
  getSortedRowModel: getSortedRowModel(),
});

function toggleSort(key: string) {
  const current = sorting.value[0];
  if (current && current.id === key) {
    sorting.value = current.desc ? [] : [{ id: key, desc: true }];
  } else {
    sorting.value = [{ id: key, desc: false }];
  }
}

function deliveryLabel(value?: string) {
  const map: Record<string, string> = { "制作中": "wb.delivery.making", "待客户确认": "wb.delivery.review", "已交付": "wb.delivery.delivered" };
  const key = map[value || "制作中"] || "wb.delivery.making";
  const label = t(key);
  return label === key ? value || "" : label;
}

function continuePath(item: ProjectItem) {
  const station = item.waiting_for && item.continue_station ? item.continue_station : "home";
  return `/project/${item.id}/studio/${station}`;
}

function go(item: TypeItem) {
  if (item.id === "audio") {
    router.push("/cut?kind=audio");
    return;
  }
  router.push({ path: "/create", query: { kind: item.id } });
}

function goKind(kind: string) {
  router.push({ path: "/create", query: { kind } });
}

function goMode(mode: string) {
  router.push({ path: "/create", query: { kind: "promo", mode } });
}

function startFlow(item: FlowItem) {
  router.push({ path: "/create", query: { kind: "promo", mode: "custom", flow: item.id } });
}

function onChatProject(id: string) {
  if (id) router.push(`/project/${id}/studio/home`);
}

async function loadProjects() {
  projects.value = await api<ProjectItem[]>("/api/projects");
}

async function loadClients() {
  try {
    const data = await api<{ groups: { client: string; count: number }[] }>("/api/clients");
    clientGroups.value = data.groups || [];
  } catch {
    clientGroups.value = [];
  }
}

async function loadTrash() {
  const data = await api<{ items: TrashItem[] }>("/api/trash");
  trash.value = data.items || [];
}

async function moveToTrash(id: string) {
  if (!window.confirm(t("wb.confirmTrash"))) return;
  try {
    await api(`/api/projects/${id}/trash`, { method: "POST" });
    await Promise.all([loadProjects(), loadTrash(), loadClients()]);
  } catch (err) {
    window.alert(err instanceof Error ? err.message : t("wb.trashFailed"));
  }
}

async function archiveProject(id: string, archived: boolean) {
  try {
    await api(`/api/projects/${id}/archive`, { method: "POST", body: JSON.stringify({ archived }) });
    await Promise.all([loadProjects(), loadClients()]);
  } catch (err) {
    window.alert(err instanceof Error ? err.message : t("wb.archiveFailed"));
  }
}

async function restoreTrash(id: string) {
  try {
    await api(`/api/trash/${id}/restore`, { method: "POST" });
    await Promise.all([loadProjects(), loadTrash(), loadClients()]);
  } catch (err) {
    window.alert(err instanceof Error ? err.message : t("wb.restoreFailed"));
  }
}

async function purgeTrash(id: string) {
  if (!window.confirm(t("wb.confirmPurge"))) return;
  try {
    await api(`/api/trash/${id}`, { method: "DELETE" });
    await loadTrash();
  } catch (err) {
    window.alert(err instanceof Error ? err.message : t("wb.purgeFailed"));
  }
}

onMounted(async () => {
  const typeData = await api<{ types: TypeItem[] }>("/api/types");
  types.value = typeData.types;
  await Promise.all([loadProjects(), loadTrash(), loadClients()]);
  const flowData = await api<{ items: FlowItem[] }>("/api/workspace/flows");
  flows.value = flowData.items || [];
  const env = await api<{ ready: boolean; node: string; python: string; ffmpeg: string; gpu: string }>("/api/env");
  envText.value = env.ready
    ? t("workbench.envReady", { gpu: env.gpu })
    : t("workbench.envWait", { node: env.node, python: env.python, ffmpeg: env.ffmpeg });
  try {
    const settings = await api<{ usable_models?: number; onboarding_done?: boolean }>("/api/settings");
    noModels.value = !(settings.usable_models || 0);
    if (noModels.value && !settings.onboarding_done) showGuide.value = true;
  } catch {
    /* 模型状态读不出来时不挡工作台 */
  }
});

function onGuideDone() {
  showGuide.value = false;
  noModels.value = false;
}
</script>
