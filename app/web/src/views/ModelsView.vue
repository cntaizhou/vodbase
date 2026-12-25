<template>
  <main class="page models-page">
    <section class="mp-hero">
      <span class="mp-hero-badge">{{ t("models.plazaBadge") }}</span>
      <h1 class="mp-title">{{ t("models.plazaTitle") }}</h1>
      <p class="mp-sub">{{ t("models.lead") }}</p>
      <div class="mp-search">
        <span class="mp-search-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7" /><line x1="20" y1="20" x2="16.4" y2="16.4" /></svg>
        </span>
        <input ref="searchInput" v-model="query" class="mp-search-input" :placeholder="t('models.searchPh')" />
        <button class="mp-search-btn" type="button" @click="focusSearch">{{ t("models.searchBtn") }}</button>
      </div>
      <p v-if="data?.note" class="mp-note">{{ data?.note }}</p>
    </section>

    <section class="mp-filters">
      <div class="mp-filter-row">
        <span class="mp-filter-label">{{ t("models.filterType") }}</span>
        <div class="mp-chip-wrap">
          <button class="mp-chip" :class="{ active: !groupFilter }" type="button" @click="groupFilter = ''">
            {{ t("models.all") }} <em>{{ models.length }}</em>
          </button>
          <button
            v-for="group in groups"
            :key="'g-' + group"
            class="mp-chip"
            :class="{ active: groupFilter === group }"
            type="button"
            @click="groupFilter = group"
          >
            {{ groupLabel(group) }} <em>{{ groupCounts[group] || 0 }}</em>
          </button>
        </div>
      </div>
      <div class="mp-filter-row">
        <span class="mp-filter-label">{{ t("models.filterProvider") }}</span>
        <div class="mp-chip-wrap">
          <button class="mp-chip" :class="{ active: !providerFilter }" type="button" @click="providerFilter = ''">
            {{ t("models.all") }}
          </button>
          <button
            v-for="item in visibleProviders"
            :key="'p-' + item.id"
            class="mp-chip"
            :class="{ active: providerFilter === item.id }"
            type="button"
            @click="providerFilter = item.id"
          >
            {{ item.name }} <em>{{ providerCounts[item.id] || 0 }}</em>
          </button>
        </div>
      </div>
      <div class="mp-filter-row">
        <span class="mp-filter-label">{{ t("models.filterTier") }}</span>
        <div class="mp-chip-wrap">
          <button class="mp-chip" :class="{ active: !tierFilter }" type="button" @click="tierFilter = ''">{{ t("models.all") }}</button>
          <button
            v-for="tier in tierOptions"
            :key="'t-' + tier"
            class="mp-chip"
            :class="{ active: tierFilter === tier }"
            type="button"
            @click="tierFilter = tierFilter === tier ? '' : tier"
          >
            {{ tier }}
          </button>
        </div>
      </div>
      <div class="mp-filter-row">
        <span class="mp-filter-label">{{ t("models.filterStatus") }}</span>
        <div class="mp-chip-wrap">
          <button class="mp-chip" :class="{ active: !statusFilter }" type="button" @click="statusFilter = ''">{{ t("models.all") }}</button>
          <button class="mp-chip" :class="{ active: statusFilter === 'on' }" type="button" @click="statusFilter = 'on'">{{ t("models.enabled") }}</button>
          <button class="mp-chip" :class="{ active: statusFilter === 'off' }" type="button" @click="statusFilter = 'off'">{{ t("models.disabled") }}</button>
        </div>
      </div>
      <div class="mp-filter-row" v-if="capOptions.length">
        <span class="mp-filter-label">{{ t("models.filterCapability") }}</span>
        <div class="mp-chip-wrap">
          <button class="mp-chip" :class="{ active: !capFilter }" type="button" @click="capFilter = ''">{{ t("models.all") }}</button>
          <button
            v-for="cap in capOptions"
            :key="'c-' + cap"
            class="mp-chip"
            :class="{ active: capFilter === cap }"
            type="button"
            @click="capFilter = capFilter === cap ? '' : cap"
          >
            {{ cap }}
          </button>
        </div>
      </div>
    </section>

    <div class="mp-result-bar">
      <span class="mp-count">{{ t("models.count", { total: models.length, shown: filteredModels.length }) }}</span>
      <div class="mp-result-actions">
        <button v-if="hasFilter" class="mp-btn-outline mp-btn-sm" type="button" @click="resetFilters">{{ t("models.reset") }}</button>
        <a class="mp-btn-outline mp-btn-sm" href="#providers">{{ t("models.providerSection") }}</a>
        <button class="mp-btn mp-btn-sm" type="button" @click="openAddModel">＋ {{ t("models.addModel") }}</button>
      </div>
    </div>
    <p v-if="note" class="mp-msg">{{ note }}</p>

    <p v-if="data && !filteredModels.length" class="mp-empty">{{ t("models.emptyFiltered") }}</p>
    <div v-else class="mp-grid">
      <article v-for="item in filteredModels" :key="item.id" class="mp-card" :class="{ off: !item.enabled }">
        <div class="mp-card-head">
          <span class="mp-logo" :title="providerName(item.provider)">{{ providerGlyph(item.provider) }}</span>
          <div class="mp-card-title">
            <strong :title="item.id">{{ item.name }}</strong>
            <span>{{ t("models.filterProvider") }}: {{ providerName(item.provider) }}</span>
          </div>
          <span v-if="item.custom" class="mp-custom">{{ t("models.custom") }}</span>
        </div>
        <p class="mp-desc" :title="item.summary || item.id">{{ item.summary || t("models.noDescription") }}</p>
        <div class="mp-tags">
          <span v-for="cap in (item.capabilities || []).slice(0, 4)" :key="'c-' + cap" class="mp-tag">{{ cap }}</span>
          <span v-for="tier in item.tiers || []" :key="'t-' + tier" class="mp-tag mp-tag-tier">{{ tier }}</span>
        </div>
        <div class="mp-price-block">
          <span class="mp-mode" :class="priceMode(item)">{{ priceModeLabel(item) }}</span>
          <div class="mp-price-line">
            <span>{{ t("models.priceLabel") }}:</span>
            <strong :title="item.price">{{ item.price || t("models.modePending") }}</strong>
          </div>
        </div>
        <div class="mp-card-foot">
          <span class="mp-state" :class="{ on: item.enabled }"><i></i>{{ item.enabled ? t("models.enabled") : t("models.disabled") }}</span>
          <div class="mp-card-actions">
            <button class="mp-btn-outline" type="button" @click="startEditModel(item)">{{ t("common.edit") }}</button>
            <button class="mp-btn-outline" type="button" @click="toggleModel(item)">{{ item.enabled ? t("common.disable") : t("common.enable") }}</button>
            <button class="mp-btn-danger" type="button" @click="removeModel(item.id)">{{ t("common.delete") }}</button>
          </div>
        </div>
      </article>
    </div>

    <section class="mp-providers" id="providers">
      <div class="mp-section-head">
        <div>
          <h2>{{ t("models.providerSection") }}</h2>
          <p class="mp-sub-left">{{ t("models.providerSectionHint") }}</p>
        </div>
      </div>
      <div class="mp-key-panel">
        <span class="mp-key-title">{{ t("models.keyFormTitle") }}</span>
        <div class="mp-key-form">
          <select v-model="provider" class="mp-input mp-select">
            <option v-for="item in visibleProviders" :key="item.id" :value="item.id">{{ item.name }}</option>
          </select>
          <input v-model="key" type="password" autocomplete="off" class="mp-input" :placeholder="t('models.keyPh')" @keyup.enter="saveKey" />
          <button class="mp-btn" type="button" @click="saveKey">{{ t("models.saveKey") }}</button>
          <button class="mp-btn-outline" type="button" @click="checkUnicom">{{ t("models.checkUnicom") }}</button>
        </div>
        <p v-if="checkText" class="mp-msg">{{ checkText }}</p>
      </div>

      <div class="mp-provider-grid">
        <article v-for="item in data?.providers || []" :key="item.id" class="mp-provider-card" :class="{ editing: editingProvider === item.id }">
          <div class="mp-provider-head">
            <span class="mp-logo">{{ providerGlyph(item.id) }}</span>
            <div class="mp-card-title">
              <template v-if="editingProvider === item.id">
                <input v-model="providerForm.name" class="mp-input mp-input-sm" :placeholder="item.name" />
              </template>
              <template v-else>
                <strong>{{ item.name }}</strong>
                <span>{{ item.id }}</span>
              </template>
            </div>
            <span class="mp-state" :class="{ on: item.enabled && !item.deleted }"><i></i>{{ item.deleted ? t("models.deleted") : item.enabled ? t("models.enabled") : t("models.disabled") }}</span>
          </div>

          <div class="mp-provider-url">
            <template v-if="editingProvider === item.id">
              <label class="mp-field-label">{{ t("models.baseUrl") }}</label>
              <input v-model="providerForm.base_url" class="mp-input mp-input-sm" :placeholder="item.base_url" />
            </template>
            <template v-else>
              <span class="mp-field-label">{{ t("models.baseUrl") }}</span>
              <code class="mp-url">{{ item.base_url }}</code>
            </template>
          </div>

          <div class="mp-keys">
            <span class="mp-field-label">{{ t("models.keys") }}</span>
            <div v-if="!item.keys_masked?.length" class="mp-no-key">{{ t("models.noKey") }}</div>
            <div v-for="(masked, index) in item.keys_masked || []" :key="item.id + '-key-' + index" class="mp-key-row">
              <code>{{ masked }}</code>
              <button class="mp-btn-danger mp-btn-xs" type="button" @click="removeKey(item.id, index)">{{ t("models.removeKey") }}</button>
            </div>
            <div class="mp-key-count">{{ t("models.keyCount", { n: item.key_count || 0 }) }}</div>
          </div>

          <div class="mp-card-actions mp-provider-actions">
            <template v-if="editingProvider === item.id">
              <button class="mp-btn mp-btn-sm" type="button" @click="saveProvider(item.id)">{{ t("common.save") }}</button>
              <button class="mp-btn-outline mp-btn-sm" type="button" @click="editingProvider = ''">{{ t("common.cancel") }}</button>
            </template>
            <template v-else>
              <button class="mp-btn-outline mp-btn-sm" type="button" @click="startEditProvider(item)">{{ t("common.edit") }}</button>
              <button class="mp-btn-outline mp-btn-sm" type="button" @click="toggleProvider(item)">{{ item.enabled ? t("common.disable") : t("common.enable") }}</button>
              <button class="mp-btn-danger mp-btn-sm" type="button" :disabled="item.deleted" @click="deleteProvider(item.id)">{{ t("common.delete") }}</button>
            </template>
          </div>
        </article>
      </div>
    </section>

    <div v-if="modalOpen" class="mp-modal-mask" @click.self="closeModal">
      <section class="mp-modal" role="dialog" aria-modal="true">
        <header class="mp-modal-head">
          <h3>{{ addingModel ? t("models.addModel") : t("models.editModel") }}</h3>
          <button class="mp-btn-outline mp-btn-sm" type="button" @click="closeModal">{{ t("common.cancel") }}</button>
        </header>
        <div class="mp-form-grid">
          <label v-if="addingModel" class="mp-field">
            <span>{{ t("models.modelId") }}</span>
            <input v-model="modelForm.id" class="mp-input" />
          </label>
          <label class="mp-field">
            <span>{{ t("models.modelName") }}</span>
            <input v-model="modelForm.name" class="mp-input" />
          </label>
          <label class="mp-field">
            <span>{{ t("models.provider") }}</span>
            <select v-model="modelForm.provider" class="mp-input mp-select">
              <option v-for="item in visibleProviders" :key="item.id" :value="item.id">{{ item.name }}</option>
            </select>
          </label>
          <label v-if="addingModel" class="mp-field">
            <span>{{ t("models.tiers") }}</span>
            <input v-model="modelForm.tiersText" class="mp-input" :placeholder="t('models.tiersPh')" />
          </label>
          <label class="mp-field">
            <span>{{ t("models.callId") }}</span>
            <input v-model="modelForm.call_id" class="mp-input" />
          </label>
          <label class="mp-field">
            <span>{{ t("models.capabilities") }}</span>
            <input v-model="modelForm.capabilitiesText" class="mp-input" :placeholder="t('models.capabilitiesPh')" />
          </label>
          <label v-if="editingModel" class="mp-field">
            <span>{{ t("models.tiers") }}</span>
            <input v-model="modelForm.tiersText" class="mp-input" :placeholder="t('models.tiersPh')" />
          </label>
          <label class="mp-field">
            <span>{{ t("models.price") }}</span>
            <input v-model="modelForm.price" class="mp-input" :placeholder="t('models.pricePh')" />
          </label>
          <label class="mp-field">
            <span>{{ t("models.priceSource") }}</span>
            <input v-model="modelForm.price_source" class="mp-input" />
          </label>
          <label class="mp-field">
            <span>{{ t("models.checked") }}</span>
            <input v-model="modelForm.checked" class="mp-input" />
          </label>
          <label class="mp-field mp-field-wide">
            <span>{{ t("models.summary") }}</span>
            <textarea v-model="modelForm.summary" class="mp-input" rows="2"></textarea>
          </label>
          <label class="mp-field mp-field-wide">
            <span>{{ t("models.strengths") }}</span>
            <input v-model="modelForm.strengths" class="mp-input" />
          </label>
        </div>
        <footer class="mp-modal-foot">
          <button class="mp-btn-outline" type="button" @click="closeModal">{{ t("common.cancel") }}</button>
          <button class="mp-btn" type="button" @click="submitModal">{{ t("common.save") }}</button>
        </footer>
      </section>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client";
