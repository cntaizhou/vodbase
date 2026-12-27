<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>{{ t("ops.title") }}</h1>
        <p class="muted">{{ t("ops.lead") }}</p>
      </div>
      <div class="row">
        <t-button theme="default" variant="outline" type="button" @click="load">{{ t("common.refresh") }}</t-button>
        <router-link class="btn secondary" to="/settings">{{ t("ops.backSettings") }}</router-link>
      </div>
    </div>
    <section class="card">
      <div class="toolbar">
        <t-select :placeholder="t('ops.allProjects')"  v-model="projectFilter" style="max-width: 240px" @change="reload">
          <t-option value="">{{ t("ops.allProjects") }}</t-option>
          <t-option v-for="item in projects" :key="item.id" :value="item.id">{{ item.name }}</t-option>
        </t-select>
        <t-input v-model="actionFilter" :placeholder="t('ops.actionPh')" style="max-width: 220px" @enter="reload" />
        <t-button theme="default" variant="outline" type="button" @click="reload">{{ t("ops.filter") }}</t-button>
        <t-button theme="default" variant="outline" type="button" @click="clearFilters">{{ t("ops.clear") }}</t-button>
      </div>
      <p v-if="error" class="muted">{{ error }}</p>
      <p class="muted">{{ t("ops.total", { n: total }) }}</p>
    </section>
    <section class="card">
      <p v-if="!items.length" class="muted">{{ t("ops.empty") }}</p>
      <t-table v-else row-key="id" :data="items" :columns="columns" size="small" table-layout="auto">
        <template #project="{ row }">
          <router-link v-if="row.project_id" :to="`/project/${row.project_id}/studio/home`">{{ projectName(row.project_id) }}</router-link>
          <span v-else class="muted">—</span>
        </template>
        <template #reason="{ row }"><span class="muted">{{ row.reason || "" }}</span></template>
        <template #target="{ row }"><span class="muted">{{ row.target || "" }}</span></template>
      </t-table>
      <div class="row" style="margin-top: 10px">
        <t-button theme="default" variant="outline" type="button" :disabled="offset <= 0" @click="prevPage">{{ t("ops.prev") }}</t-button>
        <span class="muted">{{ t("ops.page", { page: page, pages: pages }) }}</span>
        <t-button theme="default" variant="outline" type="button" :disabled="offset + limit>= total" @click="nextPage">{{ t("ops.next") }}</t-button>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import type { PrimaryTableCol } from "tdesign-vue-next";
import { api } from "../api/client";
import { t } from "../i18n";

type OpRow = {
  id: number;
  project_id: string;
  account: string;
  actor: string;
  source: string;
  action: string;
  reason: string;
  target: string;
  created_at: string;
};
type ProjectRow = { id: string; name: string };

const items = ref<OpRow[]>([]);
const projects = ref<ProjectRow[]>([]);
const total = ref(0);
const offset = ref(0);
const limit = 50;
const projectFilter = ref("");
const actionFilter = ref("");
const error = ref("");

const columns: PrimaryTableCol[] = [
  { colKey: "created_at", title: () => t("ops.time") },
  { colKey: "account", title: () => t("ops.account"), cell: (_h: any, { row }: any) => row.account || "local" },
  { colKey: "actor", title: () => t("ops.actor"), cell: (_h: any, { row }: any) => actorName(row.actor, row.source) },
  { colKey: "project", title: () => t("ops.project") },
  { colKey: "action", title: () => t("ops.action"), cell: (_h: any, { row }: any) => actionName(row.action) },
  { colKey: "reason", title: () => t("ops.reason") },
  { colKey: "target", title: () => t("ops.target") },
];
const page = computed(() => Math.floor(offset.value / limit) + 1);
const pages = computed(() => Math.max(1, Math.ceil(total.value / limit)));

function projectName(id: string) {
  return projects.value.find((item) => item.id === id)?.name || id;
}

function actorName(actor: string, source: string) {
  if (actor === "陈景天") return t("ops.actorAgent");
  if (actor === "用户") return t("ops.actorUser");
  return actor || source || "";
}

function actionName(action: string) {
  const key = `opAction.${action}`;
  const value = t(key);
  return value === key ? action : value;
}

async function load() {
  error.value = "";
  try {
    const query = new URLSearchParams();
    if (projectFilter.value) query.set("project_id", projectFilter.value);
    if (actionFilter.value.trim()) query.set("action", actionFilter.value.trim());
    query.set("limit", String(limit));
    query.set("offset", String(offset.value));
    const data = await api<{ items: OpRow[]; total: number }>("/api/ops?" + query.toString());
    items.value = data.items || [];
    total.value = data.total || 0;
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

function reload() {
  offset.value = 0;
  void load();
}

function clearFilters() {
  projectFilter.value = "";
  actionFilter.value = "";
  reload();
}

function prevPage() {
  offset.value = Math.max(0, offset.value - limit);
  void load();
}

function nextPage() {
  offset.value += limit;
  void load();
}

onMounted(async () => {
  try {
    projects.value = await api<ProjectRow[]>("/api/projects");
  } catch {
    projects.value = [];
  }
  await load();
});
</script>
