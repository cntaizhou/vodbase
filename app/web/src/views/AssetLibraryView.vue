<template>
  <main class="page">
    <section class="card">
      <h1>资产库</h1>
      <p class="muted">保存和上传可复用的品牌标识、品牌主色、字体，以及角色、场景、道具、服装、音乐等素材。素材按账号保存，可按客户区分，避免客户素材串用。已有 <code>library/characters</code> 和 <code>library/voices</code> 以只读方式列出。</p>
      <div class="row">
        <select v-model="category" style="max-width: 160px">
          <option value="">全部分区</option>
          <option value="brand">品牌元素</option>
          <option value="material">素材</option>
        </select>
        <select v-model="kind" style="max-width: 160px">
          <option value="">全部类型</option>
          <option v-for="item in kindOptions" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select>
        <select v-model="client" style="max-width: 200px">
          <option value="">全部客户</option>
          <option v-for="item in groupNames" :key="item" :value="item">{{ item }}</option>
        </select>
        <input v-model="query" placeholder="搜索名称、标签或说明" style="max-width: 220px" />
        <button class="secondary" type="button" @click="load">刷新</button>
      </div>
      <p v-if="note" class="muted">{{ note }}</p>
      <div v-if="!items.length" class="muted">还没有资产。</div>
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
            <span class="muted">{{ item.category_label }}<span v-if="item.client"> · {{ item.client }}</span><span v-if="item.readonly"> · 只读</span></span>
          </div>
          <div v-if="item.value && !item.value.startsWith('#')" class="muted">{{ item.value }}</div>
          <div v-if="item.note" class="muted">{{ item.note }}</div>
          <div class="row" style="gap: 6px; margin-top: 4px">
            <span v-for="t in item.tags || []" :key="t" class="status-pill">{{ t }}</span>
          </div>
          <div v-if="!item.readonly" class="row" style="margin-top: 8px">
            <button class="secondary" type="button" @click="remove(item.id)">删掉</button>
          </div>
        </article>
      </div>
    </section>

    <section class="card">
      <h2>添加资产</h2>
      <div class="row">
        <div>
          <label>分区</label>
          <select v-model="form.category">
            <option value="brand">品牌元素</option>
            <option value="material">素材</option>
          </select>
        </div>
        <div>
          <label>类型</label>
          <select v-model="form.kind">
            <option v-for="item in formKinds" :key="item.id" :value="item.id">{{ item.name }}</option>
          </select>
        </div>
        <div style="flex: 1; min-width: 180px">
          <label>名称</label>
          <input v-model="form.name" placeholder="例如：品牌主色 / 主角立绘 / 宣传片配乐" />
        </div>
      </div>
      <div class="row">
        <div style="flex: 1; min-width: 180px">
          <label>所属客户（可不填）</label>
          <input v-model="form.client" placeholder="例如：某某茶业" />
        </div>
        <div style="flex: 1; min-width: 180px">
          <label>标签（逗号分隔）</label>
          <input v-model="form.tags" placeholder="例如：主色，品牌" />
        </div>
      </div>
      <label v-if="form.kind === 'color'">品牌主色（#RRGGBB）</label>
      <input v-if="form.kind === 'color'" v-model="form.value" placeholder="#1f4d3a" />
      <label v-else-if="form.kind === 'font' || form.kind === 'logo'">说明（可不填）</label>
      <input v-else-if="form.category === 'material'" v-model="form.value" placeholder="素材说明（文本）或导入来源作品编号" />
      <label>上传文件（标识、字体、角色/场景/道具/服装图片、音乐音频）</label>
      <input type="file" accept="image/*,audio/*,.ttf,.otf,.woff,.woff2,.svg" @change="onFile" />
      <p v-if="fileName" class="muted">已选文件：{{ fileName }}</p>
      <label>备注</label>
      <input v-model="form.note" placeholder="可不填" />
      <div class="row" style="margin-top: 10px">
        <button type="button" :disabled="busy" @click="add">{{ busy ? "保存中…" : "保存到资产库" }}</button>
      </div>
      <p v-if="formNote" class="muted">{{ formNote }}</p>
    </section>

    <ArtStyleLibrary />

    <section class="card" v-if="sources.length">
      <h2>从作品导入</h2>
      <p class="muted">把已有作品里的定妆图、三维参考图、分镜静帧或提示词资产存成可复用素材，和 library/、定妆、三维图打通。</p>
      <div class="row">
        <select v-model="sourceProject" style="max-width: 260px" @change="loadSources">
          <option value="">先选一部作品</option>
          <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
        <select v-model="sourceItem" style="max-width: 300px">
          <option value="">选择要导入的资产</option>
          <option v-for="item in sources" :key="item.source" :value="item.source">{{ item.name }}</option>
        </select>
        <button class="secondary" type="button" :disabled="busy || !sourceProject || !sourceItem" @click="importSource">存入资产库</button>
      </div>
      <p v-if="sourceNote" class="muted">{{ sourceNote }}</p>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { api } from "../api/client";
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
    { id: "logo", name: "品牌标识" },
    { id: "color", name: "品牌主色" },
    { id: "font", name: "字体" },
  ],
  material: [
    { id: "character", name: "角色" },
    { id: "scene", name: "场景" },
    { id: "prop", name: "道具" },
    { id: "costume", name: "服装" },
    { id: "music", name: "音乐" },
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
    formNote.value = "已保存到资产库。";
    form.name = "";
    form.value = "";
    form.tags = "";
    form.note = "";
    fileName.value = "";
    fileData.value = "";
    await load();
  } catch (err) {
    formNote.value = err instanceof Error ? err.message : "资产没有保存";
  } finally {
    busy.value = false;
  }
}

async function remove(id: string) {
  if (!window.confirm("从资产库删掉这个素材？")) return;
  try {
    await api(`/api/asset-library/${id}`, { method: "DELETE" });
    await load();
  } catch (err) {
    note.value = err instanceof Error ? err.message : "资产没有删除";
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
    sourceNote.value = "已存入资产库。";
    await load();
  } catch (err) {
    sourceNote.value = err instanceof Error ? err.message : "没有导入资产库";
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
