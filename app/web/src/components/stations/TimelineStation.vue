<template>
  <div>
    <section class="card">
      <h2>{{ t("tl.title") }}</h2>
      <p class="muted">{{ t("tl.lead") }}</p>
      <div class="timeline">
        <div class="track">
          <strong>{{ t("tl.picture") }}</strong>
          <div class="track-row">
            <div v-for="shot in draft" :key="'p-' + shot.id" class="clip" :style="{ flexGrow: Number(shot.duration) || 1 }">
              {{ shot.id }} · {{ t("tl.secShort", { n: shot.duration }) }}
            </div>
            <div v-for="item in codeFilm" :key="'cf-' + item.engine" class="clip" :style="{ flexGrow: Number(item.seconds) || 1, background: '#1f4d3a', color: '#f4f1ea' }">
              {{ t("tl.codeFilmClip", { name: item.name || item.engine, n: item.seconds || 0 }) }}
            </div>
          </div>
        </div>
        <div class="track">
          <strong>{{ t("tl.voice") }}</strong>
          <div class="track-row">
            <div class="clip wide">{{ ws.payload.value.voice_locked ? t("tl.voiceLocked") : t("tl.voiceUnlocked") }}</div>
            <div class="clip wide" v-if="ws.payload.value.voice_done">{{ t("tl.voiceDone") }}</div>
          </div>
        </div>
        <div class="track">
          <strong>{{ t("tl.subtitle") }}</strong>
          <div class="track-row">
            <div v-for="(cue, index) in ws.cueDraft.value" :key="'c-' + index" class="clip">{{ cue.text }}</div>
          </div>
        </div>
      </div>
      <audio v-if="ws.files.value.voice" :src="ws.files.value.voice" controls></audio>
      <div v-if="draft.length" style="margin-top: 14px">
        <h3>{{ t("tl.perShot") }}</h3>
        <div v-for="(shot, index) in draft" :key="'edit-' + shot.id" class="row" style="margin: 6px 0">
          <strong style="width: 60px">{{ shot.id }}</strong>
          <span class="muted" style="flex: 1; min-width: 120px">{{ shot.visual }}</span>
          <t-input-number v-model="shot.duration" min="0.5" step="0.1" theme="normal" style="width: 110px" />
          <span class="muted">{{ t("overview.sec") }}</span>
          <t-button theme="default" variant="outline" type="button" :disabled="index === 0 || saving" @click="move(index, -1)">{{ t("tl.moveUp") }}</t-button>
          <t-button theme="default" variant="outline" type="button" :disabled="index === draft.length - 1 || saving" @click="move(index, 1)">{{ t("tl.moveDown") }}</t-button>
        </div>
        <div class="row">
          <t-button theme="primary" variant="base" type="button" :disabled="saving || !changed" @click="save">{{ saving ? t("common.saving") : t("tl.save") }}</t-button>
          <t-button theme="default" variant="outline" type="button" :disabled="saving || !changed" @click="reset">{{ t("tl.reset") }}</t-button>
          <span class="muted">{{ t("tl.total", { n: total }) }}</span>
        </div>
        <p v-if="note" class="muted">{{ note }}</p>
      </div>
    </section>
    <section class="card">
      <h2>{{ t("tl.toolsTitle") }}</h2>
      <p class="muted">{{ t("tl.toolsHint") }}</p>
      <div v-if="ws.payload.value.timeline_tools" class="muted">
        <div v-if="ws.payload.value.timeline_tools.desilence">{{ t("tl.lastDesilence") }}: {{ ws.payload.value.timeline_tools.desilence.updated_at }} ({{ ws.payload.value.timeline_tools.desilence.engine }})</div>
        <div v-if="ws.payload.value.timeline_tools.loudness">{{ t("tl.lastLoudness") }}: {{ ws.payload.value.timeline_tools.loudness.updated_at }}</div>
      </div>
      <p v-if="ws.payload.value.film_modified_note" class="muted">{{ ws.payload.value.film_modified_note }}</p>
      <div class="row">
        <t-button theme="default" variant="outline" type="button" :disabled="ws.busy.value" @click="ws.removeSilence()">{{ t("tl.desilence") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="ws.busy.value" @click="ws.normalizeLoudness()">{{ t("tl.loudness") }}</t-button>
      </div>
    </section>
    <section class="card" v-if="codeOutputs.length">
      <h2>{{ t("tl.codeFilmTitle") }}</h2>
      <p class="muted">{{ t("tl.codeFilmHint") }}</p>
      <div v-for="item in codeOutputs" :key="'co-' + item.engine" class="list-row">
        <div class="list-row-main">
          <strong>{{ item.name }}</strong>
          <span class="muted"> · {{ item.mode === "final" ? t("tl.codeFilmModeFinal") : t("tl.codeFilmModeDraft") }} · {{ t("tl.secShort", { n: item.seconds }) }} · {{ item.file }}</span>
        </div>
        <div class="row" style="flex-wrap: nowrap; gap: 8px">
          <span class="status-pill" :class="item.attached ? 'ok' : ''">{{ item.attached ? t("tl.codeFilmIn") : t("tl.codeFilmOut") }}</span>
          <t-button theme="default" variant="outline" size="small" type="button" :disabled="codeBusy || ws.busy.value" @click="toggleCode(item)">{{ item.attached ? t("tl.codeFilmRemove") : t("tl.codeFilmAdd") }}</t-button>
        </div>
      </div>
      <p v-if="codeNote" class="muted">{{ codeNote }}</p>
    </section>
    <section class="card">
      <h2>{{ t("tl.audioTitle") }}</h2>
      <p class="muted">{{ t("tl.audioHint") }}</p>
      <div v-if="ws.payload.value.bgm_sfx?.mixed" class="banner">{{ t("tl.mixed", { bgm: (ws.payload.value.bgm_sfx.bgm || []).join("、") || t("tl.none"), sfx: ws.payload.value.bgm_sfx.sfx || 0 }) }}</div>
      <p v-else-if="ws.payload.value.bgm_sfx?.note" class="muted">{{ ws.payload.value.bgm_sfx.note }}</p>
      <div class="cue-row" style="margin-bottom: 10px">
        <strong>{{ t("tl.reelcueTitle") }}</strong>
        <p class="muted" style="font-size: 12px">{{ t("tl.reelcueHint") }}</p>
        <div class="row" style="align-items: center">
          <t-button variant="outline" type="button" :disabled="ws.busy.value || reelcueBusy" @click="runReelcue">{{ reelcueBusy ? t("common.loading") : t("tl.reelcueBtn") }}</t-button>
          <span v-if="reelcueStats" class="muted">{{ reelcueStats }}</span>
          <span v-if="ws.payload.value.auto_duck" class="status-pill ok">{{ t("tl.reelcueDuckOn") }}</span>
        </div>
        <p v-if="reelcueNote" class="muted">{{ reelcueNote }}</p>
      </div>
      <div class="cue-row" style="margin-bottom: 10px">
        <strong>{{ t("tl.bgmSynthTitle") }}</strong>
        <p class="muted" style="font-size: 12px">{{ t("tl.aceBgmHint") }}</p>
        <p class="muted" style="font-size: 12px">{{ t("tl.bgmSynthHint") }}</p>
        <div class="row" style="align-items: flex-end">
          <div>
            <label style="margin-top: 0">{{ t("tl.bgmMood") }}</label>
            <t-select v-model="bgmMood" style="width: 140px">
              <t-option value="calm">{{ t("tl.bgmMood.calm") }}</t-option>
              <t-option value="warm">{{ t("tl.bgmMood.warm") }}</t-option>
              <t-option value="bright">{{ t("tl.bgmMood.bright") }}</t-option>
              <t-option value="tense">{{ t("tl.bgmMood.tense") }}</t-option>
            </t-select>
          </div>
          <t-button theme="primary" variant="base" type="button" :disabled="ws.busy.value || bgmBusy" @click="runBgmSynth('ace-step')">{{ bgmBusy ? t("common.loading") : t("tl.aceBgmGenerate") }}</t-button>
          <t-button theme="default" variant="outline" type="button" :disabled="ws.busy.value || bgmBusy" @click="runBgmSynth('local')">{{ t("tl.bgmGenerate") }}</t-button>
        </div>
        <p v-if="bgmNote" class="muted">{{ bgmNote }}</p>
      </div>
      <h3>{{ t("tl.bgm") }}</h3>
      <input type="file" accept="audio/*" :disabled="audioBusy" @change="onUpload($event, 'bgm')" />
      <p v-if="!bgmAssets.length" class="muted">{{ t("tl.bgmEmpty") }}</p>
      <div v-for="item in bgmAssets" :key="'bgm-' + item.name" class="row" style="justify-content: space-between; margin: 6px 0">
        <audio :src="item.url" controls style="max-width: 260px" />
        <span class="muted">{{ item.name }} · {{ t("sb.seconds", { n: item.seconds }) }}</span>
        <t-button theme="default" variant="outline" type="button" :disabled="audioBusy" @click="remove(item.kind, item.name)">{{ t("common.delete") }}</t-button>
      </div>
      <h3>{{ t("tl.sfx") }}</h3>
      <input type="file" accept="audio/*" :disabled="audioBusy" @change="onUpload($event, 'sfx')" />
      <p v-if="!sfxAssets.length" class="muted">{{ t("tl.sfxEmpty") }}</p>
      <div v-for="item in sfxAssets" :key="'sfx-' + item.name" class="row" style="margin: 6px 0">
        <span style="min-width: 160px">{{ item.name }}</span>
        <audio :src="item.url" controls style="max-width: 220px" />
        <span class="muted">{{ t("tl.sfxAt") }}</span>
        <t-input-number v-model="sfxStarts[item.file]" min="0" step="0.1" theme="normal" style="width: 110px" />
        <span class="muted">{{ t("overview.sec") }}</span>
        <t-button theme="default" variant="outline" type="button" :disabled="audioBusy" @click="remove(item.kind, item.name)">{{ t("common.delete") }}</t-button>
      </div>
      <div v-if="sfxAssets.length" class="row" style="margin-top: 8px">
        <t-button theme="primary" variant="base" type="button" :disabled="audioBusy" @click="saveSfx">{{ t("tl.saveSfx") }}</t-button>
      </div>
      <p v-if="audioNote" class="muted">{{ audioNote }}</p>
    </section>
    <section class="card" v-if="ws.payload.value.needs_recut">
      <h2>{{ t("tl.recutTitle") }}</h2>
      <p class="muted">{{ t("tl.recutHint") }}</p>
      <t-button theme="primary" variant="base" @click="ws.recutFilm" :disabled="ws.busy.value">{{ t("tl.recut") }}</t-button>
    </section>
    <section class="card" v-if="ws.files.value.film">
      <h2>{{ t("tl.filmTitle") }}</h2>
      <video :ref="bindPlayer" :src="ws.files.value.film" controls></video>
      <div class="row" style="margin: 8px 0">
        <span class="muted">{{ t("tl.filmVersion") }}:</span>
        <t-select :placeholder="t('tl.unlabeled')"  v-model="filmVersion" style="max-width: 180px">
          <t-option value="">{{ t("tl.unlabeled") }}</t-option>
          <t-option value="粗剪">{{ t("tl.v.rough") }}</t-option>
          <t-option value="导演版">{{ t("tl.v.director") }}</t-option>
          <t-option value="交付版">{{ t("tl.v.delivery") }}</t-option>
        </t-select>
        <t-button theme="default" variant="outline" type="button" :disabled="ws.busy.value" @click="saveFilmVersion">{{ t("tl.markVersion") }}</t-button>
        <span v-if="ws.payload.value.film_version" class="muted">{{ t("writer.current") }}: {{ ws.payload.value.film_version }}</span>
      </div>
      <p class="muted">{{ t("tl.reviewHint") }}</p>
      <label>{{ t("tl.timecode") }}</label>
      <t-input-number v-model="ws.noteTime.value" step="0.1" min="0" theme="normal" />
      <label>{{ t("tl.note") }}</label>
      <t-textarea v-model="ws.noteText.value" :autosize="{ minRows: 3 }" />
      <div class="row" style="margin-top: 10px">
        <t-button theme="default" variant="outline" @click="ws.useCurrentTime">{{ t("tl.useTime") }}</t-button>
        <t-button theme="default" variant="outline" @click="ws.addReviewNote" :disabled="ws.busy.value || !ws.noteText.value.trim()">{{ t("tl.addNote") }}</t-button>
      </div>
      <div v-for="(item, index) in ws.reviewNotes.value" :key="index" class="muted">
        {{ t("tl.reviewLine", { time: item.time ?? 0, shot: item.shot_id ? " · " + item.shot_id : "", text: item.text }) }}
      </div>
      <t-button theme="primary" variant="base" v-if="ws.pendingReviewNotes.value.length && !ws.payload.value.existing_media" @click="ws.remakeNoted" :disabled="ws.busy.value">{{ t("tl.remakeNoted") }}</t-button>
      <label>{{ t("tl.clientNote") }}</label>
      <t-textarea v-model="ws.clientText.value" :autosize="{ minRows: 2 }" />
      <t-button theme="default" variant="outline" @click="ws.recordClientNote" :disabled="ws.busy.value || !ws.clientText.value.trim()">{{ t("tl.recordClient") }}</t-button>
      <div v-for="(item, index) in ws.clientNotes.value" :key="'c' + index" class="muted">{{ t("tl.clientRecorded", { text: item.text }) }}</div>
      <t-button theme="primary" variant="base" @click="ws.confirmFilm" :disabled="ws.payload.value.film_confirmed || !ws.payload.value.voice_locked || ws.payload.value.needs_recut || ws.payload.value.needs_reproofread">{{ t("tl.confirmFilm") }}</t-button>
    </section>
    <section class="card">
      <h2>{{ t("workbench.cut") }}</h2>
      <p class="muted">{{ t("tl.cutHint") }}</p>
      <CutView />
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import CutView from "../../views/CutView.vue";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
type DraftShot = { id: string; duration: number; visual: string };
type AudioAsset = { kind: string; name: string; folder: string; file: string; seconds: number; url: string };

const audioBusy = ref(false);
const bgmBusy = ref(false);
const bgmMood = ref("calm");
const bgmNote = ref("");
const reelcueBusy = ref(false);
const reelcueNote = ref("");
const reelcueStats = ref("");
const audioNote = ref("");
const codeBusy = ref(false);
const codeNote = ref("");
const CODE_ENGINE_LABELS: Record<string, string> = {
  "motion-canvas": "Motion Canvas 代码动画",
  threejs: "Three.js 三维代码动画",
  manim: "Manim 数学科普动画",
  "wgpu-shaders": "WebGPU 着色器程序化视觉",
};
const codeFilm = computed<any[]>(() => ((ws.payload.value.code_animation_film || []) as any[]));
const codeOutputs = computed(() => {
  const outputs = ((ws.payload.value as any).code_animation_outputs || {}) as Record<string, any>;
  const attached = new Set(codeFilm.value.map((item) => String(item.engine)));
  return Object.entries(outputs)
    .map(([engine, out]) => ({
      engine,
      name: CODE_ENGINE_LABELS[engine] || engine,
      mode: String(out?.mode || "draft"),
      seconds: Number(out?.seconds || 0),
      file: String(out?.file || ""),
      attached: attached.has(engine),
    }))
    .filter((item) => item.file || item.attached);
});

async function toggleCode(item: { engine: string; attached: boolean }) {
  codeBusy.value = true;
  codeNote.value = "";
  try {
    const res = (await ws.attachCodeAnim(item.engine, !item.attached)) as { note?: string };
    codeNote.value = res.note || "";
  } catch (err) {
    codeNote.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    codeBusy.value = false;
  }
}
const filmVersion = ref("");
watch(
  () => ws.payload.value.film_version,
  (value) => {
    if (!filmVersion.value) filmVersion.value = String(value || "");
  },
  { immediate: true },
);
async function saveFilmVersion() {
  if (!filmVersion.value) return;
  await ws.setFilmVersion(filmVersion.value);
}
const sfxStarts = reactive<Record<string, number>>({});

const allAudio = computed<AudioAsset[]>(() => ws.workspace.value?.audio_assets?.items || []);
const bgmAssets = computed(() => allAudio.value.filter((item) => item.kind === "bgm"));
const sfxAssets = computed(() => allAudio.value.filter((item) => item.kind === "sfx"));

watch(
  () => ws.workspace.value?.audio_assets?.sfx,
  (list) => {
    for (const item of list || []) {
      if (sfxStarts[item.file] === undefined) sfxStarts[item.file] = Number(item.start) || 0;
    }
  },
  { immediate: true, deep: true },
);

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error(t("tl.audioUnreadable")));
    reader.readAsDataURL(file);
  });
}