import { t } from "../i18n";

type Provider = {
  id: string;
  name: string;
  base_url: string;
  has_key: boolean;
  key_count?: number;
  keys_masked: string[];
  enabled: boolean;
  deleted?: boolean;
};
type Model = {
  id: string;
  name: string;
  provider: string;
  capabilities: string[];
  tiers: string[];
  price: string;
  call_id: string;
  price_source?: string;
  checked?: string;
  summary?: string;
  strengths?: string;
  enabled: boolean;
  group?: string;
  custom?: boolean;
};
type Config = { providers: Provider[]; models: Model[]; capability_groups?: string[]; note?: string };

const PROVIDER_GLYPH: Record<string, string> = {
  unicom: "联",
  volcengine: "火",
  deepseek: "D",
  vidu: "V",
  openai: "O",
  anthropic: "A",
  google: "G",
};

const data = ref<Config | null>(null);
const provider = ref("unicom");
const key = ref("");
const checkText = ref("");
const note = ref("");
const editingProvider = ref("");
const providerForm = reactive({ name: "", base_url: "" });
const editingModel = ref("");
const addingModel = ref(false);
const modelForm = reactive({
  id: "",
  name: "",
  provider: "deepseek",
  call_id: "",
  capabilitiesText: "",
  tiersText: "试看档,成片档",
  group: "文本",
  price: "",
  price_source: "",
  checked: "",
  summary: "",
  strengths: "",
});

