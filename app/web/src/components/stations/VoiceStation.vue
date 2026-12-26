<template>
  <div>
    <section class="card">
      <h2>{{ t("voice.dubTitle") }}</h2>
      <p v-if="ws.voiceReason.value" class="muted">{{ ws.voiceReason.value }}</p>
      <p v-else class="muted">{{ t("voice.dubHint") }}</p>
      <p v-if="ws.payload.value.voice_preview?.voice" class="muted">{{ t("voice.previewVoice") }}: {{ ws.payload.value.voice_preview.voice }}</p>
      <t-button theme="primary" variant="base" @click="ws.listenVoice" :disabled="ws.busy.value || !ws.files.value.picture">{{ t("voice.listen") }}</t-button>
      <audio v-if="ws.files.value.voice_preview" :src="ws.files.value.voice_preview" controls></audio>
      <div class="row" style="margin-top: 10px">
        <t-button theme="primary" variant="base" @click="ws.lockVoice" :disabled="ws.busy.value || !ws.payload.value.voice_preview_done || ws.payload.value.voice_locked">{{ t("voice.lock") }}</t-button>
        <t-button theme="primary" variant="base" @click="ws.makeVoice" :disabled="ws.busy.value || !ws.payload.value.voice_locked">{{ t("voice.makeVoice") }}</t-button>
      </div>
      <p v-if="ws.payload.value.voice_locked" class="muted">{{ t("voice.locked") }}: {{ ws.payload.value.locked_voice?.name || ws.payload.value.voice_preview?.voice }}</p>
      <audio v-if="ws.files.value.voice" :src="ws.files.value.voice" controls></audio>
      <h3>{{ t("voice.usedVoice") }}</h3>
      <div class="row">
        <t-select :placeholder="t('voice.defaultVoice')"  v-model="voicePicked" style="max-width: 260px">
          <t-option value="">{{ t("voice.defaultVoice") }}</t-option>
          <t-option v-for="item in voiceItems" :key="item.name" :value="item.name">{{ item.name }}</t-option>
        </t-select>
        <t-button theme="default" variant="outline" type="button" :disabled="savingVoice" @click="saveVoiceChoice">{{ t("voice.useVoice") }}</t-button>
        <span class="muted">{{ t("voice.voiceHint") }}</span>
      </div>
      <p v-if="voiceNote" class="muted">{{ voiceNote }}</p>
      <h3>{{ t("voice.libraryTitle") }}</h3>
      <p class="muted">{{ t("voice.libraryHint") }}</p>
      <div v-for="item in voiceItems" :key="'v-' + item.name" class="row" style="justify-content: space-between; margin: 4px 0">
        <span>{{ item.name }} <span class="muted">（{{ voiceLangLabel(item.language) }} · {{ (item.prompt_text || "").slice(0, 24) }}）</span></span>
        <t-button theme="default" variant="outline" type="button" :disabled="voiceBusy" @click="removeVoice(item.name)">{{ t("common.delete") }}</t-button>
      </div>
      <label>{{ t("voice.name") }}</label>
      <t-input v-model="voiceName" :placeholder="t('voice.namePh')" />
      <label>{{ t("voice.promptText") }}</label>
      <t-input v-model="voicePrompt" :placeholder="t('voice.promptPh')" />
      <label>{{ t("voice.langLabel") }}</label>
      <t-select v-model="voiceLang" style="max-width: 220px">
        <t-option value="">{{ t("voice.langAuto") }}</t-option>
        <t-option value="zh">{{ t("voice.langZh") }}</t-option>
        <t-option value="en">{{ t("voice.langEn") }}</t-option>
        <t-option value="ja">{{ t("voice.langJa") }}</t-option>
        <t-option value="ko">{{ t("voice.langKo") }}</t-option>
        <t-option value="yue">{{ t("voice.langYue") }}</t-option>
      </t-select>
      <p class="muted" style="font-size: 12px">{{ t("voice.langHint") }}</p>
      <label>{{ t("voice.file") }}</label>
      <input type="file" accept="audio/wav,audio/mpeg,audio/*" :disabled="voiceBusy" @change="onVoiceFile" />
      <div class="row" style="margin-top: 8px">
        <t-button theme="primary" variant="base" type="button" :disabled="voiceBusy || !voiceFile" @click="uploadVoice">{{ voiceBusy ? t("common.saving") : t("voice.upload") }}</t-button>
        <span v-if="voiceFile" class="muted">{{ t("voice.pickedFile", { name: voiceFile.name }) }}</span>
      </div>
      <p v-if="voiceNote" class="muted">{{ voiceNote }}</p>
    </section>
    <section class="card">
      <h2>{{ t("voice.proofTitle") }}</h2>
      <p class="muted">{{ t("voice.proofHint") }}</p>
      <p v-if="ws.payload.value.needs_reproofread" class="muted">{{ t("voice.needReproof") }}</p>
      <t-button theme="primary" variant="base" @click="ws.makeSubtitles" :disabled="ws.busy.value || !ws.payload.value.voice_locked">{{ t("voice.makeSubtitles") }}</t-button>
      <div v-if="ws.cueDraft.value.length" class="cue-list">
        <div v-for="(cue, index) in ws.cueDraft.value" :key="index" class="cue-row">
          <label>{{ t("voice.cueStart", { n: index + 1 }) }}</label>
          <input v-model.number="cue.start" type="number" step="any" min="0" @input="ws.cueDirty.value = true" />
          <label>{{ t("voice.cueEnd") }}</label>
          <input v-model.number="cue.end" type="number" step="any" min="0" @input="ws.cueDirty.value = true" />
          <label>{{ t("voice.cueText") }}</label>
          <t-textarea v-model="cue.text" :autosize="{ minRows: 2 }" @input="ws.cueDirty.value = true" />
        </div>
      </div>
      <div class="row" style="margin-top: 10px" v-if="ws.payload.value.subtitles_ready">
        <t-button theme="default" variant="outline" @click="ws.saveProofread" :disabled="ws.busy.value">{{ t("voice.saveProof") }}</t-button>
        <t-button theme="primary" variant="base" @click="ws.confirmProofread" :disabled="ws.busy.value || ws.payload.value.proofread_done">{{ t("voice.confirmProof") }}</t-button>
      </div>
      <p v-if="ws.payload.value.proofread_done" class="muted">{{ t("voice.proofDone") }}{{ ws.payload.value.proofread_changed ? t("voice.proofChanged") : t("voice.proofSame") }}</p>
      <t-button theme="primary" variant="base" v-if="ws.payload.value.proofread_done" @click="ws.assembleFilm" :disabled="ws.busy.value || ws.payload.value.film_confirmed || !ws.payload.value.voice_locked || ws.payload.value.needs_recut">{{ ws.files.value.film ? t("voice.reburn") : t("voice.burn") }}</t-button>
      <p class="muted">{{ t("voice.standalone") }}</p>
    </section>
    <section class="card">
      <h2>{{ t("voice.multiTitle") }}</h2>
      <p class="muted">{{ t("voice.multiHint") }}</p>
      <div class="row" style="margin-bottom: 8px">
        <label v-for="(name, code) in languages" :key="code" class="row" style="margin: 0; width: auto">
          <input type="checkbox" style="width: auto" :checked="picked.includes(String(code))" @change="toggle(String(code))" />
          <span>{{ name }}（{{ code }}）</span>
        </label>
      </div>
      <div class="row">
        <t-button theme="primary" variant="base" type="button" :disabled="translating || !picked.length || !ws.payload.value.subtitles_ready" @click="translate">
          {{ translating ? t("voice.translating") : t("voice.translate") }}
        </t-button>
        <span v-if="!ws.payload.value.subtitles_ready" class="muted">{{ t("voice.needSubtitles") }}</span>
      </div>
      <p v-if="langNote" class="muted">{{ langNote }}</p>
      <div v-if="savedLangs.length">
        <h3>{{ t("voice.translated") }}</h3>
        <div v-for="item in savedLangs" :key="item.code" class="muted">
          {{ item.name }} ({{ item.code }}) · {{ t("voice.count", { n: item.count }) }} · {{ item.file }} · {{ item.updated_at }}
        </div>
      </div>
      <h3>{{ t("voice.onscreenTitle") }}</h3>
      <p class="muted">{{ t("voice.onscreenHint") }}</p>
      <div class="row">
        <t-button theme="default" variant="outline" type="button" :disabled="relayoutBusy || !picked.length" @click="relayoutOnscreen">
          {{ relayoutBusy ? t("common.loading") : t("voice.onscreenBtn") }}
        </t-button>
        <span v-if="!picked.length" class="muted">{{ t("voice.onscreenPick") }}</span>
      </div>
      <p v-if="relayoutNote" class="muted">{{ relayoutNote }}</p>
      <div v-for="item in onscreenLangs" :key="'os-' + item.code" style="margin-top: 8px">
        <strong>{{ item.name }} ({{ item.code }}) · {{ item.updated_at }}</strong>
        <div class="row" style="flex-wrap: wrap; gap: 10px; margin-top: 6px">
          <figure v-for="page in item.pages" :key="item.code + page.shot_id" style="margin: 0; max-width: 200px">
            <img :src="'/media/' + page.file" :alt="page.shot_id" style="max-width: 100%; border-radius: 8px; border: 1px solid #e4dfd4" />
            <figcaption class="muted">{{ page.shot_id }} · {{ page.text }}</figcaption>
          </figure>
        </div>
      </div>
      <h3>{{ t("voice.dubVersions") }}</h3>
      <p class="muted">{{ t("voice.dubVersionHint") }}</p>
      <p class="muted">{{ t("voice.foreignLockHint") }}</p>
      <div v-for="item in savedLangs" :key="'dub-' + item.code" class="cue-row">
        <label class="row" style="margin: 0; width: auto">
          <input type="checkbox" style="width: auto" :checked="dubPicked.includes(item.code)" @change="toggleDub(item.code)" />
          <span>
            <strong>{{ item.name }}（{{ item.code }}）</strong>
            <span class="muted">
              · {{ voicePreviewFor(item.code) ? (voiceLockedFor(item.code) ? t("voice.voiceStateLocked") : t("voice.voiceStatePreview")) : t("voice.voiceStateNone") }}
              <span v-if="voicePreviewFor(item.code)?.voice"> · {{ t("voice.previewVoiceName", { name: voicePreviewFor(item.code)?.voice }) }}</span>
            </span>
          </span>
        </label>
        <div class="row" style="margin-top: 6px">
          <audio v-if="previewUrlFor(item.code)" :src="previewUrlFor(item.code)" controls style="max-width: 260px" />
          <span v-if="voicePreviewFor(item.code)?.text" class="muted">{{ t("voice.previewSentence", { text: voicePreviewFor(item.code)?.text }) }}</span>
        </div>
      </div>
      <div class="row">
        <t-button theme="default" variant="outline" type="button" :disabled="dubbing || !dubPicked.length || !savedLangs.length" @click="previewDub">
          {{ t("voice.previewSelected") }}
        </t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="dubbing || !dubPicked.length || !savedLangs.length" @click="lockDub">
          {{ t("voice.lockForeign") }}
        </t-button>
        <t-button theme="primary" variant="base" type="button" :disabled="dubbing || !dubPicked.length || !savedLangs.length" @click="makeDub">
          {{ dubbing ? t("voice.dubbing") : t("voice.makeDub") }}
        </t-button>
        <span v-if="!savedLangs.length" class="muted">{{ t("voice.translateFirst") }}</span>
      </div>
      <p v-if="dubNote" class="muted">{{ dubNote }}</p>
      <div v-if="dubErrors.length">
        <div v-for="err in dubErrors" :key="'de-' + err.code" class="muted">{{ t("voice.dubError", { name: err.name, message: err.message }) }}</div>
      </div>
      <div v-if="dubbedLangs.length">
        <h3>{{ t("voice.dubbedVersions") }}</h3>
        <div v-for="item in dubbedLangs" :key="'dd-' + item.code" class="muted">
          {{ item.name }} ({{ item.code }}) · {{ t("voice.count", { n: item.cues }) }} · {{ item.file }} · {{ item.updated_at }}
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api } from "../../api/client";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const languages = ref<Record<string, string>>({});
const voiceItems = ref<{ name: string; prompt_text?: string; language?: string; file?: string }[]>([]);
const voicePicked = ref("");
const voiceLang = ref("");
const voiceName = ref("");
const voicePrompt = ref("");
const voiceFile = ref<File | null>(null);
const voiceBusy = ref(false);
const savingVoice = ref(false);
const voiceNote = ref("");
const picked = ref<string[]>([]);
const translating = ref(false);
const langNote = ref("");
const dubbing = ref(false);
const dubNote = ref("");
const dubPicked = ref<string[]>([]);
const relayoutBusy = ref(false);
const relayoutNote = ref("");
const onscreenLangs = computed<{ code: string; name: string; updated_at: string; pages: { shot_id: string; text: string; file: string; source?: string }[] }[]>(() => {
  const data = (ws.payload.value.multilang_onscreen || {}) as Record<string, any>;
  return Object.entries(data).map(([code, info]) => ({
    code,
    name: String(info?.name || code),
    updated_at: String(info?.updated_at || ""),
    pages: Array.isArray(info?.pages) ? info.pages : [],
  }));
});

