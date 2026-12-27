<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>{{ t("cost.title") }}</h1>
        <p class="muted">{{ t("cost.lead") }}</p>
      </div>
      <div class="row">
        <t-button theme="default" variant="outline" type="button" @click="load">{{ t("common.refresh") }}</t-button>
        <router-link class="btn secondary" to="/usage">{{ t("usage.title") }}</router-link>
      </div>
    </div>

    <section v-if="authChecked && !isAdmin" class="card" style="max-width: 560px; margin: 40px auto; text-align: center">
      <h1>{{ t("cost.adminOnlyTitle") }}</h1>
      <p class="muted">{{ t("cost.adminOnlyHint") }}</p>
      <div class="actions-bar" style="justify-content: center">
        <router-link class="btn" to="/">{{ t("cost.back") }}</router-link>
      </div>
    </section>

    <template v-if="isAdmin || !authChecked">
      <section class="card">
        <h2>{{ t("cost.limitTitle") }}</h2>
        <p class="muted">{{ t("cost.limitHint") }}</p>
        <div class="form-grid" style="margin-top: 8px">
          <div>
            <label>{{ t("cost.limitLabel") }}</label>
            <t-input v-model="costLimit" :placeholder="t('cost.limitPh')" />
          </div>
          <div>
            <label>{{ t("cost.warnLabel") }}</label>
            <t-input v-model="costWarnRatio" :placeholder="t('cost.warnPh')" />
            <p class="muted" style="font-size: 12px; margin: 4px 0 0">{{ t("cost.warnHint") }}</p>
          </div>
          <div>
            <label>{{ t("cost.actionLabel") }}</label>
            <t-select v-model="costAction">
              <t-option value="block">{{ t("cost.actionBlock") }}</t-option>
              <t-option value="warn">{{ t("cost.actionWarn") }}</t-option>
            </t-select>
          </div>
        </div>
        <div class="actions-bar">
          <t-button theme="primary" variant="base" :loading="savingLimit" :disabled="savingLimit" @click="saveLimit">{{ savingLimit ? t("common.saving") : t("common.save") }}</t-button>
        </div>
        <p v-if="limitMessage" class="muted">{{ limitMessage }}</p>
        <p class="muted" style="font-size: 12px">{{ t("cost.limitNote") }}</p>
      </section>

      <section class="card">
        <h2>{{ t("cost.usageTitle") }}</h2>
        <div class="grid four" v-if="usage">
          <div class="card">
            <div class="muted">{{ t("usage.calls") }}</div>
            <strong>{{ usage.totals.calls }}</strong>
          </div>
          <div class="card">
            <div class="muted">{{ t("usage.estimate") }}</div>
            <strong>{{ usage.totals.known_yuan }}</strong>
            <div class="muted" style="font-size: 12px">{{ t("cost.usageEstimateHint") }}</div>
          </div>
          <div class="card">
            <div class="muted">{{ t("cost.unknownCalls") }}</div>
            <strong>{{ usage.totals.unknown_calls }}</strong>
          </div>
          <div class="card">
            <div class="muted">{{ t("cost.pendingModels") }}</div>
            <strong>{{ pendingModels.length }}</strong>
          </div>
        </div>
        <p v-else-if="usageMessage" class="muted">{{ usageMessage }}</p>
      </section>

      <section class="card">
        <h2>{{ t("cost.pricesTitle") }}</h2>
        <p class="muted">{{ t("cost.pricesHint") }}</p>
        <div class="row" style="margin: 8px 0; flex-wrap: wrap">
          <t-input v-model="query" :placeholder="t('cost.searchPh')" style="max-width: 240px" />
          <t-select v-model="providerFilter" :placeholder="t('cost.allProviders')" style="max-width: 170px">
            <t-option value="">{{ t("cost.allProviders") }}</t-option>
            <t-option v-for="item in providerOptions" :key="'cp-' + item.id" :value="item.id">{{ item.name }}</t-option>
          </t-select>
          <t-select v-model="modeFilter" :placeholder="t('cost.allModes')" style="max-width: 160px">
            <t-option value="">{{ t("cost.allModes") }}</t-option>
            <t-option value="usage">{{ t("models.modeUsage") }}</t-option>
            <t-option value="dynamic">{{ t("models.modeDynamic") }}</t-option>
            <t-option value="pending">{{ t("models.modePending") }}</t-option>
          </t-select>
          <t-select v-model="capFilter" :placeholder="t('cost.allCaps')" style="max-width: 160px">
            <t-option value="">{{ t("cost.allCaps") }}</t-option>
            <t-option v-for="cap in capOptions" :key="'cc-' + cap" :value="cap">{{ cap }}</t-option>
          </t-select>
        </div>
        <p v-if="priceMessage" class="muted">{{ priceMessage }}</p>
        <t-table
          row-key="id"
          :data="filteredModels"
          :columns="priceColumns"
          :bordered="false"
          table-layout="auto"
        >
          <template #model="{ row }">
            <strong :title="row.id">{{ row.name }}</strong>
            <span v-if="!row.enabled" class="muted" style="font-size: 12px"> · {{ t("models.disabled") }}</span>
          </template>
          <template #provider="{ row }">{{ providerName(row.provider) }}</template>
          <template #capability="{ row }">{{ (row.capabilities || []).join("、") }}</template>
          <template #price="{ row }">
            <t-input v-if="editingId === row.id" v-model="editForm.price" :placeholder="t('models.pricePh')" style="min-width: 160px" />
            <template v-else>{{ row.price || "—" }}</template>
          </template>
          <template #source="{ row }">
            <t-input v-if="editingId === row.id" v-model="editForm.price_source" :placeholder="t('cost.sourcePh')" style="min-width: 140px" />
            <template v-else>{{ row.price_source || "—" }}</template>
          </template>
          <template #checked="{ row }">
            <t-input v-if="editingId === row.id" v-model="editForm.checked" :placeholder="t('cost.checkedPh')" style="min-width: 110px" />
            <template v-else>{{ row.checked || "—" }}</template>
          </template>
          <template #actions="{ row }">
            <div class="row" style="flex-wrap: nowrap; gap: 6px">
              <template v-if="editingId === row.id">
                <t-button theme="primary" size="small" :disabled="priceBusy" @click="savePrice(row)">{{ t("common.save") }}</t-button>
                <t-button variant="outline" size="small" @click="editingId = ''">{{ t("common.cancel") }}</t-button>
              </template>
              <t-button v-else variant="outline" size="small" @click="startEdit(row)">{{ t("common.edit") }}</t-button>
              <t-button variant="outline" size="small" :disabled="priceBusy" @click="toggleModel(row)">{{ row.enabled ? t("common.disable") : t("common.enable") }}</t-button>
            </div>
          </template>
        </t-table>
        <p v-if="!filteredModels.length" class="muted">{{ t("cost.empty") }}</p>
      </section>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import type { PrimaryTableCol } from "tdesign-vue-next";