const query = ref("");
const groupFilter = ref("");
const providerFilter = ref("");
const tierFilter = ref("");
const statusFilter = ref("");
const capFilter = ref("");
const searchInput = ref<HTMLInputElement | null>(null);

const groups = computed(() => data.value?.capability_groups || ["文本", "图片", "视频", "语音", "向量", "3D", "翻译"]);
const visibleProviders = computed(() => (data.value?.providers || []).filter((item) => !item.deleted));
const models = computed(() => data.value?.models || []);
const modalOpen = computed(() => addingModel.value || editingModel.value !== "");

const groupCounts = computed(() => {
  const map: Record<string, number> = {};
  for (const item of models.value) {
    const group = item.group || groups.value[0];
    map[group] = (map[group] || 0) + 1;
  }
  return map;
});

const providerCounts = computed(() => {
  const map: Record<string, number> = {};
  for (const item of models.value) {
    map[item.provider] = (map[item.provider] || 0) + 1;
  }
  return map;
});

const tierOptions = computed(() => {
  const order = ["试看档", "成片档", "待核对"];
  const seen = new Set<string>();
  for (const item of models.value) {
    for (const tier of item.tiers || []) seen.add(tier);
  }
  return Array.from(seen).sort((a, b) => {
    const ai = order.indexOf(a);
    const bi = order.indexOf(b);
    if (ai === -1 && bi === -1) return a.localeCompare(b);
    if (ai === -1) return 1;
    if (bi === -1) return -1;
    return ai - bi;
  });
});

