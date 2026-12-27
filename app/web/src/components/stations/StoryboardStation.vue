<template>
  <div>
    <section class="card">
      <h2>{{ t("sb.title") }}</h2>
      <t-button theme="primary" variant="base" v-if="ws.payload.value.script_confirmed && ws.characterReady.value && !ws.payload.value.storyboard?.length" @click="ws.makeStoryboard" :disabled="ws.busy.value">{{ t("sb.write") }}</t-button>
      <p v-else-if="!ws.payload.value.script_confirmed" class="muted">{{ t("sb.needScript") }}</p>
      <div v-if="ws.payload.value.storyboard?.length" class="card" style="padding: 12px">
        <h3>{{ t("sb.list") }}</h3>
        <t-table
          :row-key="'id'"
          :data="shotRows"
          :columns="shotColumns"
          size="small"
          :row-class-name="shotRowClass"
          table-layout="auto"
          @row-click="onShotRowClick"
        />
      </div>
      <div v-if="ws.payload.value.storyboard?.length" class="storyboard-board">
        <aside class="board-col">
          <h3>{{ t("sb.assets") }}</h3>
          <img v-if="ws.files.value.character_look" :src="ws.files.value.character_look" :alt="t('sb.lookAlt')" style="max-width: 100%; background: #f4f1ea" />
          <div v-for="item in ws.characterRenders.value" :key="item.url">
            <div class="muted">{{ item.name }}</div>
            <img :src="item.url" :alt="item.name" style="max-width: 100%; background: #f4f1ea" />
          </div>
          <div v-for="item in assets" :key="item.id" class="muted">{{ assetKind(item.kind) }} · {{ item.name }}</div>
          <p class="muted">{{ t("sb.lockHint") }}</p>
        </aside>
        <section class="board-col" v-if="current">
          <h3>{{ current.id }}</h3>
          <p>{{ current.visual }}</p>
          <p class="muted">{{ t("sb.seconds", { n: current.duration }) }} · {{ ws.shotStatus(current.id) }}</p>
          <p class="muted" v-if="current.dialogue">{{ t("sb.dialogue", { text: current.dialogue }) }}</p>
          <p class="muted" v-if="current.subtitle">{{ t("sb.subtitle", { text: current.subtitle }) }}</p>
          <p class="muted" v-if="current.camera">{{ t("sb.camera", { text: current.camera }) }}</p>
          <p class="muted" v-if="current.director_note">{{ t("sb.directorNote", { text: current.director_note }) }}</p>
          <div style="margin-top: 8px">
            <label>{{ t("sb.uploadLive") }}</label>
            <input type="file" accept="video/*" :disabled="liveBusy" @change="onLiveUpload($event, current.id)" />
            <p v-if="current.live_media" class="muted">{{ t("sb.liveUsing", { name: current.live_media }) }}</p>
            <p v-if="liveNote" class="muted">{{ liveNote }}</p>
          </div>
          <div class="row" style="margin-top: 8px">
            <t-button theme="default" variant="outline" type="button" :disabled="ws.busy.value" @click="applyDirector(current.id)">{{ t("sb.polish") }}</t-button>
            <router-link class="btn secondary" :to="canvasPath(current.id)">{{ t("sb.canvas") }}</router-link>
          </div>
          <p v-if="cooperationNote" class="muted">{{ cooperationNote }}</p>
          <div v-if="!ws.payload.value.preview_confirmed" style="margin-top: 8px">
            <label>{{ t("project.templateId") }}</label>
            <t-input v-model="ws.shotTemplate[current.id]" />
            <div class="row" style="margin-top: 8px">
              <t-button theme="default" variant="outline" @click="ws.applyShotTemplate(current.id)" :disabled="ws.busy.value || !ws.shotTemplate[current.id]">{{ t("project.applyTemplate") }}</t-button>
              <t-button theme="default" variant="outline" @click="ws.restoreShot(current.id)" :disabled="ws.busy.value">{{ t("project.restoreShot") }}</t-button>
            </div>
          </div>
          <div v-if="ws.payload.value.preview_confirmed" style="margin-top: 8px">
            <label>{{ t("sb.redrawLabel") }}</label>
            <t-input v-model="ws.redrawText[current.id]" :placeholder="t('sb.redrawPh')" />
            <t-button theme="default" variant="outline" @click="ws.redrawShot(current.id)" :disabled="ws.busy.value || !ws.redrawText[current.id]">{{ t("sb.redraw") }}</t-button>
          </div>
        </section>
        <aside class="board-col">
          <h3>{{ t("sb.preview") }}</h3>
          <img v-if="current && thumbs[current.id]" :src="thumbs[current.id]" :alt="t('sb.thumbAlt', { id: current.id })" style="max-width: 100%; border-radius: 8px; background: #f4f1ea; margin-bottom: 8px" />
          <video v-if="ws.files.value.preview" :src="ws.files.value.preview" controls></video>
          <p class="muted">{{ currentReview }}</p>
          <div v-if="currentReviewDetail?.remaining?.length" class="muted">
            <strong>{{ t("sb.remaining") }}</strong>
            <div v-for="(issue, index) in currentReviewDetail.remaining" :key="'rm-' + index">{{ issue.detail || issue }}</div>
          </div>
          <t-button theme="primary" variant="base" @click="ws.makePreview" :disabled="ws.busy.value">{{ t("sb.makePreview") }}</t-button>
          <div class="row" v-if="ws.files.value.preview">
            <t-button theme="primary" variant="base" @click="ws.confirmPreview" :disabled="ws.payload.value.preview_confirmed">{{ t("sb.confirmPreview") }}</t-button>
          </div>
        </aside>
      </div>
      <div v-if="ws.payload.value.storyboard?.length" class="embla thumb-strip" ref="emblaRef">
        <div class="embla__container">
          <button
            v-for="shot in ws.payload.value.storyboard"
            :key="shot.id"
            type="button"
            class="thumb embla__slide"
            :class="{ active: shot.id === ws.selectedShot.value }"
            @click="ws.selectedShot.value = shot.id"
          >
            <img v-if="thumbs[shot.id]" :src="thumbs[shot.id]" :alt="shot.id" />
            <span>{{ shot.id }}</span>
            <span class="muted">{{ ws.shotStatus(shot.id) }}</span>
          </button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute } from "vue-router";