async function runBgmSynth(engine: "ace-step" | "local" = "ace-step") {
  bgmBusy.value = true;
  bgmNote.value = engine === "local" ? "" : t("tl.aceBgmWorking");
  try {
    const result = await ws.generateBgm(bgmMood.value, engine);
    const data = (result as any)?.bgm_generated && (result as any)?.bgm_generated?.name ? (result as any).bgm_generated : (result as any);
    const info = data as { name?: string; seconds?: number; mood_label?: string };
    bgmNote.value = t("tl.bgmGenerated", { name: info.name || "", n: Math.round(info.seconds || 0), mood: info.mood_label || bgmMood.value });
  } catch (err) {
    bgmNote.value = err instanceof Error ? err.message : t("tl.bgmGenerateFailed");
  } finally {
    bgmBusy.value = false;
  }
}

async function runReelcue() {
  reelcueBusy.value = true;
  reelcueNote.value = "";
  try {
    const result = await ws.autoReelcue();
    const data = result as { cuts?: number; shots?: number; speech_seconds?: number };
    reelcueNote.value = t("tl.reelcueDone", { n: data.cuts ?? 0 });
    reelcueStats.value = t("tl.reelcueStats", { shots: data.shots ?? 0, cuts: data.cuts ?? 0, speech: data.speech_seconds ?? 0 });
  } catch (err) {
    reelcueNote.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    reelcueBusy.value = false;
  }
}

