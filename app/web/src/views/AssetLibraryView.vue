<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>{{ t("assetLib.title") }}</h1>
        <p class="muted">{{ t("assetLib.lead") }}</p>
      </div>
    </div>
    <section class="card">
      <div class="toolbar">
        <t-select :placeholder="t('assetLib.allSections')"  v-model="category" style="max-width: 160px">
          <t-option value="">{{ t("assetLib.allSections") }}</t-option>
          <t-option value="brand">{{ t("assetLib.brand") }}</t-option>
          <t-option value="material">{{ t("assetLib.material") }}</t-option>
        </t-select>
        <t-select :placeholder="t('assetLib.allKinds')"  v-model="kind" style="max-width: 160px">
          <t-option value="">{{ t("assetLib.allKinds") }}</t-option>
          <t-option v-for="item in kindOptions" :key="item.id" :value="item.id">{{ item.name }}</t-option>
        </t-select>
        <t-select :placeholder="t('assetLib.allClients')"  v-model="client" style="max-width: 200px">
          <t-option value="">{{ t("assetLib.allClients") }}</t-option>
          <t-option v-for="item in groupNames" :key="item" :value="item">{{ item }}</t-option>
        </t-select>
        <t-input v-model="query" :placeholder="t('assetLib.searchPh')" style="max-width: 220px" />
        <t-button theme="default" variant="outline" type="button" @click="load">{{ t("common.refresh") }}</t-button>
      </div>
      <p v-if="note" class="muted">{{ note }}</p>
      <div v-if="!items.length" class="empty-note">{{ t("assetLib.empty") }}</div>
      <div class="style-grid">
        <article v-for="item in items" :key="item.id" class="style-card">
          <template v-if="item.url && isImage(item.url)">
            <img :src="item.url" :alt="item.name" class="style-preview" />
          </template>
          <template v-else-if="item.url && isAudio(item.url)">
            <audio :src="item.url" controls style="width: 100%" />
          </template>
          <template v-else-if="item.value?.startsWith('#')">
            <div class="style-preview" :style="{ background: item.value }"></div>
          </template>
          <template v-else>
            <div class="style-preview style-preview-text">{{ item.value || item.name }}</div>
          </template>
          <div class="row" style="justify-content: space-between">
            <strong>{{ item.name }}</strong>
            <span class="muted">{{ item.category_label }}<span v-if="item.client"> · {{ item.client }}</span><span v-if="item.readonly"> · {{ t("assetLib.readonly") }}</span></span>
          </div>
          <div v-if="item.value && !item.value.startsWith('#')" class="muted">{{ item.value }}</div>
          <div v-if="item.note" class="muted">{{ item.note }}</div>
          <div class="row" style="gap: 6px; margin-top: 4px">
            <span v-for="t in item.tags || []" :key="t" class="status-pill">{{ t }}</span>
          </div>
          <div v-if="!item.readonly" class="row" style="margin-top: 8px">
            <t-button theme="default" variant="outline" type="button" @click="remove(item.id)">{{ t("common.delete") }}</t-button>
          </div>
        </article>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("assetLib.addTitle") }}</h2>
      <div class="row">
        <div>
          <label>{{ t("assetLib.section") }}</label>
          <t-select v-model="form.category">
            <t-option value="brand">{{ t("assetLib.brand") }}</t-option>
            <t-option value="material">{{ t("assetLib.material") }}</t-option>
          </t-select>
        </div>
        <div>
          <label>{{ t("assetLib.kind") }}</label>
          <t-select v-model="form.kind">
            <t-option v-for="item in formKinds" :key="item.id" :value="item.id">{{ item.name }}</t-option>
          </t-select>
        </div>
        <div style="flex: 1; min-width: 180px">
          <label>{{ t("assetLib.name") }}</label>
          <t-input v-model="form.name" :placeholder="t('assetLib.namePh')" />
        </div>
      </div>
      <div class="row">
        <div style="flex: 1; min-width: 180px">
          <label>{{ t("assetLib.client") }}</label>
          <t-input v-model="form.client" :placeholder="t('assetLib.clientPh')" />
        </div>
        <div style="flex: 1; min-width: 180px">
          <label>{{ t("assetLib.tags") }}</label>
          <t-input v-model="form.tags" :placeholder="t('assetLib.tagsPh')" />
        </div>
      </div>
      <label v-if="form.kind === 'color'">{{ t("assetLib.color") }}</label>
      <t-input v-if="form.kind === 'color'" v-model="form.value" placeholder="#1f4d3a" />
      <label v-else-if="form.kind === 'font' || form.kind === 'logo'">{{ t("assetLib.noteOptional") }}</label>
      <t-input v-else-if="form.category === 'material'" v-model="form.value" :placeholder="t('assetLib.valuePh')" />
      <label>{{ t("assetLib.fileLabel") }}</label>
      <input type="file" accept="image/*,audio/*,.ttf,.otf,.woff,.woff2,.svg" @change="onFile" />
      <p v-if="fileName" class="muted">{{ t("assetLib.filePicked", { name: fileName }) }}</p>
      <label>{{ t("assetLib.note") }}</label>
      <t-input v-model="form.note" :placeholder="t('exp.optional')" />
      <div class="row" style="margin-top: 10px">
        <t-button theme="primary" variant="base" type="button" :disabled="busy" @click="add">{{ busy ? t("common.saving") : t("assetLib.save") }}</t-button>
      </div>
      <p v-if="formNote" class="muted">{{ formNote }}</p>
    </section>

    <ArtStyleLibrary />

    <section class="card" v-if="sources.length">
      <h2>{{ t("assetLib.importTitle") }}</h2>
      <p class="muted">{{ t("assetLib.importHint") }}</p>
      <div class="row">
        <t-select :placeholder="t('assetLib.pickProject')"  v-model="sourceProject" style="max-width: 260px" @change="loadSources">
          <t-option value="">{{ t("assetLib.pickProject") }}</t-option>
          <t-option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</t-option>
        </t-select>
        <t-select :placeholder="t('assetLib.pickAsset')"  v-model="sourceItem" style="max-width: 300px">
          <t-option value="">{{ t("assetLib.pickAsset") }}</t-option>
          <t-option v-for="item in sources" :key="item.source" :value="item.source">{{ item.name }}</t-option>
        </t-select>
        <t-button theme="default" variant="outline" type="button" :disabled="busy || !sourceProject || !sourceItem" @click="importSource">{{ t("assetLib.importBtn") }}</t-button>
      </div>
      <p v-if="sourceNote" class="muted">{{ sourceNote }}</p>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { api } from "../api/client";
