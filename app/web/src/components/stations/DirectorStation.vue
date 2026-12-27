<template>
  <div>
    <section class="card">
      <h2>{{ t("project.styleLock") }}</h2>
      <p class="muted">{{ ws.styleLockText.value }}</p>
      <div v-if="!ws.payload.value.storyboard?.length">
        <label>{{ t("create.director") }}</label>
        <t-select :placeholder="t('create.directorNone')"  v-model="ws.directorPreset.value">
          <t-option value="">{{ t("create.directorNone") }}</t-option>
          <t-option v-for="item in ws.directors.value" :key="item.id" :value="item.id">{{ item.nameZh }}</t-option>
        </t-select>
        <label>{{ t("create.borrow") }}</label>
        <t-select :placeholder="t('create.directorNone')"  v-model="ws.directorBorrow.value">
          <t-option value="">{{ t("create.directorNone") }}</t-option>
          <t-option v-for="item in ws.directors.value" :key="'pb-' + item.id" :value="item.id">{{ item.nameZh }}</t-option>
        </t-select>
        <label>{{ t("create.borrowDim") }}</label>
        <t-select :placeholder="t('create.directorNone')"  v-model="ws.borrowDim.value">
          <t-option value="">{{ t("create.directorNone") }}</t-option>
          <t-option v-for="item in ws.dims.value" :key="'pd-' + item" :value="item">{{ item }}</t-option>
        </t-select>
        <label>{{ t("create.light") }}</label>
        <t-select :placeholder="t('create.baseline')"  v-model="ws.lightPreset.value">
          <t-option value="">{{ t("create.baseline") }}</t-option>
          <t-option v-for="item in ws.lights.value" :key="'pl-' + item.id" :value="item.id">{{ item.nameZh }}</t-option>
        </t-select>
        <label>{{ t("create.aesthetic") }}</label>
        <t-select :placeholder="t('create.baseline')"  v-model="ws.aestheticPreset.value">
          <t-option value="">{{ t("create.baseline") }}</t-option>
          <t-option v-for="item in ws.aesthetics.value" :key="'pa-' + item.id" :value="item.id">{{ item.nameZh }}</t-option>
        </t-select>
        <t-button theme="default" variant="outline" style="margin-top: 10px" @click="ws.saveDirectorLock" :disabled="ws.busy.value">{{ t("project.saveStyle") }}</t-button>
      </div>
      <p v-else class="muted">{{ t("project.styleFrozen") }}</p>
      <p class="muted">{{ t("director.antiCrash") }}</p>
    </section>
    <section class="card" v-if="shots.length">
      <h2>{{ t("director.shotsTitle") }}</h2>
      <p class="muted">{{ t("director.shotsLead") }}</p>
      <label>{{ t("director.pickShot") }}</label>
      <t-select v-model="shotId">
        <t-option v-for="shot in shots" :key="shot.id" :value="shot.id">{{ shot.id }} · {{ String(shot.visual || "").slice(0, 24) }}</t-option>
      </t-select>
      <div v-if="current">
        <p class="muted">{{ t("director.currentNote") }}: {{ current.director_note || t("director.notWritten") }}<span v-if="current.director_source">（{{ current.director_source }}）</span></p>
        <p class="muted">{{ t("director.cameraLight") }}: {{ current.camera || t("director.notWritten") }} · {{ t("sb.duration") }}: {{ t("sb.seconds", { n: current.duration }) }}</p>
      </div>
      <t-button theme="primary" variant="base" style="margin-top: 10px" @click="apply" :disabled="ws.busy.value">{{ t("director.applyShot") }}</t-button>
      <p v-if="note" class="muted">{{ note }}</p>
    </section>
    <ArtStyleLibrary v-if="styleKinds.includes(String(ws.project.value?.kind || ''))" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";
import ArtStyleLibrary from "./ArtStyleLibrary.vue";

const ws = useWorkspace();
const styleKinds = ["anime", "graphic", "promo", "social"];
const shotId = ref("");
const note = ref("");
const shots = computed(() => (ws.payload.value.storyboard || []) as Record<string, any>[]);
const current = computed(() => shots.value.find((item) => item.id === shotId.value));

watch(
  shots,
  (list) => {
    if (list.length && !list.some((item) => item.id === shotId.value)) shotId.value = String(list[0].id);
  },
  { immediate: true },
);

async function apply() {
  if (!shotId.value) return;
  note.value = "";
  try {
    await ws.applyDirectorToShot(shotId.value);
    note.value = t("director.applied", { id: shotId.value });
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("director.applyFailed");
  }
}
</script>