async function relayoutOnscreen() {
  relayoutBusy.value = true;
  relayoutNote.value = "";
  try {
    await ws.relayoutMultilangText(picked.value);
    const errs = (ws.payload.value.multilang_onscreen_errors || {}) as Record<string, string>;
    const failed = Object.entries(errs).map(([code, message]) => `${code}: ${message}`);
    relayoutNote.value = failed.length ? t("voice.onscreenPartial", { errors: failed.join("；") }) : t("voice.onscreenDone");
  } catch (err) {
    relayoutNote.value = err instanceof Error ? err.message : t("voice.onscreenFailed");
  } finally {
    relayoutBusy.value = false;
  }
}

const dubbedLangs = computed<{ code: string; name: string; cues: number; file: string; updated_at: string }[]>(() => {
  const data = (ws.payload.value.multilang_dub || {}) as Record<string, any>;
  return Object.entries(data).map(([code, info]) => {
    const row = (info || {}) as Record<string, any>;
    return {
      code,
      name: String(row.name || code),
      cues: Number(row.cues || 0),
      file: String(row.file || ""),
      updated_at: String(row.updated_at || ""),
    };
  });
});

function toggleDub(code: string) {
  dubPicked.value = dubPicked.value.includes(code) ? dubPicked.value.filter((item) => item !== code) : [...dubPicked.value, code];
}

