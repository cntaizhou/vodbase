<template>
  <div>
    <section class="card">
      <h2>{{ t("caps.title") }}</h2>
      <p class="muted">{{ t("caps.lead") }}</p>
      <div class="banner">
        <div>{{ t("caps.mode") }}: {{ ws.workspace.value?.combo.mode === "custom" ? t("overview.customCombo") : t("overview.oneClick") }}<span v-if="ws.workspace.value?.combo.flow_name"> · {{ t("caps.flow") }}「{{ ws.workspace.value?.combo.flow_name }}」</span></div>
        <div v-if="selectedNames.length" class="muted">{{ t("caps.selected") }}: {{ selectedNames.join("、") }}</div>
        <div class="muted">{{ t("caps.systemFilled") }}: {{ systemNames.length ? systemNames.join("、") : t("caps.none") }}</div>
        <div v-if="unavailableNames.length" class="muted">{{ t("caps.unavailable") }}: {{ unavailableNames.join("、") }}</div>
      </div>
      <div class="row" style="margin: 10px 0">
        <t-input v-model="query" :placeholder="t('caps.searchPh')" style="max-width: 280px" />
        <t-select :placeholder="t('caps.allStages')"  v-model="filterStation" style="max-width: 200px">
          <t-option value="">{{ t("caps.allStages") }}</t-option>
          <t-option v-for="name in stationNames" :key="name" :value="name">{{ name }}</t-option>
        </t-select>
      </div>
      <div v-for="group in groups" :key="group.station" style="margin: 14px 0">
        <h3>{{ group.station }}</h3>
        <div v-for="item in group.items" :key="item.id" class="cue-row">
          <t-checkbox
            class="caps-check"
            :checked="enabled.includes(item.id) || item.locked"
            :disabled="item.locked || !item.closable"
            @change="toggle(item.id)"
          >
            <span>
              <strong>{{ item.name }}</strong>
              <span class="muted"> · {{ item.kind }} · {{ item.stage }} · {{ item.available ? t("caps.available") : t("caps.disabled") }}</span>
              <div class="muted">{{ item.can }}</div>
              <div class="muted">{{ t("caps.limits") }}: {{ item.limits }}</div>
              <div class="muted">{{ t("caps.source") }}: {{ item.source }} · {{ t("caps.license") }}: {{ item.license }}</div>
              <div class="muted">{{ t("caps.entry") }}: {{ item.station }}{{ item.locked || !item.closable ? " · " + t("caps.locked") : "" }}</div>
              <div v-if="!item.available" class="muted">{{ t("caps.reason") }}: {{ item.unavailable_reason || item.status }}. {{ t("caps.fallback") }}: {{ item.fallback || t("caps.fallbackDefault") }}</div>
              <div v-else-if="item.fallback" class="muted">{{ t("caps.fallback") }}: {{ item.fallback }}</div>
            </span>
          </t-checkbox>
        </div>
      </div>
      <h3>{{ t("caps.reserved") }}</h3>
      <div v-for="item in reserved" :key="item.id" class="cue-row">
        <strong>{{ item.name }}</strong>
        <span class="muted"> · {{ item.status }} · {{ t("caps.disabled") }}</span>
        <div class="muted">{{ item.note }}</div>
        <div class="muted">{{ t("caps.fallback") }}: {{ item.fallback || t("caps.fallbackDefault") }}</div>
      </div>
      <details>
        <summary>{{ t("caps.internal") }}</summary>
        <div v-for="item in items" :key="'r-' + item.id" class="muted">{{ item.id }} · {{ item.entry }}</div>
      </details>
    </section>

    <section class="card">
      <h2>{{ t("caps.detailsTitle") }}</h2>
      <p class="muted">{{ t("caps.detailsHint") }}</p>
      <label>{{ t("caps.writerSkills") }}</label>
      <div class="skill-pick-grid compact">
        <label v-for="item in skills" :key="item.id" class="skill-pick" :class="{ picked: options.writer_skills.includes(item.id) }" :title="item.id">
          <t-checkbox :checked="options.writer_skills.includes(item.id)" @change="toggleList('writer_skills', item.id)" />
          <span class="skill-pick-main">
            <span class="skill-pick-title">
              <strong>{{ item.name }}</strong>
              <code>{{ item.short_id || item.id }}</code>
            </span>
            <span class="muted skill-pick-desc">{{ item.can }}</span>
          </span>
        </label>
      </div>
      <label>{{ t("writer.templates") }}</label>
      <t-input v-model="writerTemplatesText" :placeholder="t('caps.templatesPh')" />
      <label>{{ t("caps.characterMode") }}</label>
      <t-select :placeholder="t('caps.auto')"  v-model="options.character_mode">
        <t-option value="">{{ t("caps.auto") }}</t-option>
        <t-option value="3d">{{ t("caps.mode3d") }}</t-option>
        <t-option value="2d">{{ t("caps.mode2d") }}</t-option>
        <t-option value="skip">{{ t("caps.modeSkip") }}</t-option>
      </t-select>
      <label>{{ t("caps.styleTemplate") }}</label>
      <t-select :placeholder="t('caps.noStyle')"  v-model="options.style_template_id">
        <t-option value="">{{ t("caps.noStyle") }}</t-option>
        <t-option v-for="item in templates" :key="item.id" :value="item.id">{{ item.titleZh }}（{{ item.topic || item.kind }}）</t-option>
      </t-select>
      <label>{{ t("create.director") }}</label>
      <t-select :placeholder="t('create.baseline')"  v-model="options.director_preset">
        <t-option value="">{{ t("create.baseline") }}</t-option>
        <t-option v-for="item in directors" :key="item.id" :value="item.id">{{ item.nameZh }}</t-option>
      </t-select>
      <label>{{ t("create.borrowDim") }}</label>
      <div class="row">
        <t-select :placeholder="t('caps.noBorrow')"  v-model="options.director_borrow" style="max-width: 260px">
          <t-option value="">{{ t("caps.noBorrow") }}</t-option>
          <t-option v-for="item in directors" :key="'b-' + item.id" :value="item.id">{{ item.nameZh }}</t-option>
        </t-select>
        <t-select :placeholder="t('caps.noDim')"  v-model="borrowDim" style="max-width: 180px" :disabled="!options.director_borrow">
          <t-option value="">{{ t("caps.noDim") }}</t-option>
          <t-option v-for="item in dims" :key="item" :value="item">{{ item }}</t-option>
        </t-select>
      </div>
      <label>{{ t("create.light") }}</label>
      <t-select :placeholder="t('caps.baseline')"  v-model="options.light_preset">
        <t-option value="">{{ t("caps.baseline") }}</t-option>
        <t-option v-for="item in lights" :key="'l-' + item.id" :value="item.id">{{ item.nameZh }}</t-option>
      </t-select>
      <label>{{ t("create.aesthetic") }}</label>
      <t-select :placeholder="t('caps.baseline')"  v-model="options.aesthetic_preset">
        <t-option value="">{{ t("caps.baseline") }}</t-option>
        <t-option v-for="item in aesthetics" :key="'a-' + item.id" :value="item.id">{{ item.nameZh }}</t-option>
      </t-select>
      <label>{{ t("caps.pictureRoute") }}</label>
      <t-select v-model="options.picture_route">
        <t-option v-for="item in pictureRoutes" :key="item.id" :value="item.id">{{ item.name }}</t-option>
      </t-select>
      <label>{{ t("caps.voice") }}</label>
      <t-select :placeholder="t('caps.defaultVoice')"  v-model="options.voice_name">
        <t-option value="">{{ t("caps.defaultVoice") }}</t-option>
        <t-option v-for="item in voices" :key="item.name" :value="item.name">{{ item.name }}</t-option>
      </t-select>
      <label>{{ t("caps.subtitleStyle") }}</label>
      <t-select v-model="options.subtitle_style">
        <t-option v-for="item in subtitleStyles" :key="item" :value="item">{{ item }}</t-option>
      </t-select>
      <t-checkbox v-model="options.jianying" style="margin-top: 10px">{{ t("project.jianyingAlso") }}</t-checkbox>
      <t-checkbox v-model="options.previs" style="margin-top: 6px">{{ t("caps.previs") }}</t-checkbox>
      <label>{{ t("caps.languages") }}</label>
      <t-input v-model="languagesText" placeholder="en,ja,ko" />
      <label>{{ t("caps.platforms") }}</label>
      <t-checkbox-group v-model="options.platform_exports" style="margin-bottom: 6px">
        <t-checkbox v-for="item in platforms" :key="item" :value="item">{{ item }}</t-checkbox>
      </t-checkbox-group>
      <label>{{ t("caps.models") }}</label>
      <div class="row" style="margin-bottom: 6px; flex-wrap: wrap">
        <t-button theme="default" variant="outline" type="button" @click="modelPickerOpen = true">{{ t("caps.pickModels") }}</t-button>
        <span class="muted" style="font-size: 12px">{{ flowModelsSummary }}</span>
      </div>
      <label>{{ t("caps.flowName") }}</label>
      <t-input v-model="flowName" :placeholder="t('caps.flowNamePh')" />
      <div class="row" style="margin-top: 10px">
        <t-button theme="primary" variant="base" @click="saveProjectCombo" :disabled="!ws.projectId.value">{{ t("caps.applyToWork") }}</t-button>
        <t-button theme="default" variant="outline" @click="saveFlow">{{ t("caps.saveFlow") }}</t-button>
      </div>
      <p v-if="note" class="muted">{{ note }}</p>
    </section>

    <section class="card">
      <h2>{{ t("wb.flows") }}</h2>
      <p v-if="!flows.length" class="muted">{{ t("caps.flowsEmpty") }}</p>
      <div v-for="item in flows" :key="item.id" class="row" style="justify-content: space-between; margin: 6px 0">
        <span>{{ item.name }} <span class="muted">{{ t("caps.flowMeta", { n: item.enabled.length }) }}</span></span>
        <div class="row">
          <t-button theme="default" variant="outline" @click="useFlow(item)">{{ t("caps.useFlow") }}</t-button>
          <t-button theme="default" variant="outline" @click="removeFlow(item.id)">{{ t("common.delete") }}</t-button>
        </div>
      </div>
    </section>
    <ModelPickerDialog
      v-model:visible="modelPickerOpen"
      :project-id="String(ws.projectId.value || '')"
      :title="t('oc.projectTitle')"
      :confirm-text="t('oc.projectConfirm')"
      @confirm="onModelsPicked"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../../api/client";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";
