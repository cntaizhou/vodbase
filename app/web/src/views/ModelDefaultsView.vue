<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>{{ t("md.title") }}</h1>
        <p class="muted">{{ t("md.lead") }}</p>
      </div>
      <div class="row">
        <t-button theme="default" variant="outline" type="button" @click="load">{{ t("common.refresh") }}</t-button>
        <router-link class="btn secondary" to="/models">{{ t("nav.models") }}</router-link>
      </div>
    </div>

    <section v-if="authChecked && !isAdmin" class="card" style="max-width: 560px; margin: 40px auto; text-align: center">
      <h1>{{ t("md.adminOnlyTitle") }}</h1>
      <p class="muted">{{ t("md.adminOnlyHint") }}</p>
      <div class="actions-bar" style="justify-content: center">
        <router-link class="btn" to="/">{{ t("md.back") }}</router-link>
      </div>
    </section>

    <template v-if="isAdmin || !authChecked">
      <section class="card">
        <div class="row" style="align-items: flex-end; flex-wrap: wrap; gap: 12px">
          <div>
            <label style="margin-top: 0">{{ t("md.scope") }}</label>
            <t-select v-model="scope" style="width: 280px" @change="onScopeChange">
              <t-option value="global">{{ t("md.scopeGlobal") }}</t-option>
              <t-option v-for="item in projects" :key="'mdp-' + item.id" :value="item.id">{{ t("md.scopeProject", { name: item.name || item.id }) }}</t-option>
            </t-select>
          </div>
          <p class="muted" style="flex: 1; min-width: 240px; margin: 0 0 6px; font-size: 12px">{{ t("md.scopeHint") }}</p>
        </div>
        <p v-if="message" class="muted" style="margin-top: 8px">{{ message }}</p>
      </section>

      <section v-for="stage in stages" :key="stage.key" class="card">
        <div class="row" style="justify-content: space-between; align-items: flex-start; flex-wrap: wrap">
          <div style="flex: 1; min-width: 220px">
            <h2 style="margin: 0 0 4px">{{ stage.label }} <span class="muted" style="font-size: 12px; font-weight: 400">{{ stage.capability }}</span></h2>
            <p class="muted" style="font-size: 12.5px; margin: 0">{{ stage.desc }}</p>
            <p v-if="stage.note" class="muted" style="font-size: 12px; margin: 4px 0 0">{{ stage.note }}</p>
            <p v-if="stage.fixed" class="muted" style="font-size: 12px; margin: 4px 0 0">{{ t("md.fixed") }}: {{ stage.fixed }}</p>
          </div>
          <div class="row" style="gap: 6px; flex-wrap: wrap">
            <span v-if="stage.not_connected" class="status-pill">{{ t("md.notConnected") }}</span>
            <span v-else-if="stage.reserved && !stage.local_fixed" class="status-pill">{{ t("md.reserved") }}</span>
            <span v-if="!stage.local_fixed && !stage.options.length" class="status-pill">{{ t("md.noOption") }}</span>
          </div>
        </div>

        <div v-if="!stage.local_fixed" class="row" style="gap: 14px; flex-wrap: wrap; margin-top: 10px">
          <div style="min-width: 260px; flex: 1">
            <label style="margin-top: 0">{{ t("md.preview") }}</label>
            <t-select
              v-model="draft[stage.capability].preview"
              :placeholder="previewPlaceholder(stage)"
              :disabled="!stage.options.length"
            >
              <t-option value="">{{ stagePlaceholder(stage) }}</t-option>
              <t-option
                v-for="opt in stage.options"
                :key="'pv-' + stage.key + '-' + opt.id"
                :value="opt.id"
                :disabled="!opt.usable"
              >
                {{ opt.name }} · {{ opt.provider_name }}{{ opt.price ? " · " + opt.price : "" }}{{ opt.usable ? "" : "（" + opt.reason + "）" }}
              </t-option>
            </t-select>
            <p v-if="stage.not_connected" class="muted" style="font-size: 12px; margin: 4px 0 0">{{ t("md.notConnectedHint") }}</p>
            <p v-else class="muted" style="font-size: 12px; margin: 4px 0 0">{{ t("md.effective") }}: {{ effectiveText(stage, "preview") }}</p>
          </div>
          <div style="min-width: 260px; flex: 1">
            <label style="margin-top: 0">{{ t("md.final") }}</label>
            <t-select
              v-model="draft[stage.capability].final"
              :placeholder="finalPlaceholder(stage)"
              :disabled="!stage.options.length"
            >
              <t-option value="">{{ stagePlaceholder(stage) }}</t-option>
              <t-option
                v-for="opt in stage.options"
                :key="'fn-' + stage.key + '-' + opt.id"
                :value="opt.id"
                :disabled="!opt.usable"
              >
                {{ opt.name }} · {{ opt.provider_name }}{{ opt.price ? " · " + opt.price : "" }}{{ opt.usable ? "" : "（" + opt.reason + "）" }}
              </t-option>
            </t-select>
            <p v-if="stage.not_connected" class="muted" style="font-size: 12px; margin: 4px 0 0">{{ t("md.notConnectedHint") }}</p>
            <p v-else class="muted" style="font-size: 12px; margin: 4px 0 0">{{ t("md.effective") }}: {{ effectiveText(stage, "final") }}</p>
          </div>
        </div>
      </section>

      <section class="card" style="position: sticky; bottom: 0; z-index: 2">
        <div class="row" style="align-items: center; flex-wrap: wrap; gap: 12px">
          <t-button theme="primary" variant="base" :loading="saving" :disabled="saving" @click="save">{{ saving ? t("common.saving") : (scope === "global" ? t("md.saveGlobal") : t("md.saveProject")) }}</t-button>
          <t-checkbox v-if="scope !== 'global'" v-model="saveAsDefault" style="margin: 0">{{ t("md.saveAsDefault") }}</t-checkbox>
          <t-button theme="default" variant="outline" :disabled="saving" @click="resetAll">{{ t("md.resetAll") }}</t-button>
          <span v-if="message" class="muted">{{ message }}</span>
        </div>
        <p class="muted" style="font-size: 12px; margin-top: 6px">{{ t("md.saveHint") }}</p>
      </section>
    </template>
  </main>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { api } from "../api/client";