function voicePreviewFor(code: string) {
  const data = (ws.payload.value.multilang_voice_preview || {}) as Record<string, any>;
  return data[code] || null;
}

function voiceLockedFor(code: string) {
  const data = (ws.payload.value.multilang_voice_locked || {}) as Record<string, any>;
  return Boolean(data[code]);
}

function previewUrlFor(code: string) {
  const info = voicePreviewFor(code);
  if (!info) return "";
  const project = ws.project.value as (Record<string, any> | null);
  const account = String(project?.account || "local");
  const pid = String(project?.id || ws.projectId.value);
  const stamp = String(project?.updated_at || "").replace(/[ :]/g, "");
  return `/media/projects/${account}/${pid}/${String(info.file || "")}?t=${stamp}`;
}

const dubErrors = computed<{ code: string; name: string; message: string }[]>(() => {
  const merged = {
    ...((ws.payload.value.multilang_errors || {}) as Record<string, string>),
    ...((ws.payload.value.multilang_voice_errors || {}) as Record<string, string>),
    ...((ws.payload.value.multilang_dub_errors || {}) as Record<string, string>),
  };
  return Object.entries(merged).map(([code, message]) => ({
    code,
    name: languages.value[code] || code,
    message: String(message || ""),
  }));
});

async function previewDub() {
  dubbing.value = true;
  dubNote.value = "";
  try {
    await ws.previewMultilangDub(dubPicked.value);
    dubNote.value = t("voice.dubPreviewReady");
  } catch (err) {
    dubNote.value = err instanceof Error ? err.message : t("voice.dubPreviewFailed");
  } finally {
    dubbing.value = false;
  }
}

