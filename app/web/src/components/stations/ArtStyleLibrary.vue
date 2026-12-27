<template>
  <section class="card">
    <h2>{{ t("art.title") }}</h2>
    <p class="muted">{{ t("art.lead") }}</p>
    <div class="row" style="margin-bottom: 8px">
      <t-select :placeholder="t('art.allMedia')"  v-model="medium" style="max-width: 160px">
        <t-option value="">{{ t("art.allMedia") }}</t-option>
        <t-option v-for="item in media" :key="item.id" :value="item.id">{{ item.name }}</t-option>
      </t-select>
      <t-select :placeholder="t('art.allTags')"  v-model="tag" style="max-width: 140px">
        <t-option value="">{{ t("art.allTags") }}</t-option>
        <t-option v-for="item in allTags" :key="item" :value="item">{{ item }}</t-option>
      </t-select>
      <t-input v-model="query" :placeholder="t('art.searchPh')" style="max-width: 240px" />
    </div>
    <p v-if="note" class="muted">{{ note }}</p>
    <p v-if="currentStyle" class="muted">{{ t("art.applied") }}: <strong>{{ currentStyle.name }}</strong> ({{ currentStyle.medium_label || currentStyle.medium }})</p>
    <p v-if="!items.length" class="muted">{{ t("art.empty") }}</p>
    <div class="style-grid">
      <article
        v-for="item in items"
        :key="item.id"
        class="style-card"
        :class="{ picked: currentStyle?.id === item.id }"
      >
        <img v-if="item.preview_url" :src="item.preview_url" :alt="item.name + ' — ' + t('art.preview')" class="style-preview" />
        <div v-else class="style-preview style-preview-text">{{ item.name }}</div>
        <div class="row" style="justify-content: space-between">
          <strong>{{ item.name }}</strong>
          <span class="muted">{{ item.medium_label }}<span v-if="item.custom"> · {{ t("models.custom") }}</span></span>
        </div>
        <div class="row" style="gap: 6px; margin: 6px 0">
          <span v-for="key in ['primary', 'secondary', 'accent']" :key="key" class="swatch" :style="{ background: item.palette?.[key] || '#eee' }" :title="item.palette?.[key]" />
          <span v-for="t in item.tags" :key="t" class="status-pill">{{ t }}</span>
        </div>
        <details>
          <summary>{{ t("art.structured") }}</summary>
          <div class="muted">{{ t("art.material") }}: {{ item.material_light }}</div>
          <div class="muted">{{ t("art.promptTpl") }}: {{ item.prompt_template }}</div>
          <div class="muted">{{ t("art.motion") }}: {{ item.motion }}</div>
          <div class="muted">{{ t("art.negative") }}: {{ item.negative }}</div>
        </details>
        <div class="row" style="margin-top: 8px">
          <t-button theme="default" variant="outline" v-if="ws" type="button" :disabled="busy === item.id" @click="apply(item.id)">{{ t("art.apply") }}</t-button>
          <t-button theme="default" variant="outline" v-if="item.custom" type="button" :disabled="busy === item.id" @click="removeCustom(item.id)">{{ t("common.delete") }}</t-button>
        </div>
      </article>
    </div>
    <details style="margin-top: 12px">
      <summary>{{ t("art.saveCustom") }}</summary>
      <div class="row">
        <div style="flex: 1; min-width: 150px">
          <label>{{ t("art.name") }}</label>
          <t-input v-model="custom.name" :placeholder="t('art.namePh')" />
        </div>
        <div style="min-width: 140px">
          <label>{{ t("art.medium") }}</label>
          <t-select v-model="custom.medium">
            <t-option v-for="item in media" :key="'c-' + item.id" :value="item.id">{{ item.name }}</t-option>
          </t-select>
        </div>
      </div>
      <div class="row">
        <div>
          <label>{{ t("art.primary") }}</label>
          <t-input v-model="custom.primary" placeholder="#d8c3a5" />
        </div>
        <div>
          <label>{{ t("art.secondary") }}</label>
          <t-input v-model="custom.secondary" placeholder="#7a6a58" />
        </div>
        <div>
          <label>{{ t("art.accent") }}</label>
          <t-input v-model="custom.accent" placeholder="#c45a3c" />
        </div>
      </div>
      <label>{{ t("art.tags") }}</label>
      <t-input v-model="custom.tags" :placeholder="t('art.tagsPh')" />
      <label>{{ t("art.material") }}</label>
      <t-textarea v-model="custom.material_light" :autosize="{ minRows: 2 }" />
      <label>{{ t("art.promptLabel") }}</label>
      <t-textarea v-model="custom.prompt_template" :autosize="{ minRows: 2 }" :placeholder="t('art.promptPh')" />
      <label>{{ t("art.motion") }}</label>
      <t-input v-model="custom.motion" :placeholder="t('art.motionPh')" />
      <label>{{ t("art.negative") }}</label>
      <t-input v-model="custom.negative" :placeholder="t('art.negativePh')" />
      <label>{{ t("art.preview") }}</label>
      <input type="file" accept="image/*" @change="onPreviewFile" />
      <div class="row" style="margin-top: 8px">
        <t-button theme="primary" variant="base" type="button" :disabled="savingCustom" @click="saveCustom">{{ savingCustom ? t("common.saving") : t("art.saveCustomBtn") }}</t-button>
      </div>
    </details>
  </section>