import ModelPickerDialog from "../ModelPickerDialog.vue";

type CapItem = {
  id: string;
  name: string;
  kind: string;
  stage: string;
  can: string;
  limits: string;
  source: string;
  license: string;
  entry: string;
  station: string;
  status: string;
  available: boolean;
  unavailable_reason?: string;
  fallback?: string;
  locked: boolean;
  closable: boolean;
};
type ReservedItem = { id: string; name: string; status: string; note: string; fallback?: string };
type StagePick = { preview: string; final: string };
type FlowItem = {
  id: string;
  name: string;
  enabled: string[];
  options?: Record<string, any>;
  model_overrides?: Record<string, StagePick>;
  kind?: string;
  aspect?: string;
};

const ws = useWorkspace();
const items = ref<CapItem[]>([]);
const reserved = ref<ReservedItem[]>([]);
const locked = ref<string[]>([]);
const enabled = ref<string[]>([]);
const flows = ref<FlowItem[]>([]);
const flowName = ref("");
const note = ref("");
const query = ref("");
const filterStation = ref("");

const skills = ref<{ id: string; name: string; can: string; short_id?: string }[]>([]);
const templates = ref<{ id: string; titleZh: string; topic?: string; kind?: string }[]>([]);
const directors = ref<{ id: string; nameZh: string }[]>([]);
const lights = ref<{ id: string; nameZh: string }[]>([]);
const aesthetics = ref<{ id: string; nameZh: string }[]>([]);
const dims = ref<string[]>([]);
const voices = ref<{ name: string }[]>([]);
const platforms = ref<string[]>([]);
const subtitleStyles = ref<string[]>(["默认"]);
const pictureRoutes = ref<{ id: string; name: string }[]>([]);
const borrowDim = ref("");
const writerTemplatesText = ref("");
const languagesText = ref("");
const modelPickerOpen = ref(false);
const flowOverrides = ref<Record<string, StagePick>>({});
const flowModelsSummary = computed(() => {
  const caps = Object.keys(flowOverrides.value || {});
  return caps.length ? caps.join("、") : t("caps.modelsEmpty");
});