async function lockDub() {
  dubbing.value = true;
  dubNote.value = "";
  try {
    await ws.lockMultilangDub(dubPicked.value);
    dubNote.value = t("voice.dubLocked");
  } catch (err) {
    dubNote.value = err instanceof Error ? err.message : t("voice.dubLockFailed");
  } finally {
    dubbing.value = false;
  }
}

async function makeDub() {
  dubbing.value = true;
  dubNote.value = "";
  try {
    await ws.dubMultilang(dubPicked.value);
    await ws.loadWorkspace("voice");
    const errors = (ws.payload.value.multilang_dub_errors || {}) as Record<string, string>;
    dubNote.value = Object.keys(errors).length
      ? t("voice.dubPartial")
      : t("voice.dubDone");
  } catch (err) {
    dubNote.value = err instanceof Error ? err.message : t("voice.dubFailed");
  } finally {
    dubbing.value = false;
  }
}

const savedLangs = computed<{ code: string; name: string; count: number; file: string; updated_at: string }[]>(() => {
  const data = (ws.payload.value.multilang || {}) as Record<string, any>;
  return Object.entries(data).map(([code, info]) => {
    const row = (info || {}) as Record<string, any>;
    return {
      code,
      name: String(row.name || code),
      count: Number(row.count || 0),
      file: String(row.file || ""),
      updated_at: String(row.updated_at || ""),
    };
  });
});

