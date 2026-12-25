<template>
  <div>
    <section class="card">
      <h2>{{ t("assets.title") }}</h2>
      <p class="muted">{{ t("assets.lead") }}</p>
      <p v-if="!assets.length" class="muted">{{ t("assets.empty") }}</p>
      <div class="grid six">
        <div v-for="item in assets" :key="item.id" class="card text-card">
          <img v-if="item.url && !item.url.endsWith('.wav')" :src="item.url" :alt="item.name" />
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ kindLabel(item.kind) }}</div>
          <router-link v-if="item.station === 'character'" :to="stationPath('character')">{{ t("assets.goLook") }}</router-link>
        </div>
      </div>
    </section>
    <section class="card">
      <h2>{{ t("assets.promptTitle") }}</h2>
      <p class="muted">{{ t("assets.promptLead") }}</p>
      <div v-for="(item, index) in editable" :key="item.id || index" class="cue-row">
        <strong>{{ item.name || item.id }}</strong>
        <span class="muted"> · {{ kindLabel(item.kind) }}</span>
        <label>{{ t("models.name") }}</label>
        <t-input v-model="item.name" />
        <label>{{ t("assets.desc") }}</label>
        <t-textarea v-model="item.desc" :autosize="{ minRows: 2 }" />
        <label>{{ t("assets.promptExtra") }}</label>
        <t-textarea v-model="item.prompt" :autosize="{ minRows: 2 }" :placeholder="t('assets.promptExtraPh')" />
        <label>{{ t("assets.continuity") }}</label>
        <t-textarea v-model="item.continuity" :autosize="{ minRows: 2 }" :placeholder="t('assets.continuityPh')" />
      </div>
      <div class="row" style="margin-top: 10px">
        <t-button theme="default" variant="outline" type="button" @click="addAsset">{{ t("assets.add") }}</t-button>
        <t-button theme="primary" variant="base" type="button" :disabled="saving || !editable.length" @click="save">{{ t("assets.save") }}</t-button>
      </div>
      <p v-if="note" class="muted">{{ note }}</p>
    </section>
    <section class="card">
      <h2>{{ t("assets.visualTitle") }}</h2>
      <pre class="plain">{{ ws.payload.value.visual_bible || t("assets.visualEmpty") }}</pre>
    </section>
    <ArtStyleLibrary />
    <section class="card">
      <h2>{{ t("workbench.templates") }}</h2>
      <p class="muted">{{ t("assets.templatesHint") }}</p>
      <TemplatesView />
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";
import TemplatesView from "../../views/TemplatesView.vue";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";
import ArtStyleLibrary from "./ArtStyleLibrary.vue";

type AssetDraft = { id: string; name: string; kind: string; desc: string; prompt: string; continuity: string };

const ws = useWorkspace();
const route = useRoute();
const assets = computed(() => ws.workspace.value?.assets || []);
const editable = ref<AssetDraft[]>([]);
const saving = ref(false);
const note = ref("");

function kindLabel(kind: string) {
  const key = `assetKind.${kind}`;
  const value = t(key);
  return value === key ? kind : value;
}

function seedFromPayload() {
  const payload = ws.payload.value as Record<string, any>;
  const prompts = (payload.asset_prompts || {}) as Record<string, any>;
  const locked = (payload.locked_assets || []) as Record<string, any>[];
  const list: AssetDraft[] = [];
  const seen = new Set<string>();
  for (const item of locked) {
    const id = String(item.id || item.name || `asset-${list.length}`);
    if (seen.has(id)) continue;
    seen.add(id);
    const saved = prompts[id] || {};
    list.push({
      id,
      name: String(saved.name || item.name || id),
      kind: String(item.kind || "资产"),
      desc: String(saved.desc || item.desc || ""),
      prompt: String(saved.prompt || item.prompt || ""),
      continuity: String(saved.continuity || item.continuity || ""),
    });
  }
  for (const item of assets.value) {
    if (item.kind !== "角色" && item.kind !== "场景" && item.kind !== "道具") continue;
    const id = item.kind === "角色" && item.id === "character-look" ? "character-look" : item.id;
    if (seen.has(id)) continue;
    seen.add(id);
    const saved = prompts[id] || {};
    list.push({
      id,
      name: String(saved.name || item.name || id),
      kind: String(item.kind || "资产"),
      desc: String(saved.desc || ""),
      prompt: String(saved.prompt || ""),
      continuity: String(saved.continuity || ""),
    });
  }
  editable.value = list;
}

function addAsset() {
  editable.value = [
    ...editable.value,
    { id: `asset-${Date.now()}`, name: t("assets.newCharacter"), kind: "角色", desc: "", prompt: "", continuity: "" },
  ];
}

async function save() {
  saving.value = true;
  note.value = "";
  try {
    await ws.saveAssets(editable.value);
    note.value = t("assets.saved");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("assets.saveFailed");
  } finally {
    saving.value = false;
  }
}

watch(
  () => [ws.payload.value.locked_assets, ws.payload.value.asset_prompts, assets.value],
  () => seedFromPayload(),
  { immediate: true, deep: true },
);

function stationPath(station: string) {
  return `/project/${route.params.id}/studio/${station}`;
}
</script>