function onModelsPicked(overrides: Record<string, StagePick>) {
  flowOverrides.value = overrides || {};
  note.value = t("caps.modelsPicked");
}

const options = reactive({
  writer_skills: [] as string[],
  writer_templates: [] as string[],
  character_mode: "",
  style_template_id: "",
  director_preset: "",
  director_borrow: "",
  director_borrow_dims: [] as string[],
  light_preset: "",
  aesthetic_preset: "",
  picture_route: "auto",
  voice_name: "",
  subtitle_style: "默认",
  jianying: false,
  previs: false,
  platform_exports: [] as string[],
  languages: [] as string[],
});

const stationNames = computed(() => {
  const names: string[] = [];
  for (const item of items.value) {
    if (!names.includes(item.station)) names.push(item.station);
  }
  return names;
});
const groups = computed(() => {
  const q = query.value.trim().toLowerCase();
  const map = new Map<string, CapItem[]>();
  for (const item of items.value) {
    if (filterStation.value && item.station !== filterStation.value) continue;
    if (q && !`${item.name} ${item.can} ${item.id}`.toLowerCase().includes(q)) continue;
    const list = map.get(item.station) || [];
    list.push(item);
    map.set(item.station, list);
  }
  return Array.from(map.entries()).map(([station, list]) => ({ station, items: list }));
});
const nameById = computed(() => Object.fromEntries(items.value.map((item) => [item.id, item.name])));
const selectedNames = computed(() => (ws.workspace.value?.combo.user_selected || []).map((id) => nameById.value[id] || id));
const systemNames = computed(() => (ws.workspace.value?.combo.system_added || []).map((id) => nameById.value[id] || id));
const unavailableNames = computed(() => {
  const list = ws.workspace.value?.combo.unavailable || [];
  return list.map((id) => nameById.value[id] || id);
});

