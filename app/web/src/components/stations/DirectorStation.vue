<template>
  <div>
    <section class="card">
      <h2>{{ t("project.styleLock") }}</h2>
      <p class="muted">{{ ws.styleLockText.value }}</p>
      <div v-if="!ws.payload.value.storyboard?.length">
        <label>{{ t("create.director") }}</label>
        <select v-model="ws.directorPreset.value">
          <option value="">{{ t("create.directorNone") }}</option>
          <option v-for="item in ws.directors.value" :key="item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <label>{{ t("create.borrow") }}</label>
        <select v-model="ws.directorBorrow.value">
          <option value="">{{ t("create.directorNone") }}</option>
          <option v-for="item in ws.directors.value" :key="'pb-' + item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <label>{{ t("create.borrowDim") }}</label>
        <select v-model="ws.borrowDim.value">
          <option value="">{{ t("create.directorNone") }}</option>
          <option v-for="item in ws.dims.value" :key="'pd-' + item" :value="item">{{ item }}</option>
        </select>
        <label>{{ t("create.light") }}</label>
        <select v-model="ws.lightPreset.value">
          <option value="">{{ t("create.baseline") }}</option>
          <option v-for="item in ws.lights.value" :key="'pl-' + item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <label>{{ t("create.aesthetic") }}</label>
        <select v-model="ws.aestheticPreset.value">
          <option value="">{{ t("create.baseline") }}</option>
          <option v-for="item in ws.aesthetics.value" :key="'pa-' + item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <button class="secondary" style="margin-top: 10px" @click="ws.saveDirectorLock" :disabled="ws.busy.value">{{ t("project.saveStyle") }}</button>
      </div>
      <p v-else class="muted">{{ t("project.styleFrozen") }}</p>
      <p class="muted">{{ t("director.antiCrash") }}</p>
    </section>
    <section class="card" v-if="shots.length">
      <h2>{{ t("director.shotsTitle") }}</h2>
      <p class="muted">{{ t("director.shotsLead") }}</p>
      <label>{{ t("director.pickShot") }}</label>
      <select v-model="shotId">
        <option v-for="shot in shots" :key="shot.id" :value="shot.id">{{ shot.id }} · {{ String(shot.visual || "").slice(0, 24) }}</option>
      </select>
      <div v-if="current">
        <p class="muted">{{ t("director.currentNote") }}: {{ current.director_note || t("director.notWritten") }}<span v-if="current.director_source">（{{ current.director_source }}）</span></p>
        <p class="muted">{{ t("director.cameraLight") }}: {{ current.camera || t("director.notWritten") }} · {{ t("sb.duration") }}: {{ t("sb.seconds", { n: current.duration }) }}</p>
      </div>
      <button style="margin-top: 10px" @click="apply" :disabled="ws.busy.value">{{ t("director.applyShot") }}</button>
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
