<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>{{ t("usage.title") }}</h1>
        <p class="muted">{{ t("usage.note") }}</p>
      </div>
      <div class="row">
        <t-button theme="default" variant="outline" type="button" @click="load">{{ t("common.refresh") }}</t-button>
        <router-link class="btn secondary" to="/settings">{{ t("usage.backSettings") }}</router-link>
      </div>
    </div>
    <section class="card">
      <p v-if="error" class="muted">{{ error }}</p>
      <div class="grid four" v-if="data">
        <div class="card">
          <div class="muted">{{ t("usage.calls") }}</div>
          <strong>{{ data.totals.calls }}</strong>
          <div class="muted">{{ t("usage.okFailed", { ok: data.totals.ok, failed: data.totals.failed }) }}</div>
        </div>
        <div class="card">
          <div class="muted">{{ t("usage.elapsed") }}</div>
          <strong>{{ t("usage.seconds", { n: data.totals.elapsed_seconds }) }}</strong>
          <div class="muted">{{ t("usage.ms", { n: data.totals.elapsed_ms }) }}</div>
        </div>
        <div class="card">
          <div class="muted">{{ t("usage.estimate") }}</div>
          <strong>{{ data.totals.known_yuan }}</strong>
          <div class="muted">{{ t("usage.estimateHint") }}</div>
        </div>
        <div class="card">
          <div class="muted">{{ t("usage.unknown") }}</div>
          <strong>{{ data.totals.unknown_calls }}</strong>
          <div class="muted">{{ t("usage.unknownHint") }}</div>
        </div>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("usage.byProject") }}</h2>
      <p class="muted">{{ t("usage.byProjectHint") }}</p>
      <p v-if="!data || !data.projects.length" class="muted">{{ t("usage.empty") }}</p>
      <t-table
        v-else
        row-key="project_key"
        :data="projectRows"
        :columns="projectColumns"
        :expanded-row-keys="expandedKeys"
        :expand-icon="true"
        @expand-change="onExpandChange"
      >
        <template #expandedRow="{ row }">
          <t-table
            row-key="model"
            size="small"
            :data="row.models || []"
            :columns="projectModelColumns"
            :bordered="true"
          >
            <template #unitPrice="{ row: m }">
              <template v-if="m.priced && m.unit_yuan != null">{{ m.unit_yuan }}</template>
              <template v-else-if="m.priced">{{ t("usage.byUsage") }}</template>
              <template v-else>{{ t("usage.countOnly") }}</template>
            </template>
            <template #estimate="{ row: m }">{{ m.priced ? m.known_yuan : "—" }}</template>
            <template #priceNote="{ row: m }"><span class="muted">{{ m.price_note }}</span></template>
          </t-table>
        </template>
        <template #action="{ row }">
          <t-button theme="default" variant="outline" size="small" type="button" @click="toggle(row.project_id)">
            {{ openId === row.project_id ? t("usage.collapse") : t("usage.detail") }}
          </t-button>
        </template>
      </t-table>
    </section>

    <section class="card" v-if="data && data.models.length">
      <h2>{{ t("usage.byModel") }}</h2>
      <t-table row-key="row_key" :data="modelRows" :columns="modelColumns" size="small">
        <template #estimate="{ row }">{{ row.priced ? row.known_yuan : t("usage.countOnly") }}</template>
        <template #priceNote="{ row }"><span class="muted">{{ row.price_note }}</span></template>
      </t-table>
    </section>

    <section class="card" v-if="data && data.recent.length">
      <h2>{{ t("usage.recent") }}</h2>
      <p class="muted">{{ t("usage.maskHint") }}</p>
      <t-table row-key="id" :data="data.recent" :columns="recentColumns" size="small">
        <template #project="{ row }">{{ projectName(row.project_id) }}</template>
        <template #result="{ row }">
          <span class="status-pill" :class="row.ok ? 'ok' : 'wait'">{{ row.ok ? t("usage.ok") : t("usage.failed") }}</span>
        </template>
        <template #keyMask="{ row }"><span class="muted">{{ row.key_mask || "—" }}</span></template>
      </t-table>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import type { PrimaryTableCol } from "tdesign-vue-next";
import { api } from "../api/client";
import { t } from "../i18n";

type ModelUsage = {
  model: string;
  calls: number;
  ok: number;
  failed: number;
  elapsed_ms: number;
  priced: boolean;
  unit_yuan: number | null;
  price_note: string;
  known_yuan: number;
};
type ProjectUsage = {
  project_id: string;
  project_name: string;
  calls: number;
  ok: number;
  failed: number;
  elapsed_ms: number;
  elapsed_seconds: number;
  known_yuan: number;
  unknown_calls: number;
  last_at: string;
  models: ModelUsage[];
};
type RecentUsage = {
  id: number;
  project_id: string;
  provider: string;
  model: string;
  capability: string;
  tier: string;
  stage: string;
  key_mask: string;
  elapsed_ms: number;
  ok: boolean;
  created_at: string;
};
type UsageData = {
  note: string;
  totals: { calls: number; ok: number; failed: number; elapsed_ms: number; elapsed_seconds: number; known_yuan: number; unknown_calls: number };
  projects: ProjectUsage[];
  models: (ModelUsage & { provider: string; capability: string; tier: string })[];
  recent: RecentUsage[];
};