const capOptions = computed(() => {
  const counts = new Map<string, number>();
  for (const item of models.value) {
    for (const cap of item.capabilities || []) counts.set(cap, (counts.get(cap) || 0) + 1);
  }
  const sorted = Array.from(counts.entries())
    .sort((a, b) => b[1] - a[1])
    .map(([cap]) => cap);
  const top = sorted.filter((cap) => (counts.get(cap) || 0) >= 2).slice(0, 12);
  if (capFilter.value && !top.includes(capFilter.value)) top.push(capFilter.value);
  return top;
});

const hasFilter = computed(() =>
  Boolean(query.value.trim() || groupFilter.value || providerFilter.value || tierFilter.value || statusFilter.value || capFilter.value),
);

const filteredModels = computed(() => {
  const needle = query.value.trim().toLowerCase();
  const groupOrder = groups.value;
  const rows = models.value.filter((item) => {
    if (groupFilter.value && (item.group || groupOrder[0]) !== groupFilter.value) return false;
    if (providerFilter.value && item.provider !== providerFilter.value) return false;
    if (tierFilter.value && !(item.tiers || []).includes(tierFilter.value)) return false;
    if (statusFilter.value === "on" && !item.enabled) return false;
    if (statusFilter.value === "off" && item.enabled) return false;
    if (capFilter.value && !(item.capabilities || []).includes(capFilter.value)) return false;
    if (needle) {
      const haystack = [
        item.name,
        item.id,
        item.call_id,
        providerName(item.provider),
        item.summary || "",
        item.strengths || "",
        item.price || "",
        ...(item.capabilities || []),
        ...(item.tiers || []),
      ]
        .join(" ")
        .toLowerCase();
      if (!haystack.includes(needle)) return false;
    }
    return true;
  });
  return rows.sort((a, b) => {
    const ga = groupOrder.indexOf(a.group || groupOrder[0]);
    const gb = groupOrder.indexOf(b.group || groupOrder[0]);
    const gDiff = (ga === -1 ? 99 : ga) - (gb === -1 ? 99 : gb);
    if (gDiff !== 0) return gDiff;
    if (a.enabled !== b.enabled) return a.enabled ? -1 : 1;
    return a.name.localeCompare(b.name);
  });
});

function resetFilters() {
  query.value = "";
  groupFilter.value = "";
  providerFilter.value = "";
  tierFilter.value = "";
  statusFilter.value = "";
  capFilter.value = "";
}

function focusSearch() {
  searchInput.value?.focus();
}

function providerGlyph(id: string) {
  return PROVIDER_GLYPH[id] || (id || "?").slice(0, 2).toUpperCase();
}

function priceMode(item: Model) {
  const price = item.price || "";
  if (price.includes("动态")) return "dynamic";
  if (!price || price.includes("待核对")) return "pending";
  return "usage";
}

function priceModeLabel(item: Model) {
  const map: Record<string, string> = { usage: "models.modeUsage", dynamic: "models.modeDynamic", pending: "models.modePending" };
  return t(map[priceMode(item)]);
}

function groupLabel(group: string) {
  const key = `models.group.${group}`;
  const value = t(key);
  return value === key ? group : value;
}

function providerName(id: string) {
  return data.value?.providers.find((item) => item.id === id)?.name || id;
}

async function load() {
  data.value = await api<Config>("/api/models");
}

async function saveKey() {
  note.value = "";
  try {
    data.value = await api<Config>("/api/models/key", {
      method: "POST",
      body: JSON.stringify({ provider: provider.value, key: key.value }),
    });
    key.value = "";
    note.value = t("models.keySaved");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("models.saveFailed");
  }
}

async function removeKey(providerId: string, index: number) {
  if (!window.confirm(t("models.removeKeyConfirm"))) return;
  try {
    data.value = await api<Config>(`/api/models/providers/${encodeURIComponent(providerId)}/keys/${index}`, { method: "DELETE" });
    note.value = t("models.keyRemoved");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("models.saveFailed");
  }
}

function startEditProvider(item: Provider) {
  editingProvider.value = item.id;
  providerForm.name = item.name;
  providerForm.base_url = item.base_url;
}