import type { PrimaryTableCol } from "tdesign-vue-next";
import useEmblaCarousel from "embla-carousel-vue";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const route = useRoute();
const [emblaRef] = useEmblaCarousel({ dragFree: true, containScroll: "trimSnaps" });
const cooperationNote = ref("");
const liveBusy = ref(false);
const liveNote = ref("");
const shotRows = computed(() => (ws.payload.value.storyboard || []) as Record<string, any>[]);
const shotColumns: PrimaryTableCol[] = [
  { colKey: "id", title: () => t("sb.shot") },
  { colKey: "visual", title: () => t("sb.visual") },
  { colKey: "duration", title: () => t("sb.duration"), cell: (_h: any, { row }: any) => t("sb.seconds", { n: row.duration }) },
  { colKey: "status", title: () => t("sb.status"), cell: (_h: any, { row }: any) => ws.shotStatus(row.id) },
  { colKey: "review", title: () => t("sb.review"), cell: (_h: any, { row }: any) => reviewFor(row.id) },
];
function shotRowClass({ row }: { row: Record<string, any> }) {
  return row.id === current.value?.id ? "sb-row-active" : "";
}
function onShotRowClick(context: { row: Record<string, any> }) {
  if (context?.row?.id) ws.selectedShot.value = String(context.row.id);
}

function assetKind(kind: string) {
  const key = `assetKind.${kind}`;
  const value = t(key);
  return value === key ? kind : value;
}

async function onLiveUpload(event: Event, shotId: string) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  liveBusy.value = true;
  liveNote.value = "";
  try {
    await ws.uploadShotLive(shotId, file);
    liveNote.value = t("sb.liveDone", { id: shotId });
  } catch (err) {
    liveNote.value = err instanceof Error ? err.message : t("sb.liveFailed");
  } finally {
    liveBusy.value = false;
    input.value = "";
  }
}

function canvasPath(shotId: string) {
  return `/project/${route.params.id}/studio/canvas?shot=${encodeURIComponent(shotId)}`;
}

async function applyDirector(shotId: string) {
  cooperationNote.value = "";
  try {
    await ws.applyDirectorToShot(shotId);
    cooperationNote.value = t("sb.polished", { id: shotId });
  } catch (err) {
    cooperationNote.value = err instanceof Error ? err.message : t("sb.polishFailed");
  }
}
const thumbs = computed(() => ws.workspace.value?.thumbs || {});
const assets = computed(() => ws.workspace.value?.assets || []);
const current = computed(() => {
  const shots = (ws.payload.value.storyboard || []) as Record<string, any>[];
  return shots.find((item) => item.id === ws.selectedShot.value) || shots[0];
});
const currentReviewDetail = computed(() => ws.visionShots.value.find((item) => item.shot_id === current.value?.id));
const currentReview = computed(() => {
  const shot = currentReviewDetail.value;
  return shot?.note || ws.payload.value.vision_note || t("sb.reviewEmpty");
});

function reviewFor(shotId: string) {
  const shot = ws.visionShots.value.find((item) => item.shot_id === shotId);
  if (!shot) return t("sb.pending");
  if (shot.ok) return shot.note || t("sb.pass");
  const count = shot.remaining?.length || 0;
  return count ? t("sb.problems", { note: shot.note || t("sb.remainingShort"), count }) : shot.note || t("sb.problemsPlain");
}
</script>