import { t } from "../i18n";

type Option = {
  id: string;
  name: string;
  provider: string;
  provider_name: string;
  price: string;
  enabled: boolean;
  has_key: boolean;
  usable: boolean;
  reason: string;
};
type Pick = { id: string; name: string; provider: string; price?: string } | null;
type Stage = {
  key: string;
  capability: string;
  group: string;
  label: string;
  desc: string;
  note: string;
  reserved: boolean;
  not_connected?: boolean;
  local_fixed?: boolean;
  fixed: string;
  global: { preview: string; final: string };
  project: { preview: string; final: string };
  effective: { preview: Pick; final: Pick };
  source: { preview: string; final: string };
  options: Option[];
};
type Matrix = { stages: Stage[]; project_id: string; project_active: boolean; note: string };
type ProjectItem = { id: string; name?: string; status?: string };

const isAdmin = ref(false);
const authChecked = ref(false);
const projects = ref<ProjectItem[]>([]);
const scope = ref("global");
const stages = ref<Stage[]>([]);
const draft = reactive<Record<string, { preview: string; final: string }>>({});
const message = ref("");
const saving = ref(false);
const saveAsDefault = ref(false);

function fillDraft(data: Matrix) {
  for (const stage of data.stages) {
    const source = scope.value === "global" ? stage.global : stage.project;
    draft[stage.capability] = { preview: source?.preview || "", final: source?.final || "" };
  }
}

async function load() {
  message.value = "";
  try {
    const query = scope.value === "global" ? "" : `?project_id=${encodeURIComponent(scope.value)}`;
    const data = await api<Matrix>(`/api/model-defaults${query}`);
    stages.value = data.stages || [];
    fillDraft(data);
  } catch (err) {
    message.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

function onScopeChange() {
  saveAsDefault.value = false;
  void load();
}

function autoLabel(stage: Stage, tier: "preview" | "final") {
  const eff = stage.effective[tier];
  return eff ? eff.name || eff.id : "";
}

function stagePlaceholder(stage: Stage) {
  if (scope.value === "global") return t("md.autoOption");
  const eff = autoLabel(stage, "preview");
  const effFinal = autoLabel(stage, "final");
  const detail = [eff, effFinal].filter(Boolean).join(" / ");
  return detail ? t("md.inheritGlobalWith", { name: detail }) : t("md.inheritGlobal");
}

function previewPlaceholder(stage: Stage) {
  return autoLabel(stage, "preview") ? t("md.autoWith", { name: autoLabel(stage, "preview") }) : t("md.autoOption");
}

function finalPlaceholder(stage: Stage) {
  return autoLabel(stage, "final") ? t("md.autoWith", { name: autoLabel(stage, "final") }) : t("md.autoOption");
}

function sourceLabel(source: string) {
  if (source === "project") return t("md.sourceProject");
  if (source === "global") return t("md.sourceGlobal");
  return t("md.sourceAuto");
}

function effectiveText(stage: Stage, tier: "preview" | "final") {
  const eff = stage.effective[tier];
  const name = eff ? `${eff.name || eff.id}` : t("md.noOption");
  return `${name} · ${sourceLabel(stage.source[tier])}`;
}

function resetAll() {
  for (const stage of stages.value) {
    draft[stage.capability] = { preview: "", final: "" };
  }
  message.value = t("md.resetDone");
}

async function save() {
  saving.value = true;
  message.value = "";
  try {
    const payload: Record<string, { preview: string; final: string }> = {};
    for (const stage of stages.value) {
      const item = draft[stage.capability] || { preview: "", final: "" };
      payload[stage.capability] = { preview: item.preview || "", final: item.final || "" };
    }
    if (scope.value === "global") {
      await api("/api/model-defaults", { method: "POST", body: JSON.stringify({ stage_models: payload }) });
      message.value = t("md.savedGlobal");
    } else {
      await api(`/api/projects/${encodeURIComponent(scope.value)}/model-overrides`, {
        method: "POST",
        body: JSON.stringify({ overrides: payload, save_as_default: saveAsDefault.value }),
      });
      message.value = saveAsDefault.value ? t("md.savedProjectAndGlobal") : t("md.savedProject");
    }
    await load();
    message.value = scope.value === "global" ? t("md.savedGlobal") : (saveAsDefault.value ? t("md.savedProjectAndGlobal") : t("md.savedProject"));
  } catch (err) {
    message.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    saving.value = false;
  }
}

async function init() {
  try {
    const me = await api<{ account?: { role?: string } }>("/api/auth/me");
    isAdmin.value = me.account?.role === "admin";
  } catch {
    isAdmin.value = false;
  }
  authChecked.value = true;
  if (!isAdmin.value) return;
  try {
    const data = await api<ProjectItem[]>("/api/projects");
    projects.value = (data || []).filter((item) => !(item as any).archived).slice(0, 80);
  } catch {
    projects.value = [];
  }
  await load();
}

onMounted(init);
</script>