function toggle(id: string) {
  if (locked.value.includes(id)) return;
  enabled.value = enabled.value.includes(id) ? enabled.value.filter((item) => item !== id) : [...enabled.value, id];
}

function toggleList(key: "writer_skills" | "platform_exports", value: string) {
  const list = options[key];
  options[key] = list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
}

function syncOptions(raw?: Record<string, any>) {
  const source = raw || {};
  options.writer_skills = [...(source.writer_skills || [])];
  options.writer_templates = [...(source.writer_templates || [])];
  options.character_mode = source.character_mode || "";
  options.style_template_id = source.style_template_id || "";
  options.director_preset = source.director_preset || "";
  options.director_borrow = source.director_borrow || "";
  options.director_borrow_dims = [...(source.director_borrow_dims || [])];
  options.light_preset = source.light_preset || "";
  options.aesthetic_preset = source.aesthetic_preset || "";
  options.picture_route = source.picture_route || "auto";
  options.voice_name = source.voice_name || "";
  options.subtitle_style = source.subtitle_style || "默认";
  options.jianying = Boolean(source.jianying);
  options.previs = Boolean(source.previs);
  options.platform_exports = [...(source.platform_exports || [])];
  options.languages = [...(source.languages || [])];
  borrowDim.value = options.director_borrow_dims[0] || "";
  writerTemplatesText.value = options.writer_templates.join("，");
  languagesText.value = options.languages.join(",");
}