async function saveProvider(providerId: string) {
  try {
    data.value = await api<Config>(`/api/models/providers/${encodeURIComponent(providerId)}`, {
      method: "POST",
      body: JSON.stringify({ name: providerForm.name, base_url: providerForm.base_url }),
    });
    editingProvider.value = "";
    note.value = t("models.providerSaved");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("models.saveFailed");
  }
}

async function toggleProvider(item: Provider) {
  try {
    data.value = await api<Config>(`/api/models/providers/${encodeURIComponent(item.id)}`, {
      method: "POST",
      body: JSON.stringify({ enabled: !item.enabled }),
    });
    note.value = t("models.providerSaved");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("models.saveFailed");
  }
}

async function deleteProvider(providerId: string) {
  if (!window.confirm(t("models.deleteProviderConfirm"))) return;
  try {
    data.value = await api<Config>(`/api/models/providers/${encodeURIComponent(providerId)}`, { method: "DELETE" });
    note.value = t("models.providerDeleted");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("models.saveFailed");
  }
}

function fillModelForm(item: Model) {
  modelForm.id = item.id;
  modelForm.name = item.name;
  modelForm.provider = item.provider;
  modelForm.call_id = item.call_id || "";
  modelForm.capabilitiesText = (item.capabilities || []).join("，");
  modelForm.tiersText = (item.tiers || []).join("，");
  modelForm.group = item.group || groups.value[0];
  modelForm.price = item.price || "";
  modelForm.price_source = item.price_source || "";
  modelForm.checked = item.checked || "";
  modelForm.summary = item.summary || "";
  modelForm.strengths = item.strengths || "";
}

function startEditModel(item: Model) {
  editingModel.value = item.id;
  addingModel.value = false;
  fillModelForm(item);
}

function openAddModel() {
  addingModel.value = true;
  editingModel.value = "";
  modelForm.id = "";
  modelForm.name = "";
  modelForm.provider = visibleProviders.value[0]?.id || "deepseek";
  modelForm.call_id = "";
  modelForm.capabilitiesText = "文本推理";
  modelForm.tiersText = "试看档，成片档";
  modelForm.group = "文本";
  modelForm.price = "待核对";
  modelForm.price_source = "";
  modelForm.checked = "";
  modelForm.summary = "";
  modelForm.strengths = "";
}

function closeModal() {
  addingModel.value = false;
  editingModel.value = "";
}

async function submitModal() {
  if (addingModel.value) {
    await submitAddModel();
    return;
  }
  await saveModelEdit();
}

async function submitAddModel() {
  try {
    data.value = await api<Config>("/api/models/custom", {
      method: "POST",
      body: JSON.stringify({
        id: modelForm.id,
        name: modelForm.name,
        provider: modelForm.provider,
        call_id: modelForm.call_id,
        capabilities: modelForm.capabilitiesText,
        tiers: modelForm.tiersText,
        price: modelForm.price,
        price_source: modelForm.price_source,
        checked: modelForm.checked,
        summary: modelForm.summary,
        strengths: modelForm.strengths,
      }),
    });
    addingModel.value = false;
    note.value = t("models.modelSaved");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("models.saveFailed");
  }
}

async function saveModelEdit() {
  try {
    data.value = await api<Config>(`/api/models/${encodeURIComponent(editingModel.value)}`, {
      method: "POST",
      body: JSON.stringify({
        name: modelForm.name,
        provider: modelForm.provider,
        call_id: modelForm.call_id,
        capabilities: modelForm.capabilitiesText,
        tiers: modelForm.tiersText,
        price: modelForm.price,
        price_source: modelForm.price_source,
        checked: modelForm.checked,
        summary: modelForm.summary,
        strengths: modelForm.strengths,
      }),
    });
    editingModel.value = "";
    note.value = t("models.modelSaved");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("models.saveFailed");
  }
}

async function toggleModel(item: Model) {
  try {
    data.value = await api<Config>(`/api/models/${encodeURIComponent(item.id)}`, {
      method: "POST",
      body: JSON.stringify({ enabled: !item.enabled }),
    });
    note.value = t("models.modelSaved");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("models.saveFailed");
  }
}

async function removeModel(modelId: string) {
  if (!window.confirm(t("models.deleteModelConfirm"))) return;
  try {
    data.value = await api<Config>(`/api/models/${encodeURIComponent(modelId)}`, { method: "DELETE" });
    note.value = t("models.modelDeleted");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("models.saveFailed");
  }
}

