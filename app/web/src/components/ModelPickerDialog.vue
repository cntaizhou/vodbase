<template>
  <t-dialog
    v-model:visible="visible"
    dialog-class-name="qianmu-model-picker"
    attach="body"
    placement="center"
    :header="title || t('oc.title')"
    :width="880"
    :confirm-btn="{ content: confirmText || t('oc.confirm'), theme: 'primary' }"
    :cancel-btn="{ content: t('common.cancel'), theme: 'default', variant: 'outline' }"
    @confirm="confirm"
  >
    <div class="row mpk-head" style="justify-content: space-between; align-items: center; flex-wrap: wrap">
      <p class="muted" style="margin: 0">{{ t("oc.hint") }}</p>
      <t-button v-if="!projectId" size="small" variant="outline" theme="default" type="button" @click="clearAll">{{ t("oc.clear") }}</t-button>
    </div>
    <p v-if="loading" class="muted">{{ t("overview.loading") }}</p>
    <p v-if="error" class="muted">{{ error }}</p>
    <div v-if="stages.length" class="mpk-grid">
      <div v-for="stage in stages" :key="'oc-' + stage.key" class="mpk-stage">
        <div class="mpk-stage-head">
          <div style="flex: 1; min-width: 0">
            <strong>{{ stage.label }}</strong>
            <span class="muted mpk-cap"> · {{ stage.desc }}</span>
            <div v-if="stage.fixed" class="muted mpk-note">{{ stage.fixed }}</div>
          </div>
          <span v-if="stage.not_connected" class="status-pill">{{ t("md.notConnected") }}</span>
          <span v-else-if="stage.reserved && !stage.local_fixed" class="status-pill">{{ t("md.reserved") }}</span>
        </div>
        <template v-if="!stage.local_fixed">
          <div class="mpk-row">
            <span class="mpk-tier">{{ t("md.preview") }}</span>
            <t-select
              v-model="draft[stage.capability].preview"
              :placeholder="placeholder(stage, 'preview')"
              :disabled="!stage.options.length"
              size="small"
              style="flex: 1; min-width: 0"
            >
              <t-option value="">{{ emptyLabel }}</t-option>
              <t-option v-for="opt in stage.options" :key="'oc-p-' + stage.key + '-' + opt.id" :value="opt.id" :disabled="!opt.usable">
                {{ opt.name }} · {{ opt.provider_name }}{{ opt.usable ? "" : "（" + opt.reason + "）" }}
              </t-option>
            </t-select>
          </div>
          <div class="mpk-row">
            <span class="mpk-tier">{{ t("md.final") }}</span>
            <t-select
              v-model="draft[stage.capability].final"
              :placeholder="placeholder(stage, 'final')"
              :disabled="!stage.options.length"
              size="small"
              style="flex: 1; min-width: 0"
            >
              <t-option value="">{{ emptyLabel }}</t-option>
              <t-option v-for="opt in stage.options" :key="'oc-f-' + stage.key + '-' + opt.id" :value="opt.id" :disabled="!opt.usable">
                {{ opt.name }} · {{ opt.provider_name }}{{ opt.usable ? "" : "（" + opt.reason + "）" }}
              </t-option>
            </t-select>
          </div>
          <div class="muted mpk-effective">
            <template v-if="stage.not_connected">{{ t("md.notConnectedHint") }}</template>
            <template v-else>{{ t("md.effective") }}: {{ effectiveName(stage, "preview") }} / {{ effectiveName(stage, "final") }}</template>
          </div>
        </template>
      </div>
    </div>
    <t-checkbox v-if="isAdmin" v-model="saveAsDefault" class="mpk-save">{{ projectId ? t("md.saveAsDefault") : t("oc.saveAsDefault") }}</t-checkbox>
    <p class="muted mpk-foot">{{ t("oc.footHint") }}</p>
  </t-dialog>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import { api } from "../api/client";
import { t } from "../i18n";
import { toastError } from "../ui";

type OcOption = { id: string; name: string; provider_name: string; usable: boolean; reason: string };
type OcPick = { id?: string; name?: string } | null;
type OcStage = {
  key: string;
  capability: string;
  label: string;
  desc: string;
  reserved: boolean;
  not_connected?: boolean;
  local_fixed?: boolean;
  fixed: string;
  project?: { preview: string; final: string };
  effective: { preview: OcPick; final: OcPick };
  options: OcOption[];
};
type Overrides = Record<string, { preview: string; final: string }>;