function collectOptions() {
  options.writer_templates = writerTemplatesText.value
    .replace(/，/g, ",")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
  options.director_borrow_dims = options.director_borrow && borrowDim.value ? [borrowDim.value] : [];
  if (!options.director_borrow) options.director_borrow = "";
  options.languages = languagesText.value
    .replace(/，/g, ",")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
  return { ...options, writer_skills: [...options.writer_skills], writer_templates: [...options.writer_templates], director_borrow_dims: [...options.director_borrow_dims], platform_exports: [...options.platform_exports], languages: [...options.languages] };
}

async function reload() {
  const data = await api<{
    items: CapItem[];
    reserved: ReservedItem[];
    locked: string[];
    flows: FlowItem[];
    writer_skills: { id: string; name: string; can: string; group?: string; short_id?: string }[];
  }>("/api/workspace/capabilities");
  items.value = data.items || [];
  reserved.value = data.reserved || [];
  locked.value = data.locked || [];
  flows.value = data.flows || [];
  skills.value = data.writer_skills || [];
  enabled.value = [...(ws.workspace.value?.combo?.enabled || locked.value)];
  syncOptions(ws.workspace.value?.combo?.options || {});
  if (!Object.keys(flowOverrides.value || {}).length) {
    flowOverrides.value = { ...((ws.workspace.value as any)?.model_overrides || {}) };
  }
}

async function loadOptions() {
  const data = await api<{
    templates: { id: string; titleZh: string; topic?: string; kind?: string }[];
    directors: { id: string; nameZh: string }[];
    lights: { id: string; nameZh: string }[];
    aesthetics: { id: string; nameZh: string }[];
    dims: string[];
    voices: { name: string }[];
    languages: Record<string, string>;
    platforms: string[];
    subtitle_styles: string[];
    picture_routes: { id: string; name: string }[];
  }>("/api/workspace/options");
  templates.value = data.templates || [];
  directors.value = data.directors || [];
  lights.value = data.lights || [];
  aesthetics.value = data.aesthetics || [];
  dims.value = data.dims || [];
  voices.value = data.voices || [];
  platforms.value = data.platforms || [];
  subtitleStyles.value = data.subtitle_styles || ["默认"];
  pictureRoutes.value = data.picture_routes || [{ id: "auto", name: "按系统规则自动" }];
}

async function saveProjectCombo() {
  await ws.saveCombo(enabled.value, "custom", flowName.value, collectOptions());
  note.value = t("caps.comboSaved");
  syncOptions(ws.workspace.value?.combo?.options || {});
}

async function saveFlow() {
  await api("/api/workspace/flows", {
    method: "POST",
    body: JSON.stringify({
      name: flowName.value || "未命名流程",
      enabled: enabled.value,
      options: collectOptions(),
      model_overrides: flowOverrides.value,
      kind: String(ws.project.value?.kind || ""),
      aspect: String(ws.payload.value?.aspect || ""),
    }),
  });
  note.value = t("caps.flowSaved");
  await reload();
}

async function useFlow(item: FlowItem) {
  enabled.value = [...item.enabled];
  await ws.saveCombo(item.enabled, "custom", item.name, item.options || {});
  if (ws.projectId.value) {
    await api(`/api/projects/${encodeURIComponent(String(ws.projectId.value))}/model-overrides`, {
      method: "POST",
      body: JSON.stringify({ overrides: item.model_overrides || {}, save_as_default: false }),
    });
    flowOverrides.value = { ...(item.model_overrides || {}) };
  }
  note.value = t("caps.flowApplied");
  syncOptions(ws.workspace.value?.combo?.options || item.options || {});
  await reload();
}

async function removeFlow(id: string) {
  await api(`/api/workspace/flows/${id}`, { method: "DELETE" });
  note.value = t("caps.flowRemoved");
  await reload();
}

onMounted(() => {
  void Promise.all([reload(), loadOptions()]).then(() => {
    syncOptions(ws.workspace.value?.combo?.options || {});
  });
});
</script>
