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
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{{ t("usage.project") }}</th>
              <th>{{ t("usage.calls") }}</th>
              <th>{{ t("usage.ok") }}</th>
              <th>{{ t("usage.failed") }}</th>
              <th>{{ t("usage.elapsedSec") }}</th>
              <th>{{ t("usage.estimate") }}</th>
              <th>{{ t("usage.unknownShort") }}</th>
              <th>{{ t("usage.lastAt") }}</th>
              <th>{{ t("usage.actions") }}</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="item in data.projects" :key="item.project_id || 'unknown'">
              <tr>
                <td><strong>{{ item.project_name }}</strong></td>
                <td>{{ item.calls }}</td>
                <td>{{ item.ok }}</td>
                <td>{{ item.failed }}</td>
                <td>{{ item.elapsed_seconds }}</td>
                <td>{{ item.known_yuan }}</td>
                <td>{{ item.unknown_calls }}</td>
                <td>{{ item.last_at || "—" }}</td>
                <td>
                  <t-button theme="default" variant="outline" type="button" @click="toggle(item.project_id)">
                    {{ openId === item.project_id ? t("usage.collapse") : t("usage.detail") }}
                  </t-button>
                </td>
              </tr>
              <tr v-if="openId === item.project_id">
                <td colspan="9">
                  <table>
                    <thead>
                      <tr>
                        <th>{{ t("usage.model") }}</th>
                        <th>{{ t("usage.calls") }}</th>
                        <th>{{ t("usage.ok") }}</th>
                        <th>{{ t("usage.failed") }}</th>
                        <th>{{ t("usage.elapsedSec") }}</th>
                        <th>{{ t("usage.unitPrice") }}</th>
                        <th>{{ t("usage.estimate") }}</th>
                        <th>{{ t("usage.priceNote") }}</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="model in item.models" :key="model.model">
                        <td>{{ model.model }}</td>
                        <td>{{ model.calls }}</td>
                        <td>{{ model.ok }}</td>
                        <td>{{ model.failed }}</td>
                        <td>{{ Math.round((model.elapsed_ms / 1000) * 10) / 10 }}</td>
                        <td>{{ model.priced && model.unit_yuan != null ? model.unit_yuan : t("usage.countOnly") }}</td>
                        <td>{{ model.priced ? model.known_yuan : "—" }}</td>
                        <td class="muted">{{ model.price_note }}</td>
                      </tr>
                    </tbody>
                  </table>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" v-if="data && data.models.length">
      <h2>{{ t("usage.byModel") }}</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{{ t("usage.provider") }}</th>
              <th>{{ t("usage.model") }}</th>
              <th>{{ t("usage.capability") }}</th>
              <th>{{ t("usage.tier") }}</th>
              <th>{{ t("usage.calls") }}</th>
              <th>{{ t("usage.ok") }}</th>
              <th>{{ t("usage.failed") }}</th>
              <th>{{ t("usage.elapsedSec") }}</th>
              <th>{{ t("usage.estimate") }}</th>
              <th>{{ t("usage.priceNote") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="model in data.models" :key="model.provider + model.model + model.capability + model.tier">
              <td>{{ model.provider }}</td>
              <td>{{ model.model }}</td>
              <td>{{ model.capability }}</td>
              <td>{{ model.tier }}</td>
              <td>{{ model.calls }}</td>
              <td>{{ model.ok }}</td>
              <td>{{ model.failed }}</td>
              <td>{{ Math.round((model.elapsed_ms / 1000) * 10) / 10 }}</td>
              <td>{{ model.priced ? model.known_yuan : t("usage.countOnly") }}</td>
              <td class="muted">{{ model.price_note }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" v-if="data && data.recent.length">
      <h2>{{ t("usage.recent") }}</h2>
      <p class="muted">{{ t("usage.maskHint") }}</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{{ t("usage.time") }}</th>
              <th>{{ t("usage.project") }}</th>
              <th>{{ t("usage.model") }}</th>
              <th>{{ t("usage.capability") }}</th>
              <th>{{ t("usage.stage") }}</th>
              <th>{{ t("usage.elapsedMs") }}</th>
              <th>{{ t("usage.result") }}</th>
              <th>{{ t("usage.keyMask") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in data.recent" :key="row.id">
              <td>{{ row.created_at }}</td>
              <td>{{ projectName(row.project_id) }}</td>
              <td>{{ row.model }}</td>
              <td>{{ row.capability }}</td>
              <td>{{ row.stage || "—" }}</td>
              <td>{{ row.elapsed_ms }}</td>
              <td>
                <span class="status-pill" :class="row.ok ? 'ok' : 'wait'">{{ row.ok ? t("usage.ok") : t("usage.failed") }}</span>
              </td>
              <td class="muted">{{ row.key_mask || "—" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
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
</script>
