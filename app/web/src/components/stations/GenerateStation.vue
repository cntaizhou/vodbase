<template>
  <div>
    <section class="card" v-if="ws.payload.value.vision_note || ws.visionReviews.value.length">
      <h2>{{ t("gen.visionTitle") }}</h2>
      <p class="muted">{{ ws.payload.value.vision_note || t("gen.visionHint") }}</p>
      <div v-for="shot in ws.visionShots.value" :key="'shot-' + shot.shot_id" class="muted">
        <div>{{ t("sb.shot") }} {{ shot.shot_id }}: {{ shot.note || (shot.ok ? t("gen.visionPass") : t("gen.visionRemain")) }}</div>
        <div v-for="(issue, index) in shot.remaining || []" :key="shot.shot_id + '-' + index">
          {{ t("sb.remaining") }} {{ issue.detail || issue }}
        </div>
      </div>
      <div v-for="item in ws.visionReviews.value" :key="item.id" class="muted">
        {{ item.created_at }} · {{ t("sb.shot") }} {{ item.shot_id || t("gen.allShots") }} · {{ item.summary }}
        <span v-if="item.skipped"> · {{ t("gen.skipped") }}</span>
      </div>
    </section>
    <section class="card">
      <h2>{{ t("gen.finalTitle") }}</h2>
      <p v-if="!ws.payload.value.preview_confirmed" class="muted">{{ t("gen.needPreview") }}</p>
      <p>{{ t("gen.willGenerate", { n: ws.payload.value.generate_plan?.shot_count || ws.payload.value.storyboard?.length }) }}</p>
      <p>{{ t("gen.modelShots", { n: ws.payload.value.generate_plan?.model_shots ?? 0 }) }}</p>
      <t-button theme="primary" variant="base" @click="ws.generate" :disabled="ws.busy.value || !ws.payload.value.preview_confirmed">{{ t("gen.start") }}</t-button>
      <video v-if="ws.files.value.picture && !ws.files.value.film" :src="ws.files.value.picture" controls></video>
      <details style="margin-top: 12px">
        <summary>{{ t("gen.routes") }}</summary>
        <div v-for="shot in ws.payload.value.storyboard || []" :key="shot.id" class="muted">{{ shot.id }} · {{ t("gen.routeAssigned") }}</div>
        <div v-for="item in ws.workspace.value?.reserved || []" :key="item.id" class="muted">{{ item.name }} · {{ item.status }} · {{ item.note }}</div>
      </details>
    </section>

    <section class="card" v-if="(ws.payload.value.storyboard || []).length">
      <h2>{{ t("gen.videoTitle") }}</h2>
      <p class="muted">{{ t("gen.videoHint") }}</p>
      <div class="row" style="align-items: flex-end; margin-bottom: 8px">
        <div>
          <label style="margin-top: 0">{{ t("gen.lemoStyle") }}</label>
          <t-select v-model="lemoStyle" filterable style="width: 260px">
            <t-option value="">{{ t("gen.lemoDefaultStyle") }}</t-option>
            <t-option v-for="item in lemoStyles" :key="item.slug" :value="item.slug">
              {{ item.cn || item.en }} · {{ item.category_cn || item.category_en }}
            </t-option>
          </t-select>
        </div>
        <span class="muted" style="font-size: 12px">{{ t("gen.lemoStyleHint") }}</span>
      </div>
      <p v-if="!ws.payload.value.preview_confirmed" class="muted" style="font-size: 12px">{{ t("gen.videoNeedPreview") }}</p>
      <p v-if="videoNote" class="muted">{{ videoNote }}</p>
      <div class="table-wrap" style="margin-top: 8px">
        <t-table :row-key="'id'" :data="shotRows" :columns="shotColumns" size="small" table-layout="auto">
          <template #shot="{ row }">
            <strong>{{ row.id }}</strong>
            <div class="muted">{{ row.visual }}</div>
          </template>
          <template #status="{ row }">{{ shotState(row.id).status || "—" }}</template>
          <template #route="{ row }">{{ row.route || shotState(row.id).route || "—" }}</template>
          <template #engine="{ row }">{{ shotState(row.id).engine || "—" }}</template>
          <template #actions="{ row }">
            <div class="row" style="gap: 6px; flex-wrap: nowrap">
              <t-button size="small" variant="outline" :loading="cineBusy === row.id" :disabled="!!videoBusy || !!cineBusy || ws.busy.value" @click="runCinetic(row.id)">{{ t("gen.cineticBtn") }}</t-button>
              <t-button size="small" variant="outline" :loading="lemoBusy === row.id" :disabled="!!videoBusy || !!cineBusy || !!lemoBusy || ws.busy.value" @click="runLemo(row.id)">{{ t("gen.lemoBtn") }}</t-button>
              <t-button size="small" variant="outline" :loading="videoBusy === row.id + ':preview'" :disabled="!!videoBusy || !!cineBusy || ws.busy.value" @click="runVideo(row.id, 'preview')">{{ t("gen.videoPreview") }}</t-button>
              <t-button size="small" theme="primary" :loading="videoBusy === row.id + ':final'" :disabled="!!videoBusy || ws.busy.value || !ws.payload.value.preview_confirmed" @click="runVideo(row.id, 'final')">{{ t("gen.videoFinal") }}</t-button>
            </div>
          </template>
        </t-table>
      </div>
    </section>
    <ArtStyleLibrary v-if="styleKinds.includes(String(ws.project.value?.kind || ''))" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import type { PrimaryTableCol } from "tdesign-vue-next";