import { api } from "../api/client";
import { t } from "../i18n";

type Model = {
  id: string;
  name: string;
  provider: string;
  capabilities?: string[];
  price?: string;
  price_source?: string;
  checked?: string;
  enabled: boolean;
};
type Provider = { id: string; name: string };
type Config = { providers: Provider[]; models: Model[] };
type Usage = { totals: { calls: number; known_yuan: number; unknown_calls: number } };

const isAdmin = ref(false);
const authChecked = ref(false);
const costLimit = ref("");
const costAction = ref("block");
const costWarnRatio = ref("80");
const savingLimit = ref(false);
const limitMessage = ref("");
const usage = ref<Usage | null>(null);
const usageMessage = ref("");
const config = ref<Config>({ providers: [], models: [] });
const priceMessage = ref("");
const query = ref("");
const providerFilter = ref("");
const modeFilter = ref("");
const capFilter = ref("");
const editingId = ref("");
const priceBusy = ref(false);
const editForm = reactive({ price: "", price_source: "", checked: "" });

const models = computed(() => config.value.models || []);
const priceColumns: PrimaryTableCol[] = [
  { colKey: "model", title: () => t("cost.colModel") },
  { colKey: "provider", title: () => t("cost.colProvider") },
  { colKey: "capability", title: () => t("cost.colCapability") },
  { colKey: "price", title: () => t("cost.colPrice") },
  { colKey: "source", title: () => t("cost.colSource") },
  { colKey: "checked", title: () => t("cost.colChecked") },
  { colKey: "actions", title: () => t("cost.colActions") },
];
const providerOptions = computed(() => (config.value.providers || []).filter((item) => !(item as any).deleted));
const capOptions = computed(() => {
  const seen = new Set<string>();
  for (const item of models.value) {
    for (const cap of item.capabilities || []) seen.add(cap);
  }
  return Array.from(seen).sort();
});