function toggle(code: string) {
  picked.value = picked.value.includes(code) ? picked.value.filter((item) => item !== code) : [...picked.value, code];
}

async function translate() {
  translating.value = true;
  langNote.value = "";
  try {
    await ws.translateSubtitles(picked.value);
    langNote.value = t("voice.translateDone");
  } catch (err) {
    langNote.value = err instanceof Error ? err.message : t("voice.translateFailed");
  } finally {
    translating.value = false;
  }
}

async function loadVoices() {
  const data = await api<{ items: { name: string; prompt_text?: string; language?: string; file?: string }[] }>("/api/voices");
  voiceItems.value = data.items || [];
}

function voiceLangLabel(code?: string) {
  const key = String(code || "zh");
  if (key === "ja") return t("voice.langJa");
  if (key === "ko") return t("voice.langKo");
  if (key === "yue") return t("voice.langYue");
  if (key === "en") return t("voice.langEn");
  return t("voice.langZh");
}

function onVoiceFile(event: Event) {
  const input = event.target as HTMLInputElement;
  voiceFile.value = input.files?.[0] || null;
}

function readDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error(t("voice.voiceUnreadable")));
    reader.readAsDataURL(file);
  });
}

async function uploadVoice() {
  if (!voiceFile.value) return;
  voiceBusy.value = true;
  voiceNote.value = "";
  try {
    const data = await readDataUrl(voiceFile.value);
    const res = await api<{ items: { name: string; prompt_text?: string; language?: string; file?: string }[] }>("/api/voices", {
      method: "POST",
      body: JSON.stringify({ name: voiceName.value || voiceFile.value.name, prompt_text: voicePrompt.value, data, language: voiceLang.value }),
    });
    voiceItems.value = res.items || [];
    voiceNote.value = t("voice.voiceAdded");
    voicePrompt.value = "";
    voiceLang.value = "";
    voiceName.value = "";
    voiceFile.value = null;
  } catch (err) {
    voiceNote.value = err instanceof Error ? err.message : t("voice.voiceSaveFailed");
  } finally {
    voiceBusy.value = false;
  }
}

async function removeVoice(name: string) {
  voiceBusy.value = true;
  voiceNote.value = "";
  try {
    const res = await api<{ items: { name: string; prompt_text?: string; file?: string }[] }>(`/api/voices/${encodeURIComponent(name)}`, {
      method: "DELETE",
    });
    voiceItems.value = res.items || [];
    voiceNote.value = t("voice.voiceRemoved", { name });
  } catch (err) {
    voiceNote.value = err instanceof Error ? err.message : t("voice.voiceDeleteFailed");
  } finally {
    voiceBusy.value = false;
  }
}

async function saveVoiceChoice() {
  savingVoice.value = true;
  voiceNote.value = "";
  try {
    const current = ws.workspace.value?.combo;
    const options = { ...(current?.options || {}), voice_name: voicePicked.value } as Record<string, unknown>;
    await ws.saveCombo(current?.enabled || [], current?.mode || "oneclick", current?.flow_name || "", options);
    voiceNote.value = voicePicked.value ? t("voice.voicePicked", { name: voicePicked.value }) : t("voice.voiceDefault");
  } catch (err) {
    voiceNote.value = err instanceof Error ? err.message : t("voice.voicePickFailed");
  } finally {
    savingVoice.value = false;
  }
}

onMounted(async () => {
  const options = await api<{ languages: Record<string, string> }>("/api/workspace/options");
  languages.value = options.languages || {};
  const wanted = (ws.payload.value.languages_wanted || []) as string[];
  if (wanted.length) picked.value = wanted.filter((code) => code in languages.value);
  await loadVoices();
  voicePicked.value = String(((ws.workspace.value?.combo.options || {}) as Record<string, any>).voice_name || "");
});
</script>