import { t } from "../i18n";
import { confirmDialog } from "../ui";
import ArtStyleLibrary from "../components/stations/ArtStyleLibrary.vue";

type LibItem = {
  id: string;
  category: string;
  kind: string;
  name: string;
  value: string;
  url: string;
  client: string;
  tags: string[];
  note: string;
  readonly?: boolean;
  category_label?: string;
};
type SourceItem = { source: string; name: string; kind: string; category: string; preview: string };

const items = ref<LibItem[]>([]);
const category = ref("");
const kind = ref("");
const client = ref("");
const query = ref("");
const note = ref("");
const busy = ref(false);
const formNote = ref("");
const fileName = ref("");
const fileData = ref("");
const groups = ref<{ client: string; count: number }[]>([]);
const projects = ref<{ id: string; name: string }[]>([]);
const sourceProject = ref("");
const sources = ref<SourceItem[]>([]);
const sourceItem = ref("");
const sourceNote = ref("");

const kinds = {
  brand: [
    { id: "logo", name: t("assetLib.kind.logo") },
    { id: "color", name: t("assetLib.kind.color") },
    { id: "font", name: t("assetLib.kind.font") },
  ],
  material: [
    { id: "character", name: t("assetLib.kind.character") },
    { id: "scene", name: t("assetLib.kind.scene") },
    { id: "prop", name: t("assetLib.kind.prop") },
    { id: "costume", name: t("assetLib.kind.costume") },
    { id: "music", name: t("assetLib.kind.music") },
  ],
} as const;