async function onUpload(event: Event, kind: "bgm" | "sfx") {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  audioBusy.value = true;
  audioNote.value = "";
  try {
    const dataUrl = await readAsDataUrl(file);
    await ws.saveAudioAsset(kind, file.name, dataUrl);
    audioNote.value = t("tl.audioAdded", { kind: kind === "bgm" ? t("tl.audioAddedKindBgm") : t("tl.audioAddedKindSfx"), name: file.name });
  } catch (err) {
    audioNote.value = err instanceof Error ? err.message : t("tl.audioSaveFailed");
  } finally {
    audioBusy.value = false;
    input.value = "";
  }
}

async function remove(kind: string, name: string) {
  audioBusy.value = true;
  audioNote.value = "";
  try {
    await ws.deleteAudioAsset(kind, name);
    audioNote.value = t("tl.audioRemoved", { name });
  } catch (err) {
    audioNote.value = err instanceof Error ? err.message : t("tl.audioDeleteFailed");
  } finally {
    audioBusy.value = false;
  }
}

async function saveSfx() {
  audioBusy.value = true;
  audioNote.value = "";
  try {
    const items = sfxAssets.value.map((item) => ({ file: item.file, start: Number(sfxStarts[item.file]) || 0 }));
    await ws.saveSfxCues(items);
    audioNote.value = t("tl.sfxSaved");
    await ws.loadWorkspace("timeline");
  } catch (err) {
    audioNote.value = err instanceof Error ? err.message : t("tl.sfxSaveFailed");
  } finally {
    audioBusy.value = false;
  }
}
const draft = ref<DraftShot[]>([]);
const saving = ref(false);
const note = ref("");