const LAST_KEY = "qianmu_oneclick_last_overrides";
const visible = defineModel<boolean>("visible", { default: false });
const props = defineProps<{ projectId?: string; title?: string; confirmText?: string }>();
const emit = defineEmits<{ (e: "confirm", overrides: Overrides): void }>();

const loading = ref(false);
const error = ref("");
const stages = ref<OcStage[]>([]);
const draft = reactive<Record<string, { preview: string; final: string }>>({});
const isAdmin = ref(false);
const adminChecked = ref(false);
const saveAsDefault = ref(false);
const emptyLabel = computed(() => (props.projectId ? t("md.inheritGlobal") : t("oc.useDefault")));

function readLastOverrides(): Overrides {
  try {
    const raw = localStorage.getItem(LAST_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function writeLastOverrides(overrides: Overrides) {
  try {
    if (Object.keys(overrides).length) localStorage.setItem(LAST_KEY, JSON.stringify(overrides));
    else localStorage.removeItem(LAST_KEY);
  } catch {
    /* 存不进就按默认走 */
  }
}

function effectiveName(stage: OcStage, tier: "preview" | "final") {
  const eff = stage.effective?.[tier];
  return (eff && (eff.name || eff.id)) || t("md.noOption");
}

function placeholder(stage: OcStage, tier: "preview" | "final") {
  const name = effectiveName(stage, tier);
  if (props.projectId) return t("md.inheritGlobalWith", { name });
  return t("oc.defaultWith", { name });
}

function clearAll() {
  for (const stage of stages.value) {
    draft[stage.capability] = { preview: "", final: "" };
  }
  saveAsDefault.value = false;
  writeLastOverrides({});
}

async function ensureAdmin() {
  if (adminChecked.value) return;
  adminChecked.value = true;
  try {
    const me = await api<{ account?: { role?: string } }>("/api/auth/me");
    isAdmin.value = me.account?.role === "admin";
  } catch {
    isAdmin.value = false;
  }
}

async function load() {
  loading.value = true;
  error.value = "";
  saveAsDefault.value = false;
  try {
    const query = props.projectId ? `?project_id=${encodeURIComponent(props.projectId)}` : "";
    const [data] = await Promise.all([
      api<{ stages: OcStage[] }>(`/api/model-defaults${query}`),
      ensureAdmin(),
    ]);
    stages.value = data.stages || [];
    const remembered = props.projectId ? {} : readLastOverrides();
    for (const stage of stages.value) {
      const valid = new Set((stage.options || []).filter((opt) => opt.usable).map((opt) => opt.id));
      const source = props.projectId ? stage.project : remembered[stage.capability];
      const preview = source?.preview && valid.has(source.preview) ? source.preview : "";
      const final = source?.final && valid.has(source.final) ? source.final : "";
      draft[stage.capability] = { preview, final };
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    loading.value = false;
  }
}

async function confirm() {
  const overrides: Overrides = {};
  const payload: Overrides = {};
  for (const stage of stages.value) {
    const item = draft[stage.capability] || { preview: "", final: "" };
    payload[stage.capability] = { preview: item.preview || "", final: item.final || "" };
    if (item.preview || item.final) overrides[stage.capability] = { preview: item.preview || "", final: item.final || "" };
  }
  const saveDefault = isAdmin.value && saveAsDefault.value;
  try {
    if (props.projectId) {
      await api(`/api/projects/${encodeURIComponent(props.projectId)}/model-overrides`, {
        method: "POST",
        body: JSON.stringify({ overrides: payload, save_as_default: saveDefault }),
      });
    } else {
      if (saveDefault && Object.keys(overrides).length) {
        // 写回全局默认：只提交有选择的环节，未选环节保留原来的全局默认
        await api("/api/model-defaults", {
          method: "POST",
          body: JSON.stringify({ stage_models: overrides }),
        });
      }
      writeLastOverrides(overrides);
    }
  } catch (err) {
    toastError(err instanceof Error ? err.message : t("error.requestFailed"));
    return;
  }
  visible.value = false;
  emit("confirm", overrides);
}

watch(visible, (value) => {
  if (value) void load();
});
</script>