const data = ref<UsageData | null>(null);
const error = ref("");
const openId = ref("");

function toggle(projectId: string) {
  openId.value = openId.value === projectId ? "" : projectId;
}

function projectName(pid: string) {
  if (!pid) return t("usage.noProject");
  return data.value?.projects.find((item) => item.project_id === pid)?.project_name || pid;
}

async function load() {
  error.value = "";
  try {
    data.value = await api<UsageData>("/api/usage");
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

onMounted(load);

const expandedKeys = computed(() => (openId.value ? [openId.value] : []));
const projectRows = computed(() =>
  (data.value?.projects || []).map((item: any) => ({
    ...item,
    project_key: item.project_id || "unknown",
  })),
);
const projectColumns = computed<PrimaryTableCol[]>(() => [
  { colKey: "project_name", title: t("usage.project"), cell: (_h: any, { row }: any) => row.project_name },
  { colKey: "calls", title: t("usage.calls"), cell: (_h: any, { row }: any) => row.calls },
  { colKey: "ok", title: t("usage.ok"), cell: (_h: any, { row }: any) => row.ok },
  { colKey: "failed", title: t("usage.failed"), cell: (_h: any, { row }: any) => row.failed },
  { colKey: "elapsed_seconds", title: t("usage.elapsedSec"), cell: (_h: any, { row }: any) => row.elapsed_seconds },
  { colKey: "known_yuan", title: t("usage.estimate"), cell: (_h: any, { row }: any) => row.known_yuan },
  { colKey: "unknown_calls", title: t("usage.unknownShort"), cell: (_h: any, { row }: any) => row.unknown_calls },
  { colKey: "last_at", title: t("usage.lastAt"), cell: (_h: any, { row }: any) => row.last_at || "—" },
  { colKey: "action", title: t("usage.actions") },
]);
const projectModelColumns: PrimaryTableCol[] = [
  { colKey: "model", title: t("usage.model"), cell: (_h: any, { row }: any) => row.model },
  { colKey: "calls", title: t("usage.calls"), cell: (_h: any, { row }: any) => row.calls },
  { colKey: "ok", title: t("usage.ok"), cell: (_h: any, { row }: any) => row.ok },
  { colKey: "failed", title: t("usage.failed"), cell: (_h: any, { row }: any) => row.failed },
  { colKey: "elapsedSec", title: t("usage.elapsedSec"), cell: (_h: any, { row }: any) => Math.round((row.elapsed_ms / 1000) * 10) / 10 },
  { colKey: "unitPrice", title: t("usage.unitPrice") },
  { colKey: "estimate", title: t("usage.estimate") },
  { colKey: "priceNote", title: t("usage.priceNote") },
];
const modelRows = computed(() =>
  (data.value?.models || []).map((item: any) => ({
    ...item,
    row_key: `${item.provider || ""}|${item.model || ""}|${item.capability || ""}|${item.tier || ""}`,
  })),
);
const modelColumns: PrimaryTableCol[] = [
  { colKey: "provider", title: t("usage.provider"), cell: (_h: any, { row }: any) => row.provider },
  { colKey: "model", title: t("usage.model"), cell: (_h: any, { row }: any) => row.model },
  { colKey: "capability", title: t("usage.capability"), cell: (_h: any, { row }: any) => row.capability },
  { colKey: "tier", title: t("usage.tier"), cell: (_h: any, { row }: any) => row.tier },
  { colKey: "calls", title: t("usage.calls"), cell: (_h: any, { row }: any) => row.calls },
  { colKey: "ok", title: t("usage.ok"), cell: (_h: any, { row }: any) => row.ok },
  { colKey: "failed", title: t("usage.failed"), cell: (_h: any, { row }: any) => row.failed },
  { colKey: "elapsedSec", title: t("usage.elapsedSec"), cell: (_h: any, { row }: any) => Math.round((row.elapsed_ms / 1000) * 10) / 10 },
  { colKey: "estimate", title: t("usage.estimate") },
  { colKey: "priceNote", title: t("usage.priceNote") },
];
const recentColumns: PrimaryTableCol[] = [
  { colKey: "created_at", title: t("usage.time"), cell: (_h: any, { row }: any) => row.created_at },
  { colKey: "project", title: t("usage.project") },
  { colKey: "model", title: t("usage.model"), cell: (_h: any, { row }: any) => row.model },
  { colKey: "capability", title: t("usage.capability"), cell: (_h: any, { row }: any) => row.capability },
  { colKey: "stage", title: t("usage.stage"), cell: (_h: any, { row }: any) => row.stage || "—" },
  { colKey: "elapsed_ms", title: t("usage.elapsedMs"), cell: (_h: any, { row }: any) => row.elapsed_ms },
  { colKey: "result", title: t("usage.result") },
  { colKey: "keyMask", title: t("usage.keyMask") },
];
function onExpandChange(keys: Array<string | number>) {
  const first = keys.length ? keys[keys.length - 1] : "";
  const nextId = String(first || "");
  openId.value = nextId;
}
</script>