</template>

<script setup lang="ts">
import { computed, inject, onMounted, reactive, ref } from "vue";
import { api } from "../../api/client";
import { t } from "../../i18n";
import { WORKSPACE_KEY } from "../../workspace/context";

type Style = {
  id: string;
  name: string;
  medium: string;
  medium_label?: string;
  tags: string[];
  palette?: Record<string, string>;
  material_light: string;
  prompt_template: string;
  motion: string;
  negative: string;
  preview_url?: string;
  custom?: boolean;
};

const ws = inject(WORKSPACE_KEY, null);
const items = ref<Style[]>([]);
const media = ref<{ id: string; name: string }[]>([]);
const tags = ref<string[]>([]);
const medium = ref("");
const tag = ref("");
const query = ref("");
const note = ref("");
const busy = ref("");
const savingCustom = ref(false);
const previewData = ref("");
const custom = reactive({
  name: "",
  medium: "handdrawn",
  primary: "",
  secondary: "",
  accent: "",
  tags: "",
  material_light: "",
  prompt_template: "",
  motion: "",
  negative: "",
});

const allTags = computed(() => tags.value);
const currentStyle = computed(() => (ws ? ((ws.payload.value.art_style || null) as Style | null) : null));

async function load() {
  const params = new URLSearchParams();
  if (medium.value) params.set("medium", medium.value);
  if (tag.value) params.set("tag", tag.value);
  if (query.value.trim()) params.set("q", query.value.trim());
  const data = await api<{ items: Style[]; media: { id: string; name: string }[]; tags: string[] }>(
    "/api/art-styles" + (params.toString() ? "?" + params.toString() : ""),
  );
  items.value = data.items || [];
  media.value = data.media || [];
  tags.value = data.tags || [];
}

async function apply(styleId: string) {
  if (!ws) {
    note.value = t("art.needWork");
    return;
  }
  busy.value = styleId;
  note.value = "";
  try {
    await ws.applyArtStyle(styleId);
    note.value = t("art.appliedNote");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("art.applyFailed");
  } finally {
    busy.value = "";
  }
}

async function removeCustom(styleId: string) {
  busy.value = styleId;
  note.value = "";
  try {
    await api(`/api/art-styles/${styleId}`, { method: "DELETE" });
    note.value = t("art.deleted");
    await load();
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("art.deleteFailed");
  } finally {
    busy.value = "";
  }
}

function onPreviewFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    previewData.value = String(reader.result || "");
  };
  reader.readAsDataURL(file);
}

async function saveCustom() {
  savingCustom.value = true;
  note.value = "";
  try {
    await api("/api/art-styles", {
      method: "POST",
      body: JSON.stringify({
        name: custom.name,
        medium: custom.medium,
        tags: custom.tags.split(/[,，、]/).map((item) => item.trim()).filter(Boolean),
        palette: { primary: custom.primary, secondary: custom.secondary, accent: custom.accent },
        material_light: custom.material_light,
        prompt_template: custom.prompt_template,
        motion: custom.motion,
        negative: custom.negative,
        preview_data: previewData.value,
      }),
    });
    note.value = t("art.saved");
    custom.name = "";
    custom.tags = "";
    custom.material_light = "";
    custom.prompt_template = "";
    custom.motion = "";
    custom.negative = "";
    previewData.value = "";
    await load();
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("art.saveFailed");
  } finally {
    savingCustom.value = false;
  }
}

onMounted(() => {
  void load();
});
</script>