function seed() {
  const shots = (ws.payload.value.storyboard || []) as Record<string, any>[];
  draft.value = shots.map((shot) => ({
    id: String(shot.id),
    duration: Number(shot.duration) || 2.4,
    visual: String(shot.visual || ""),
  }));
}

const changed = computed(() => {
  const shots = (ws.payload.value.storyboard || []) as Record<string, any>[];
  if (shots.length !== draft.value.length) return true;
  return draft.value.some((shot, index) => {
    const origin = shots[index];
    return String(origin.id) !== shot.id || Math.abs((Number(origin.duration) || 0) - Number(shot.duration)) > 0.001;
  });
});
const total = computed(() => draft.value.reduce((sum, shot) => sum + (Number(shot.duration) || 0), 0).toFixed(1));

function move(index: number, delta: number) {
  const target = index + delta;
  if (target < 0 || target >= draft.value.length) return;
  const next = [...draft.value];
  [next[index], next[target]] = [next[target], next[index]];
  draft.value = next;
}

function reset() {
  seed();
  note.value = t("tl.restored");
}

async function save() {
  saving.value = true;
  note.value = "";
  try {
    await ws.updateTimeline(draft.value.map((shot) => ({ id: shot.id, duration: Number(shot.duration) || 2.4 })));
    note.value = t("tl.savedNote");
    seed();
  } catch (err) {
    note.value = err instanceof Error ? err.message : t("tl.saveFailed");
  } finally {
    saving.value = false;
  }
}

watch(
  () => ws.payload.value.storyboard,
  () => seed(),
  { immediate: true, deep: true },
);

function bindPlayer(el: unknown) {
  ws.filmPlayer.value = (el as HTMLVideoElement) || null;
}
</script>