async function checkUnicom() {
  try {
    const result = await api<{ text: { ok: boolean; reason?: string }; video: { ok: boolean; reason?: string } }>("/api/unicom/check", { method: "POST" });
    checkText.value = t("models.unicomResult", {
      text: result.text.ok ? t("models.passed") : String(result.text.reason || ""),
      video: result.video.ok ? t("models.submitted") : String(result.video.reason || ""),
    });
  } catch (err) {
    checkText.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

onMounted(load);
</script>

<style scoped>
.models-page {
  --mp-purple: #6d4df6;
  --mp-purple-dark: #5636e0;
  --mp-purple-soft: #f1edff;
  --mp-purple-border: #e6dfff;
  --mp-ink: #2a2140;
  --mp-ink-2: #5a5372;
  --mp-muted: #8e89a3;
  --mp-line: #ece8f7;
  padding-top: 18px;
}

/* 顶部渐变搜索区 */
.mp-hero {
  position: relative;
  overflow: hidden;
  text-align: center;
  padding: 34px 24px 28px;
  margin-bottom: 16px;
  border-radius: 22px;
  border: 1px solid #ece4ff;
  background:
    radial-gradient(520px 220px at 12% 0%, rgba(124, 92, 255, 0.16), transparent 68%),
    radial-gradient(520px 240px at 88% 8%, rgba(168, 139, 250, 0.18), transparent 70%),
    linear-gradient(180deg, #f5f1ff 0%, #faf8ff 62%, #ffffff 100%);
  box-shadow: 0 10px 30px rgba(109, 77, 246, 0.08);
}
.mp-hero::after {
  content: "";
  position: absolute;
  left: 50%;
  bottom: -120px;
  width: 620px;
  height: 220px;
  transform: translateX(-50%);
  background: radial-gradient(closest-side, rgba(109, 77, 246, 0.14), transparent);
  pointer-events: none;
}
.mp-hero-badge {
  display: inline-flex;
  align-items: center;
  padding: 3px 12px;
  border-radius: 999px;
  border: 1px solid var(--mp-purple-border);
  background: rgba(255, 255, 255, 0.72);
  color: var(--mp-purple);
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.12em;
}
.mp-title {
  margin: 10px 0 6px;
  font-size: 40px;
  font-weight: 800;
  letter-spacing: 0.04em;
  line-height: 1.2;
  background: linear-gradient(92deg, #4b2ee6 0%, #7c5cff 48%, #a78bfa 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.mp-sub {
  margin: 0 auto 18px;
  max-width: 680px;
  color: var(--mp-muted);
  font-size: 13px;
}
.mp-search {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  max-width: 760px;
  margin: 0 auto;
  padding: 5px 6px 5px 16px;
  border-radius: 14px;
  background: #fff;
  border: 1px solid #e3dcfb;
  box-shadow: 0 10px 26px rgba(109, 77, 246, 0.12);
}
.mp-search:focus-within {
  border-color: #b9a6ff;
  box-shadow: 0 0 0 3px rgba(109, 77, 246, 0.14), 0 12px 28px rgba(109, 77, 246, 0.14);
}
.mp-search-icon {
  display: inline-flex;
  color: #a39dbb;
  flex-shrink: 0;
}
.models-page .mp-search-input {
  flex: 1 1 auto;
  min-width: 0;
  border: 0;
  background: transparent;
  box-shadow: none;
  padding: 9px 4px;
  font-size: 13.5px;
  color: var(--mp-ink);
}
.models-page .mp-search-input:focus {
  box-shadow: none;
  border: 0;
}
.models-page .mp-search-btn {
  flex-shrink: 0;
  padding: 9px 24px;
  border-radius: 10px;
  background: linear-gradient(135deg, #7c5cff 0%, #5b3df5 100%);
  color: #fff;
  font-size: 13.5px;
  font-weight: 600;
  border: 0;
  box-shadow: 0 6px 14px rgba(91, 61, 245, 0.28);
}
.models-page .mp-search-btn:hover:not(:disabled) {
  background: linear-gradient(135deg, #6d4df6 0%, #4b2ee0 100%);
  box-shadow: 0 8px 18px rgba(91, 61, 245, 0.34);
}
.mp-note {
  margin: 12px auto 0;
  max-width: 760px;
  color: var(--mp-muted);
  font-size: 12px;
}

/* 筛选条件 */
.mp-filters {
  display: grid;
  gap: 10px;
  padding: 16px 20px;
  margin-bottom: 14px;
  border-radius: 16px;
  background: #fff;
  border: 1px solid var(--mp-line);
  box-shadow: 0 4px 16px rgba(109, 77, 246, 0.05);
}
.mp-filter-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 2px 0;
}
.mp-filter-label {
  flex: 0 0 auto;
  min-width: 64px;
  padding-top: 4px;
  font-size: 12px;
  font-weight: 600;
  color: var(--mp-muted);
  letter-spacing: 0.02em;
}
.mp-chip-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  flex: 1 1 auto;
}
.models-page .mp-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 12px;
  border-radius: 999px;
  border: 1px solid transparent;
  background: var(--mp-purple-soft);
  color: #6a6385;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.7;
  box-shadow: none;
  transition: background-color 0.16s ease, color 0.16s ease;
}
.models-page .mp-chip em {
  font-style: normal;
  font-size: 10.5px;
  opacity: 0.7;
}
.models-page .mp-chip:hover:not(:disabled) {
  background: #e7e0ff;
  color: var(--mp-purple-dark);
  box-shadow: none;
  transform: none;
}
.models-page .mp-chip.active {
  background: linear-gradient(135deg, #7c5cff 0%, #5b3df5 100%);
  color: #fff;
  box-shadow: 0 4px 10px rgba(91, 61, 245, 0.25);
}

/* 结果条 */
.mp-result-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin: 0 2px 12px;
}
.mp-count {
  color: var(--mp-muted);
  font-size: 12.5px;
}
.mp-result-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.mp-msg {
  margin: 0 2px 12px;
  padding: 8px 12px;
  border-radius: 10px;
  background: #f2efff;
  border: 1px solid #e3dcfb;
  color: #5b45c9;
  font-size: 12.5px;
}

/* 通用按钮（紫色主题） */
.models-page .mp-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  background: linear-gradient(135deg, #7c5cff 0%, #5b3df5 100%);
  color: #fff;
  border: 0;
  border-radius: 9px;
  padding: 8px 16px;
  font-size: 13px;
  font-weight: 600;
  box-shadow: 0 5px 12px rgba(91, 61, 245, 0.22);
}
.models-page .mp-btn:hover:not(:disabled) {
  background: linear-gradient(135deg, #6d4df6 0%, #4b2ee0 100%);
  box-shadow: 0 7px 16px rgba(91, 61, 245, 0.3);
}
.models-page .mp-btn-outline {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #fff;
  color: var(--mp-ink-2);
  border: 1px solid #ddd6f5;
  border-radius: 9px;
  padding: 7px 14px;
  font-size: 13px;
  font-weight: 500;
  box-shadow: none;
  text-decoration: none;
}
.models-page .mp-btn-outline:hover:not(:disabled) {
  background: var(--mp-purple-soft);
  color: var(--mp-purple-dark);
  border-color: #c9bbfb;
  box-shadow: none;
}
.models-page .mp-btn-danger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #fff;
  color: #c4456a;
  border: 1px solid #f3d3de;
  border-radius: 9px;
  padding: 7px 12px;
  font-size: 13px;
  font-weight: 500;
  box-shadow: none;
}
.models-page .mp-btn-danger:hover:not(:disabled) {
  background: #fdf0f4;
  color: #a83155;
  border-color: #efbccd;
  box-shadow: none;
}
.models-page .mp-btn-sm {
  padding: 5px 12px;
  font-size: 12px;
  border-radius: 8px;
}
.models-page .mp-btn-xs {
  padding: 2px 8px;
  font-size: 11px;
  border-radius: 6px;
}

/* 模型卡片 */
.mp-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(256px, 1fr));
  gap: 14px;
  margin-bottom: 24px;
}
.mp-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px 16px 14px;
  border-radius: 16px;
  background: #fff;
  border: 1px solid var(--mp-line);
  box-shadow: 0 4px 14px rgba(67, 43, 150, 0.05);
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}
.mp-card:hover {
  transform: translateY(-2px);
  border-color: #d9cffb;
  box-shadow: 0 12px 28px rgba(109, 77, 246, 0.12);
}
.mp-card.off {
  background: #fbfaff;
  border-style: dashed;
}
.mp-card.off .mp-card-head,
.mp-card.off .mp-desc,
.mp-card.off .mp-tags,
.mp-card.off .mp-price-block {
  opacity: 0.62;
}
.mp-card-head {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}
.mp-logo {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 10px;
  background: linear-gradient(145deg, #f4f0ff, #e8e0ff);
  border: 1px solid #e1d8ff;
  color: #5b3df5;
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 0;
}
.mp-card-title {
  display: grid;
  min-width: 0;
  gap: 1px;
}
.mp-card-title strong {
  font-size: 14.5px;
  font-weight: 700;
  color: var(--mp-ink);
  line-height: 1.35;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mp-card-title span {
  font-size: 11.5px;
  color: var(--mp-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mp-custom {
  flex-shrink: 0;
  margin-left: auto;
  padding: 1px 7px;
  border-radius: 999px;
  background: #eef7f1;
  color: #2f8a5c;
  font-size: 10.5px;
  font-weight: 600;
}
.mp-desc {
  margin: 0;
  color: #6f6a86;
  font-size: 12.5px;
  line-height: 1.55;
  min-height: 2.9em;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.mp-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  min-height: 22px;
}
.mp-tag {
  padding: 1px 8px;
  border-radius: 6px;
  background: #f4f2fb;
  color: #716b8a;
  font-size: 11px;
  line-height: 1.7;
}
.mp-tag-tier {
  background: #f0ecff;
  color: #6a4ee0;
}
.mp-price-block {
  display: grid;
  gap: 6px;
  padding-top: 2px;
}
.mp-mode {
  justify-self: start;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.7;
}
.mp-mode.usage {
  background: #e9f7ef;
  color: #2f9a5e;
}
.mp-mode.dynamic {
  background: #fff1e0;
  color: #cf7a22;
}
.mp-mode.pending {
  background: #f3f1f8;
  color: #8e89a3;
}
.mp-price-line {
  display: flex;
  align-items: baseline;
  gap: 5px;
  font-size: 11.5px;
  line-height: 1.5;
}
.mp-price-line span {
  flex-shrink: 0;
  color: #9a95ad;
}
.mp-price-line strong {
  color: #3c3552;
  font-size: 12px;
  font-weight: 600;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.mp-card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: auto;
  padding-top: 10px;
  border-top: 1px dashed var(--mp-line);
}
.mp-state {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  color: var(--mp-muted);
  white-space: nowrap;
}
.mp-state i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #c9c4d8;
}
.mp-state.on {
  color: #2f9a5e;
}
.mp-state.on i {
  background: #34b06b;
  box-shadow: 0 0 0 3px rgba(52, 176, 107, 0.16);
}
.mp-card-actions {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
}
.mp-empty {
  padding: 40px 20px;
  margin-bottom: 24px;
  text-align: center;
  color: var(--mp-muted);
  border: 1px dashed #d9d1f3;
  border-radius: 16px;
  background: #faf8ff;
}
.mp-empty + .mp-grid {
  display: none;
}

/* 服务商与密钥 */
.mp-providers {
  padding: 22px 22px 20px;
  border-radius: 18px;
  background: #fff;
  border: 1px solid var(--mp-line);
  box-shadow: 0 6px 20px rgba(109, 77, 246, 0.06);
  scroll-margin-top: 120px;
}
.mp-section-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}
.mp-section-head h2 {
  margin: 0 0 4px;
  font-size: 18px;
  color: var(--mp-ink);
}
.mp-sub-left {
  margin: 0;
  color: var(--mp-muted);
  font-size: 12.5px;
}
.mp-key-panel {
  padding: 14px 16px;
  margin-bottom: 16px;
  border-radius: 14px;
  background: linear-gradient(180deg, #f7f4ff, #fbfaff);
  border: 1px solid #e8e1ff;
}
.mp-key-title {
  display: block;
  margin-bottom: 8px;
  color: var(--mp-purple-dark);
  font-size: 12.5px;
  font-weight: 700;
}
.mp-key-form {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.mp-key-form .mp-select {
  max-width: 180px;
}
.mp-key-form .mp-input:not(.mp-select) {
  flex: 1 1 240px;
  max-width: 360px;
}
.models-page .mp-input {
  padding: 8px 12px;
  border: 1px solid #ddd6f5;
  border-radius: 9px;
  background: #fff;
  color: var(--mp-ink);
  font-size: 13px;
  box-shadow: none;
}
.models-page .mp-input:focus {
  outline: none;
  border-color: #9c83ff;
  box-shadow: 0 0 0 3px rgba(109, 77, 246, 0.14);
}
.models-page .mp-input-sm {
  padding: 5px 9px;
  font-size: 12px;
  border-radius: 8px;
}
.models-page .mp-select {
  cursor: pointer;
}
.mp-provider-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 12px;
}
.mp-provider-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  border-radius: 14px;
  background: #fcfbff;
  border: 1px solid var(--mp-line);
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
.mp-provider-card:hover,
.mp-provider-card.editing {
  border-color: #d5c9fb;
  box-shadow: 0 8px 20px rgba(109, 77, 246, 0.08);
}
.mp-provider-head {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.mp-provider-head .mp-state {
  margin-left: auto;
  flex-shrink: 0;
}
.mp-provider-url,
.mp-keys {
  display: grid;
  gap: 4px;
  font-size: 12px;
}
.mp-field-label {
  color: var(--mp-muted);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.02em;
}
.mp-url {
  display: block;
  padding: 4px 8px;
  border-radius: 7px;
  background: #fff;
  border: 1px solid var(--mp-line);
  color: var(--mp-ink-2);
  font-size: 11.5px;
  overflow-wrap: anywhere;
}
.mp-no-key {
  color: var(--mp-muted);
  font-size: 12px;
}
.mp-key-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 8px;
  border-radius: 7px;
  background: #fff;
  border: 1px solid var(--mp-line);
}
.mp-key-row code {
  background: transparent;
  padding: 0;
  color: var(--mp-ink-2);
  font-size: 11.5px;
  overflow-wrap: anywhere;
}
.mp-key-count {
  color: var(--mp-muted);
  font-size: 11px;
}
.mp-provider-actions {
  justify-content: flex-end;
  padding-top: 8px;
  border-top: 1px dashed var(--mp-line);
}

/* 编辑 / 添加模型弹窗 */
.mp-modal-mask {
  position: fixed;
  inset: 0;
  z-index: 70;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 7vh 16px;
  overflow: auto;
  background: rgba(28, 18, 60, 0.38);
  backdrop-filter: blur(5px);
}
.mp-modal {
  width: min(680px, 100%);
  padding: 20px 22px;
  border-radius: 18px;
  background: #fff;
  border: 1px solid var(--mp-line);
  box-shadow: 0 24px 60px rgba(38, 20, 96, 0.25);
  animation: mp-pop 0.24s ease both;
}
@keyframes mp-pop {
  from { opacity: 0; transform: translateY(10px) scale(0.99); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
.mp-modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--mp-line);
}
.mp-modal-head h3 {
  margin: 0;
  color: var(--mp-ink);
  font-size: 16px;
}
.mp-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 14px;
}
.mp-field {
  display: grid;
  gap: 4px;
  margin: 0;
  font-size: 12px;
  font-weight: 600;
  color: var(--mp-ink-2);
}
.mp-field-wide {
  grid-column: 1 / -1;
}
.mp-modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px dashed var(--mp-line);
}

@media (max-width: 760px) {
  .mp-hero { padding: 26px 14px 20px; border-radius: 18px; }
  .mp-title { font-size: 30px; }
  .mp-filters { padding: 12px 14px; }
  .mp-filter-row { flex-direction: column; gap: 4px; }
  .mp-filter-label { padding-top: 0; }
  .mp-grid { grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); }
  .mp-form-grid { grid-template-columns: 1fr; }
  .mp-providers { padding: 16px 14px; }
  .mp-key-form .mp-input:not(.mp-select) { max-width: none; }
}
</style>
