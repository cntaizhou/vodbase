<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>{{ t("models.title") }}</h1>
        <p class="muted">{{ t("models.lead") }}</p>
      </div>
    </div>
    <section class="card">
      <p class="muted">{{ data?.note || "" }}</p>
      <div class="toolbar">
        <select v-model="provider">
          <option v-for="item in visibleProviders" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select>
        <input v-model="key" type="password" :placeholder="t('models.keyPh')" />
        <button @click="saveKey">{{ t("models.saveKey") }}</button>
        <button class="secondary" @click="checkUnicom">{{ t("models.checkUnicom") }}</button>
      </div>
      <p v-if="checkText" class="muted">{{ checkText }}</p>
      <p v-if="note" class="muted">{{ note }}</p>
    </section>

    <section class="card">
      <h2>{{ t("models.providers") }}</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{{ t("models.name") }}</th>
              <th>{{ t("models.baseUrl") }}</th>
              <th>{{ t("models.keys") }}</th>
              <th>{{ t("models.status") }}</th>
              <th>{{ t("models.actions") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in data?.providers || []" :key="item.id">
              <td>
                <template v-if="editingProvider === item.id">
                  <input v-model="providerForm.name" :placeholder="item.name" style="max-width: 160px" />
                </template>
                <template v-else>
                  <strong>{{ item.name }}</strong>
                  <div class="muted">{{ item.id }}</div>
                  <span v-if="item.deleted" class="status-pill wait">{{ t("models.deleted") }}</span>
                </template>
              </td>
              <td>
                <template v-if="editingProvider === item.id">
                  <input v-model="providerForm.base_url" :placeholder="item.base_url" style="max-width: 280px" />
                </template>
                <template v-else>{{ item.base_url }}</template>
              </td>
              <td>
                <div v-if="!item.keys_masked?.length" class="muted">{{ t("models.noKey") }}</div>
                <div v-for="(masked, index) in item.keys_masked || []" :key="item.id + '-key-' + index" class="row" style="justify-content: space-between; gap: 8px">
                  <span class="muted">{{ masked }}</span>
                  <button class="secondary" type="button" @click="removeKey(item.id, index)">{{ t("models.removeKey") }}</button>
                </div>
                <div class="muted">{{ t("models.keyCount", { n: item.key_count || 0 }) }}</div>
              </td>
              <td>
                <span class="status-pill" :class="item.enabled ? 'ok' : 'wait'">{{ item.enabled ? t("models.enabled") : t("models.disabled") }}</span>
              </td>
              <td>
                <div class="row" style="gap: 6px; flex-wrap: wrap">
                  <template v-if="editingProvider === item.id">
                    <button class="secondary" type="button" @click="saveProvider(item.id)">{{ t("common.save") }}</button>
                    <button class="secondary" type="button" @click="editingProvider = ''">{{ t("common.cancel") }}</button>
                  </template>
                  <template v-else>
                    <button class="secondary" type="button" @click="startEditProvider(item)">{{ t("common.edit") }}</button>
                    <button class="secondary" type="button" @click="toggleProvider(item)">{{ item.enabled ? t("common.disable") : t("common.enable") }}</button>
                    <button class="secondary" type="button" :disabled="item.deleted" @click="deleteProvider(item.id)">{{ t("common.delete") }}</button>
                  </template>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card">
      <div class="row" style="justify-content: space-between">
        <h2>{{ t("models.models") }}</h2>
        <button class="secondary" type="button" @click="openAddModel">{{ t("models.addModel") }}</button>
      </div>
      <p class="muted">{{ t("models.groupHint") }}</p>
      <div v-if="addingModel" class="card" style="padding: 12px">
        <h3>{{ t("models.addModel") }}</h3>
        <div class="row" style="flex-wrap: wrap">
          <input v-model="modelForm.id" :placeholder="t('models.modelId')" style="max-width: 180px" />
          <input v-model="modelForm.name" :placeholder="t('models.modelName')" style="max-width: 180px" />
          <select v-model="modelForm.provider" style="max-width: 180px">
            <option v-for="item in visibleProviders" :key="item.id" :value="item.id">{{ item.name }}</option>
          </select>
          <input v-model="modelForm.call_id" :placeholder="t('models.callId')" style="max-width: 180px" />
        </div>
        <div class="row" style="flex-wrap: wrap; margin-top: 8px">
          <input v-model="modelForm.capabilitiesText" :placeholder="t('models.capabilitiesPh')" style="max-width: 220px" />
          <input v-model="modelForm.tiersText" :placeholder="t('models.tiersPh')" style="max-width: 180px" />
          <select v-model="modelForm.group" style="max-width: 140px">
            <option v-for="group in groups" :key="group" :value="group">{{ groupLabel(group) }}</option>
          </select>
          <input v-model="modelForm.price" :placeholder="t('models.pricePh')" style="max-width: 220px" />
        </div>
        <div class="row" style="margin-top: 8px">
          <button class="secondary" type="button" @click="submitAddModel">{{ t("common.save") }}</button>
          <button class="secondary" type="button" @click="addingModel = false">{{ t("common.cancel") }}</button>
        </div>
      </div>
      <div v-for="group in groups" :key="group" class="card" style="margin-top: 12px">
        <h3>{{ groupLabel(group) }}（{{ groupedModels[group]?.length || 0 }}）</h3>
        <p v-if="!groupedModels[group]?.length" class="muted">{{ t("models.groupEmpty") }}</p>
        <div v-else class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{{ t("models.name") }}</th>
                <th>{{ t("models.provider") }}</th>
                <th>{{ t("models.capabilities") }}</th>
                <th>{{ t("models.tiers") }}</th>
                <th>{{ t("models.price") }}</th>
                <th>{{ t("models.callId") }}</th>
                <th>{{ t("models.status") }}</th>
                <th>{{ t("models.actions") }}</th>
              </tr>
            </thead>
            <tbody>
              <template v-for="item in groupedModels[group]" :key="item.id">
                <tr>
                  <td>
                    <strong>{{ item.name }}</strong>
                    <div class="muted">{{ item.id }}<span v-if="item.custom"> · {{ t("models.custom") }}</span></div>
                  </td>
                  <td>{{ providerName(item.provider) }}</td>
                  <td>{{ (item.capabilities || []).join("、") }}</td>
                  <td>{{ (item.tiers || []).join("、") }}</td>
                  <td>{{ item.price || "待核对" }}</td>
                  <td>{{ item.call_id || "待核对" }}</td>
                  <td>
                    <span class="status-pill" :class="item.enabled ? 'ok' : 'wait'">{{ item.enabled ? t("models.enabled") : t("models.disabled") }}</span>
                  </td>
                  <td>
                    <div class="row" style="gap: 6px; flex-wrap: wrap">
                      <button class="secondary" type="button" @click="toggleModel(item)">{{ item.enabled ? t("common.disable") : t("common.enable") }}</button>
                      <button class="secondary" type="button" @click="startEditModel(item)">{{ t("common.edit") }}</button>
                      <button class="secondary" type="button" @click="removeModel(item.id)">{{ t("common.delete") }}</button>
                    </div>
                  </td>
                </tr>
                <tr v-if="editingModel === item.id">
                  <td colspan="8">
                    <div class="row" style="flex-wrap: wrap">
                      <input v-model="modelForm.name" :placeholder="t('models.modelName')" style="max-width: 180px" />
                      <select v-model="modelForm.provider" style="max-width: 170px">
                        <option v-for="providerItem in visibleProviders" :key="providerItem.id" :value="providerItem.id">{{ providerItem.name }}</option>
                      </select>
                      <input v-model="modelForm.call_id" :placeholder="t('models.callId')" style="max-width: 180px" />
                      <input v-model="modelForm.capabilitiesText" :placeholder="t('models.capabilitiesPh')" style="max-width: 220px" />
                      <input v-model="modelForm.tiersText" :placeholder="t('models.tiersPh')" style="max-width: 180px" />
                      <input v-model="modelForm.price" :placeholder="t('models.pricePh')" style="max-width: 220px" />
                      <input v-model="modelForm.price_source" :placeholder="t('models.priceSource')" style="max-width: 220px" />
                      <input v-model="modelForm.checked" :placeholder="t('models.checked')" style="max-width: 140px" />
                      <input v-model="modelForm.summary" :placeholder="t('models.summary')" style="max-width: 240px" />
                      <input v-model="modelForm.strengths" :placeholder="t('models.strengths')" style="max-width: 200px" />
                    </div>
                    <div class="row" style="margin-top: 8px">
                      <button class="secondary" type="button" @click="saveModelEdit">{{ t("common.save") }}</button>
                      <button class="secondary" type="button" @click="editingModel = ''">{{ t("common.cancel") }}</button>
                    </div>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
      </div>
    </section>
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

const groups = computed(() => data.value?.capability_groups || ["文本", "图片", "视频", "语音", "向量", "3D", "翻译"]);
const visibleProviders = computed(() => (data.value?.providers || []).filter((item) => !item.deleted));
const groupedModels = computed(() => {
  const map: Record<string, Model[]> = {};
  for (const group of groups.value) map[group] = [];
  for (const item of data.value?.models || []) {
    const group = item.group || groups.value[0];
    if (!map[group]) map[group] = [];
    map[group].push(item);
  }
  return map;
});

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
