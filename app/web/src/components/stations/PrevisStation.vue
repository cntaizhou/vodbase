<template>
  <div>
    <section class="card">
      <h2>{{ t("previs.title") }}</h2>
      <p class="muted">{{ t("previs.lead") }}</p>
      <div class="banner">
        <div>{{ t("previs.blender") }}: {{ previs.available ? t("previs.available") : t("previs.missing") }}</div>
        <div v-if="previs.blender" class="muted">{{ previs.blender }}</div>
        <div v-if="previs.note">{{ previs.note }}</div>
      </div>
      <p class="muted"><strong>{{ t("previs.fallbackTitle") }}:</strong>{{ previs.fallback }}</p>
      <div class="row">
        <t-button theme="primary" variant="base" type="button" :disabled="ws.busy.value" @click="save">{{ t("previs.save") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="lineBusy" @click="submitBackground">{{ t("previs.background") }}</t-button>
        <router-link class="btn secondary" :to="stationPath('character')">{{ t("station.character") }}</router-link>
        <router-link class="btn secondary" :to="stationPath('storyboard')">{{ t("station.storyboard") }}</router-link>
      </div>
      <p v-if="note" class="muted">{{ note }}</p>
      <p v-if="previs.saved" class="muted">{{ t("previs.saved", { file: previs.file }) }}</p>
    </section>
    <section class="card">
      <h2>{{ t("previs.shotsTitle") }}</h2>
      <p v-if="!previs.shots.length" class="muted">{{ t("previs.shotsEmpty") }}</p>
      <div v-for="shot in previs.shots" :key="shot.id" class="cue-row">
        <strong>{{ shot.id }} · {{ t("sb.seconds", { n: shot.duration }) }}</strong>
        <div v-if="shot.frame_url || shot.frame" class="row" style="margin: 8px 0">
          <img :src="shot.frame_url || shot.frame" :alt="shot.id + ' — ' + t('previs.frame')" style="max-width: 240px; border-radius: 8px; background: #f4f1ea" />
          <span class="muted">{{ shot.frame_url ? t("previs.frame") : shot.frame }}</span>
        </div>
        <p>{{ shot.visual }}</p>
        <p v-if="shot.camera" class="muted">{{ t("previs.camera") }}: {{ shot.camera }}</p>
        <p class="muted">{{ t("previs.blocking") }}: {{ shot.blocking }}</p>
      </div>
      <div v-if="previs.blender_frames?.length" style="margin-top: 10px">
        <strong>{{ t("previs.blenderFrames") }}</strong>
        <div class="row" style="margin-top: 6px">
          <img v-for="url in previs.blender_frames" :key="url" :src="url" :alt="t('previs.blenderFrames')" style="max-width: 200px; border-radius: 8px" />
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute } from "vue-router";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const route = useRoute();
const note = ref("");
const lineBusy = ref(false);
const previs = computed(
  () =>
    ws.workspace.value?.previs || {
      available: false,
      blender: "",
      note: "预演信息还没有读出来。",
      fallback: "没有 Blender 时，改用二维定妆、连戏锁和分镜试看。",
      shots: [],
      saved: false,
      file: "预演.json",
    },
);

function stationPath(station: string) {
  return `/project/${route.params.id}/studio/${station}`;
}

async function save() {
  note.value = "";
  try {
    await ws.writePrevis();
    note.value = t("previs.savedNote");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("previs.saveFailed");
  }
}

async function submitBackground() {
  lineBusy.value = true;
  note.value = "";
  try {
    await ws.submitLine("previs");
    note.value = t("previs.bgSubmitted");
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("previs.bgFailed");
  } finally {
    lineBusy.value = false;
  }
}
</script>