const formKinds = computed(() => kinds[form.category as "brand" | "material"]);
const kindOptions = computed(() => (category.value ? kinds[category.value as "brand" | "material"] : [...kinds.brand, ...kinds.material]));
const groupNames = computed(() => groups.value.map((item) => item.client).filter(Boolean));

const form = reactive({
  category: "brand" as "brand" | "material",
  kind: "logo",
  name: "",
  value: "",
  client: "",
  tags: "",
  note: "",
});

watch(
  () => form.category,
  (value) => {
    form.kind = value === "brand" ? "logo" : "character";
  },
);

function isImage(url: string) {
  return /\.(png|jpg|jpeg|webp|svg|gif)(\?|$)/i.test(url);
}
function isAudio(url: string) {
  return /\.(wav|mp3|m4a|ogg|aac|flac)(\?|$)/i.test(url);
}

async function load() {
  const params = new URLSearchParams();
  if (category.value) params.set("category", category.value);
  if (kind.value) params.set("kind", kind.value);
  if (client.value) params.set("client", client.value);
  if (query.value.trim()) params.set("q", query.value.trim());
  const data = await api<{ items: LibItem[] }>("/api/asset-library" + (params.toString() ? "?" + params.toString() : ""));
  items.value = data.items || [];
}

async function loadGroups() {
  try {
    const data = await api<{ groups: { client: string; count: number }[] }>("/api/clients");
    groups.value = data.groups || [];
  } catch {
    groups.value = [];
  }
}

function onFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  fileName.value = file.name;
  const reader = new FileReader();
  reader.onload = () => {
    fileData.value = String(reader.result || "");
  };
  reader.readAsDataURL(file);
}

async function add() {
  busy.value = true;
  formNote.value = "";
  try {
    await api("/api/asset-library", {
      method: "POST",
      body: JSON.stringify({
        category: form.category,
        kind: form.kind,
        name: form.name,
        value: form.value,
        client: form.client,
        tags: form.tags.split(/[,，、]/).map((item) => item.trim()).filter(Boolean),
        note: form.note,
        filename: fileName.value,
        data: fileData.value,
      }),
    });
    formNote.value = t("assetLib.saved");
    form.name = "";
    form.value = "";
    form.tags = "";
    form.note = "";
    fileName.value = "";
    fileData.value = "";
    await load();
  } catch (err) {
    formNote.value = err instanceof Error ? err.message : t("assetLib.saveFailed");
  } finally {
    busy.value = false;
  }
}

async function remove(id: string) {
  if (!(await confirmDialog({ body: t("assetLib.deleteConfirm"), danger: true }))) return;
  try {
    await api(`/api/asset-library/${id}`, { method: "DELETE" });
    await load();
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("assetLib.deleteFailed");
  }
}

async function loadSources() {
  sourceItem.value = "";
  if (!sourceProject.value) {
    sources.value = [];
    return;
  }
  const data = await api<{ items: SourceItem[] }>(`/api/projects/${sourceProject.value}/asset-sources`);
  sources.value = data.items || [];
}

async function importSource() {
  const picked = sources.value.find((item) => item.source === sourceItem.value);
  if (!picked) return;
  busy.value = true;
  sourceNote.value = "";
  try {
    await api("/api/asset-library", {
      method: "POST",
      body: JSON.stringify({
        category: picked.category,
        kind: picked.kind,
        name: picked.name,
        project_id: sourceProject.value,
        project_source: picked.source,
        tags: ["来自作品"],
      }),
    });
    sourceNote.value = t("assetLib.imported");
    await load();
  } catch (err) {
    sourceNote.value = err instanceof Error ? err.message : t("assetLib.importFailed");
  } finally {
    busy.value = false;
  }
}

onMounted(async () => {
  await Promise.all([load(), loadGroups()]);
  try {
    projects.value = await api<{ id: string; name: string }[]>("/api/projects");
  } catch {
    projects.value = [];
  }
  watch([category, kind, client], () => void load());
});
</script>