import { api } from "../../api/client";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";
import ArtStyleLibrary from "./ArtStyleLibrary.vue";

const ws = useWorkspace();
const styleKinds = ["anime", "graphic", "promo", "social"];
const shotRows = computed(() => (ws.payload.value.storyboard || []) as Record<string, any>[]);
const shotColumns: PrimaryTableCol[] = [
  { colKey: "shot", title: () => t("gen.shotCol") },
  { colKey: "status", title: () => t("gen.statusCol") },
  { colKey: "route", title: () => t("gen.routeCol") },
  { colKey: "engine", title: () => t("gen.engineCol") },
  { colKey: "actions", title: () => t("models.actions") },
];
const videoBusy = ref("");
const cineBusy = ref("");
const lemoBusy = ref("");
const videoNote = ref("");
const lemoStyles = ref<{ slug: string; en: string; cn: string; category_cn: string; category_en: string }[]>([]);
const lemoStyle = ref("");

onMounted(async () => {
  try {
    const data = await api<{ items: typeof lemoStyles.value }>("/api/lemo/styles");
    lemoStyles.value = data.items || [];
  } catch {
    lemoStyles.value = [];
  }
});

async function runLemo(shotId: string) {
  lemoBusy.value = shotId;
  videoNote.value = t("gen.lemoBusy");
  const mode: "preview" | "final" = ws.payload.value.preview_confirmed ? "final" : "preview";
  try {
    await ws.generateShotLemo(shotId, mode, lemoStyle.value);
    videoNote.value = t("gen.lemoDone");
  } catch (err) {
    videoNote.value = `${t("gen.lemoFailed")}：${err instanceof Error ? err.message : ""}`;
  } finally {
    lemoBusy.value = "";
  }
}

function shotState(shotId: string) {
  const shots = (ws.payload.value.shots || {}) as Record<string, Record<string, unknown>>;
  return shots[String(shotId)] || {};
}

async function runCinetic(shotId: string) {
  cineBusy.value = shotId;
  videoNote.value = t("gen.cineticBusy");
  const mode: "preview" | "final" = ws.payload.value.preview_confirmed ? "final" : "preview";
  try {
    await ws.generateShotCinetic(shotId, mode);
    videoNote.value = t("gen.cineticDone");
  } catch (err) {
    videoNote.value = `${t("gen.cineticFailed")}：${err instanceof Error ? err.message : ""}`;
  } finally {
    cineBusy.value = "";
  }
}

async function runVideo(shotId: string, mode: "preview" | "final") {
  videoBusy.value = `${shotId}:${mode}`;
  videoNote.value = t("gen.videoBusy");
  try {
    await ws.generateShotVideo(shotId, mode);
    videoNote.value = t("gen.videoDone");
  } catch (err) {
    videoNote.value = `${t("gen.videoFailed")}：${err instanceof Error ? err.message : ""}`;
  } finally {
    videoBusy.value = "";
  }
}
</script>