function priceMode(item: Model) {
  const price = item.price || "";
  if (price.includes("动态")) return "dynamic";
  if (!price || price.includes("待核对")) return "pending";
  return "usage";
}

const pendingModels = computed(() => models.value.filter((item) => priceMode(item) === "pending"));

const filteredModels = computed(() => {
  const needle = query.value.trim().toLowerCase();
  return models.value.filter((item) => {
    if (providerFilter.value && item.provider !== providerFilter.value) return false;
    if (modeFilter.value && priceMode(item) !== modeFilter.value) return false;
    if (capFilter.value && !(item.capabilities || []).includes(capFilter.value)) return false;
    if (needle) {
      const hay = [item.id, item.name, item.provider, item.price || "", item.capabilities?.join(" ") || ""].join(" ").toLowerCase();
      if (!hay.includes(needle)) return false;
    }
    return true;
  });
});

function providerName(id: string) {
  return (config.value.providers || []).find((item) => item.id === id)?.name || id;
}

function startEdit(item: Model) {
  editingId.value = item.id;
  editForm.price = item.price || "";
  editForm.price_source = item.price_source || "";
  editForm.checked = item.checked || "";
  priceMessage.value = "";
}

async function savePrice(item: Model) {
  priceBusy.value = true;
  priceMessage.value = "";
  try {
    config.value = await api<Config>(`/api/models/${encodeURIComponent(item.id)}`, {
      method: "POST",
      body: JSON.stringify({ price: editForm.price, price_source: editForm.price_source, checked: editForm.checked }),
    });
    editingId.value = "";
    priceMessage.value = t("cost.priceSaved", { name: item.name || item.id });
  } catch (err) {
    priceMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    priceBusy.value = false;
  }
}

async function toggleModel(item: Model) {
  priceBusy.value = true;
  priceMessage.value = "";
  try {
    config.value = await api<Config>(`/api/models/${encodeURIComponent(item.id)}`, {
      method: "POST",
      body: JSON.stringify({ enabled: !item.enabled }),
    });
    priceMessage.value = t("cost.toggled", { name: item.name || item.id });
  } catch (err) {
    priceMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    priceBusy.value = false;
  }
}

async function saveLimit() {
  savingLimit.value = true;
  limitMessage.value = "";
  try {
    const limit = costLimit.value.trim();
    const ratioText = costWarnRatio.value.trim();
    const saved = await api<{ cost_limit?: number | null; cost_action?: string; cost_warn_ratio?: number }>("/api/settings", {
      method: "POST",
      body: JSON.stringify({
        cost_limit: limit === "" ? null : Number(limit),
        cost_action: costAction.value,
        cost_warn_ratio: ratioText === "" ? 0 : Number(ratioText),
      }),
    });
    costLimit.value = saved.cost_limit == null ? "" : String(saved.cost_limit);
    costAction.value = saved.cost_action || costAction.value;
    costWarnRatio.value = saved.cost_warn_ratio == null ? "0" : String(saved.cost_warn_ratio);
    limitMessage.value = t("cost.limitSaved");
  } catch (err) {
    limitMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    savingLimit.value = false;
  }
}

async function load() {
  if (!isAdmin.value) return;
  priceMessage.value = "";
  try {
    const [cfg, settings] = await Promise.all([
      api<Config>("/api/models"),
      api<{ cost_limit?: number | null; cost_action?: string; cost_warn_ratio?: number }>("/api/settings"),
    ]);
    config.value = cfg;
    costLimit.value = settings.cost_limit == null ? "" : String(settings.cost_limit);
    costAction.value = settings.cost_action || "block";
    costWarnRatio.value = settings.cost_warn_ratio == null ? "80" : String(settings.cost_warn_ratio);
  } catch (err) {
    priceMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
  try {
    usage.value = await api<Usage>("/api/usage");
    usageMessage.value = "";
  } catch (err) {
    usage.value = null;
    usageMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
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
  if (isAdmin.value) await load();
}

onMounted(init);
</script>
