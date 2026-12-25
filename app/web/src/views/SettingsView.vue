<template>
  <main class="page">
    <section class="card">
      <h1>{{ t("settings.title") }}</h1>
      <label>{{ t("settings.language") }}</label>
      <select v-model="language">
        <option value="zh-CN">{{ t("lang.zh") }}</option>
        <option value="en">{{ t("lang.en") }}</option>
      </select>
      <label style="margin-top: 12px">{{ t("settings.outputDir") }}</label>
      <input v-model="outputDir" placeholder="outputs/" />
      <p class="muted">{{ t("settings.outputDirHint", { path: outputDirResolved || "outputs/" }) }}</p>
      <label style="margin-top: 12px">{{ t("settings.defaultAspect") }}</label>
      <select v-model="defaultAspect">
        <option v-for="item in allowedAspects" :key="item" :value="item">{{ item }}</option>
      </select>
      <div style="margin-top: 12px">
        <div>{{ t("settings.platforms") }}</div>
        <div class="row" style="flex-wrap: wrap; gap: 12px">
          <label v-for="item in allowedAspects" :key="item" class="row" style="margin: 0; width: auto">
            <input
              type="checkbox"
              style="width: auto"
              :value="item"
              :checked="defaultPlatforms.includes(item)"
              @change="togglePlatform(item)"
            />
            <span>{{ item }}</span>
          </label>
        </div>
      </div>
      <label style="margin-top: 12px">{{ t("settings.trashRetention") }}</label>
      <input v-model.number="trashRetentionDays" type="number" min="0" max="3650" style="max-width: 140px" />
      <p class="muted">{{ t("settings.trashHint", { n: trashCount }) }}</p>
      <label style="margin-top: 12px">{{ t("settings.costLimit") }}</label>
      <input v-model="costLimit" :placeholder="t('settings.costLimitPh')" />
      <div class="row" style="margin-top: 12px">
        <button @click="save">{{ t("common.save") }}</button>
      </div>
      <p class="muted">{{ message }}</p>
    </section>
    <section class="card">
      <h2>{{ t("settings.usageTitle") }}</h2>
      <p class="muted">{{ t("settings.usageHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <router-link class="btn secondary" to="/usage">{{ t("settings.usageOpen") }}</router-link>
      </div>
    </section>
    <section class="card">
      <h2>{{ t("settings.entriesTitle") }}</h2>
      <p class="muted">{{ t("settings.entriesHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <router-link class="btn secondary" to="/#trash">{{ t("settings.trashLink", { n: trashCount }) }}</router-link>
        <router-link class="btn secondary" to="/notifications">{{ t("notify.title") }}</router-link>
        <router-link class="btn secondary" to="/ops">{{ t("ops.title") }}</router-link>
      </div>
    </section>
    <section class="card">
      <h2>{{ t("settings.envTitle") }}</h2>
      <p class="muted">{{ t("settings.envHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <button class="secondary" type="button" :disabled="checkingEnv" @click="runEnvCheck">
          {{ checkingEnv ? t("settings.envChecking") : t("settings.envCheck") }}
        </button>
      </div>
      <div v-if="envResult" style="margin-top: 10px">
        <p>
          {{ t("settings.envOverall") }}<strong>{{ envResult.ready ? t("settings.envOk") : t("settings.envMissing") }}</strong>
        </p>
        <p>Node: {{ envResult.node }}</p>
        <p>Python: {{ envResult.python }}</p>
        <p>FFmpeg: {{ envResult.ffmpeg }}</p>
        <p>Git: {{ envResult.git }}</p>
        <p>{{ t("settings.envGpu") }}: {{ envResult.gpu }}<span v-if="envResult.gpu_detail"> · {{ envResult.gpu_detail }}</span></p>
      </div>
    </section>
    <section class="card">
      <h2>{{ t("settings.backupTitle") }}</h2>
      <p class="muted">{{ t("settings.backupHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <input v-model="backupNote" :placeholder="t('settings.backupNotePh')" style="max-width: 260px" />
        <button class="secondary" type="button" :disabled="backupBusy" @click="createBackup">{{ t("settings.backupCreate") }}</button>
        <button class="secondary" type="button" @click="loadBackups">{{ t("settings.backupRefresh") }}</button>
      </div>
      <p class="muted">{{ backupMessage }}</p>
      <div v-if="!backups.length" class="muted">{{ t("settings.backupEmpty") }}</div>
      <div v-for="item in backups" :key="item.name" class="row" style="justify-content: space-between; gap: 12px; margin: 6px 0">
        <span>
          <strong>{{ item.name }}</strong>
          <span class="muted"> · {{ Math.max(1, Math.round(item.bytes / 1024 / 1024)) }} MB</span>
          <span v-if="item.kind === 'pre-restore'" class="muted"> · {{ t("settings.backupPre") }}</span>
          <span v-if="item.note" class="muted"> · {{ item.note }}</span>
          <span v-if="item.created_at" class="muted"> · {{ item.created_at }}</span>
        </span>
        <button class="secondary" type="button" :disabled="backupBusy" @click="restoreBackup(item.name)">{{ t("settings.backupRestore") }}</button>
      </div>
    </section>
    <section class="card">
      <h2>{{ t("settings.fontsTitle") }}</h2>
      <p class="muted">{{ t("settings.fontsHint") }}</p>
      <div v-for="item in fontItems" :key="item.id" style="margin: 6px 0">
        <strong>{{ item.name }}</strong>
        <span class="muted"> · {{ item.uses }} · {{ item.license }}</span>
        <span v-if="!item.installed" class="muted"> · {{ t("settings.fontMissing") }}</span>
        <a :href="fontUrl(item)" target="_blank" rel="noreferrer" class="muted" style="margin-left: 8px">{{ t("settings.fontLicense") }}</a>
      </div>
    </section>
    <section class="card">
      <h2>{{ t("settings.wmTitle") }}</h2>
      <p class="muted">{{ t("settings.wmHint") }}</p>
      <div v-if="!watermarks.length" class="muted">{{ t("settings.wmEmpty") }}</div>
      <div v-for="item in watermarks" :key="item.id" class="row" style="justify-content: space-between; margin: 6px 0">
        <label class="row" style="margin: 0">
          <input type="radio" name="wm-selected" style="width: auto" :checked="selected === item.id" @change="chooseWatermark(item.id)" />
          <span>
            <strong>{{ item.name }}</strong>
            <span class="muted"> · {{ item.kind === "image" ? t("settings.wmImage") : t("settings.wmText") }}</span>
            <span v-if="item.text" class="muted"> · {{ item.text }}</span>
          </span>
        </label>
        <button class="secondary" type="button" @click="removeWatermark(item.id)">{{ t("common.delete") }}</button>
      </div>
      <div class="row" style="margin-top: 8px">
        <button class="secondary" type="button" :disabled="!selected" @click="chooseWatermark('')">{{ t("settings.wmUnselect") }}</button>
      </div>
      <h3>{{ t("settings.wmAddText") }}</h3>
      <div class="row">
        <input v-model="textName" :placeholder="t('settings.wmNamePh')" style="max-width: 220px" />
        <input v-model="textValue" :placeholder="t('settings.wmValuePh')" style="max-width: 260px" />
        <button class="secondary" type="button" @click="addTextWatermark">{{ t("settings.wmAddTextBtn") }}</button>
      </div>
      <h3>{{ t("settings.wmAddImage") }}</h3>
      <div class="row">
        <input v-model="imageName" :placeholder="t('settings.wmImageNamePh')" style="max-width: 220px" />
        <input type="file" accept="image/png,image/jpeg,image/webp" @change="onImageFile" style="max-width: 260px" />
        <button class="secondary" type="button" :disabled="!imageFile" @click="addImageWatermark">{{ t("settings.wmAddImageBtn") }}</button>
      </div>
      <p class="muted">{{ watermarkMessage }}</p>
    </section>
    <section class="card">
      <h2>{{ t("settings.agentTitle") }}</h2>
      <p class="muted">{{ t("settings.agentHint") }}</p>
      <p>{{ t("settings.agentAccount") }}: {{ agentAccount || "local" }}</p>
      <p>{{ t("settings.agentMask") }}: {{ agentMasked || t("settings.agentNotCreated") }}</p>
      <div class="row" style="margin-top: 12px">
        <button class="secondary" @click="regenKey">{{ t("settings.agentRegen") }}</button>
      </div>
      <p class="muted">{{ keyMessage }}</p>
    </section>
    <section class="card">
      <h2>{{ t("settings.serviceTitle") }}</h2>
      <p class="muted">{{ t("settings.serviceHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <button class="secondary" type="button" :disabled="serviceBusy" @click="restartService">{{ t("settings.serviceRestart") }}</button>
        <button class="secondary" type="button" :disabled="serviceBusy" @click="stopService">{{ t("settings.serviceStop") }}</button>
      </div>
      <p class="muted">{{ serviceMessage }}</p>
    </section>
    <section class="card">
      <h2>{{ t("settings.diskTitle") }}</h2>
      <p>{{ t("settings.diskFree", { n: diskFree }) }}</p>
      <p class="muted">{{ diskSuggest }}</p>
      <div class="row" style="margin-top: 12px">
        <button class="secondary" @click="cleanup">{{ t("settings.cleanup") }}</button>
      </div>
      <p class="muted">{{ cleanupMessage }}</p>
    </section>
    <section class="card">
      <h2>{{ t("settings.habitsTitle") }}</h2>
      <p class="muted">{{ t("settings.habitsHint") }}</p>
      <p v-if="!habits.length" class="muted">{{ t("settings.habitsEmpty") }}</p>
      <div v-for="item in habits" :key="item.id" class="card">
        <div>{{ item.pattern }} · {{ t("settings.habitsTimes", { n: item.count }) }}</div>
        <input v-model="item.note" />
        <div class="row" style="margin-top: 8px">
          <button class="secondary" @click="saveHabit(item)">{{ t("settings.habitsSave") }}</button>
          <button class="secondary" @click="removeHabit(item.id)">{{ t("common.delete") }}</button>
        </div>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../api/client";
import { setLanguage, t } from "../i18n";

const language = ref("zh-CN");
const costLimit = ref("");
const message = ref("");
const outputDir = ref("outputs/");
const outputDirResolved = ref("outputs/");
const defaultAspect = ref("16:9");
const defaultPlatforms = ref<string[]>(["16:9", "9:16", "1:1", "4:3", "3:4"]);
const allowedAspects = ref<string[]>(["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"]);
const trashRetentionDays = ref(30);
const trashCount = ref(0);
const checkingEnv = ref(false);
const envResult = ref<{
  ready?: boolean;
  node?: string;
  python?: string;
  ffmpeg?: string;
  git?: string;
  gpu?: string;
  gpu_detail?: string;
} | null>(null);
const backups = ref<{ name: string; bytes: number; created_at?: string; note?: string; kind?: string }[]>([]);
const backupNote = ref("");
const backupBusy = ref(false);
const backupMessage = ref("");
const fontItems = ref<
  { id: string; name: string; uses: string; license: string; installed: boolean; license_exists: boolean; license_file: string; license_text: string; notice_text: string }[]
>([]);
const habits = ref<{ id: number; pattern: string; count: number; note: string }[]>([]);
const agentAccount = ref("");
const agentMasked = ref("");
const keyMessage = ref("");
const diskFree = ref(0);
const diskSuggest = ref("");
const cleanupMessage = ref("");
const serviceBusy = ref(false);
const serviceMessage = ref("");
const watermarks = ref<{ id: string; name: string; kind: string; text?: string }[]>([]);
const selected = ref("");
const textName = ref("");
const textValue = ref("");
const imageName = ref("");
const imageFile = ref<File | null>(null);
const watermarkMessage = ref("");

type SettingsData = {
  language?: string;
  watermark_text?: string;
  cost_limit?: number | null;
  output_dir?: string;
  output_dir_resolved?: string;
  default_aspect?: string;
  default_platforms?: string[];
  allowed_aspects?: string[];
  trash_retention_days?: number;
  trash_count?: number;
  agent_key?: { account?: string; key_masked?: string };
  disk?: { free_mb?: number; suggest?: string };
};

async function loadSettings() {
  const data = await api<SettingsData>("/api/settings");
  language.value = data.language === "en" || data.language === "en-US" ? "en" : "zh-CN";
  setLanguage(language.value);
  costLimit.value = data.cost_limit == null ? "" : String(data.cost_limit);
  outputDir.value = data.output_dir || "outputs";
  outputDirResolved.value = data.output_dir_resolved || "outputs/";
  allowedAspects.value = data.allowed_aspects || allowedAspects.value;
  defaultAspect.value = data.default_aspect || "16:9";
  defaultPlatforms.value = data.default_platforms?.length ? data.default_platforms : ["16:9", "9:16", "1:1", "4:3", "3:4"];
  trashRetentionDays.value = data.trash_retention_days ?? 30;
  trashCount.value = data.trash_count || 0;
  agentAccount.value = data.agent_key?.account || "local";
  agentMasked.value = data.agent_key?.key_masked || "";
  diskFree.value = data.disk?.free_mb || 0;
  diskSuggest.value = data.disk?.suggest || "";
}

function togglePlatform(item: string) {
  if (defaultPlatforms.value.includes(item)) {
    defaultPlatforms.value = defaultPlatforms.value.filter((value) => value !== item);
  } else {
    defaultPlatforms.value = [...defaultPlatforms.value, item];
  }
}

async function runEnvCheck() {
  checkingEnv.value = true;
  try {
    envResult.value = await api("/api/env");
  } catch (err) {
    envResult.value = null;
    message.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    checkingEnv.value = false;
  }
}

async function loadBackups() {
  try {
    const data = await api<{ items: typeof backups.value }>("/api/backups");
    backups.value = data.items || [];
  } catch (err) {
    backupMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function loadFonts() {
  try {
    const data = await api<{ items: typeof fontItems.value }>("/api/fonts");
    fontItems.value = data.items || [];
  } catch {
    fontItems.value = [];
  }
}

function fontUrl(item: { id: string; license_file: string; license_exists: boolean; license_text: string; notice_text: string }) {
  const text = `${t("settings.fontCopyright")}:\n${item.notice_text || t("settings.fontSeeLicense")}\n\n${t("settings.fontLicenseFull")}:\n${item.license_text || t("settings.fontMissingLicense")}`;
  return URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
}

async function createBackup() {
  backupBusy.value = true;
  backupMessage.value = t("settings.backupCreating");
  try {
    const data = await api<{ scheduled?: boolean; note?: string }>("/api/backups", {
      method: "POST",
      body: JSON.stringify({ note: backupNote.value }),
    });
    backupMessage.value = data.note || t("settings.backupStarted");
    backupNote.value = "";
  } catch (err) {
    backupMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    backupBusy.value = false;
  }
}

async function restoreBackup(name: string) {
  if (!window.confirm(t("settings.restoreConfirm", { name }))) return;
  backupBusy.value = true;
  backupMessage.value = t("settings.restoreStarting");
  try {
    const data = await api<{ scheduled?: boolean; note?: string }>(`/api/backups/${encodeURIComponent(name)}/restore`, {
      method: "POST",
    });
    backupMessage.value = data.note || t("settings.restoreStarted");
  } catch (err) {
    backupMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    backupBusy.value = false;
  }
}

async function loadWatermarks() {
  const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
    "/api/watermarks",
  );
  watermarks.value = data.items || [];
  selected.value = data.selected || "";
}

function readDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error(t("error.requestFailed")));
    reader.readAsDataURL(file);
  });
}

async function chooseWatermark(id: string) {
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      "/api/watermarks/select",
      { method: "POST", body: JSON.stringify({ id }) },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    watermarkMessage.value = id ? t("settings.wmSelected") : t("settings.wmUnselected");
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function addTextWatermark() {
  if (!textValue.value.trim()) {
    watermarkMessage.value = t("settings.wmNeedText");
    return;
  }
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      "/api/watermarks",
      { method: "POST", body: JSON.stringify({ name: textName.value, kind: "text", text: textValue.value }) },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    textName.value = "";
    textValue.value = "";
    watermarkMessage.value = t("settings.wmAdded");
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

function onImageFile(event: Event) {
  const input = event.target as HTMLInputElement;
  imageFile.value = input.files?.[0] || null;
}

async function addImageWatermark() {
  if (!imageFile.value) return;
  try {
    const dataUrl = await readDataUrl(imageFile.value);
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      "/api/watermarks",
      { method: "POST", body: JSON.stringify({ name: imageName.value, kind: "image", image: dataUrl }) },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    imageName.value = "";
    imageFile.value = null;
    watermarkMessage.value = t("settings.wmAdded");
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function removeWatermark(id: string) {
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      `/api/watermarks/${id}`,
      { method: "DELETE" },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    watermarkMessage.value = t("settings.wmRemoved");
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

onMounted(async () => {
  await loadSettings();
  await loadWatermarks();
  await loadBackups();
  await loadFonts();
  habits.value = await api("/api/habits");
});

async function saveHabit(item: { id: number; note: string }) {
  await api("/api/habits/" + item.id, { method: "POST", body: JSON.stringify({ note: item.note || "" }) });
  habits.value = await api("/api/habits");
}

async function removeHabit(id: number) {
  await api("/api/habits/" + id, { method: "DELETE" });
  habits.value = await api("/api/habits");
}

async function save() {
  const limit = costLimit.value.trim();
  try {
    const saved = await api<SettingsData>("/api/settings", {
      method: "POST",
      body: JSON.stringify({
        language: language.value,
        cost_limit: limit === "" ? null : Number(limit),
        output_dir: outputDir.value,
        default_aspect: defaultAspect.value,
        default_platforms: defaultPlatforms.value,
        trash_retention_days: Number(trashRetentionDays.value || 0),
      }),
    });
    outputDirResolved.value = saved.output_dir_resolved || outputDirResolved.value;
    outputDir.value = saved.output_dir || outputDir.value;
    trashCount.value = saved.trash_count || 0;
    setLanguage(language.value);
    message.value = t("settings.saved");
  } catch (err) {
    message.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function regenKey() {
  const data = await api<{ key_masked?: string; account?: string }>("/api/settings/agent-key", { method: "POST" });
  agentMasked.value = data.key_masked || "";
  agentAccount.value = data.account || agentAccount.value;
  keyMessage.value = t("settings.agentRegenDone");
}

async function stopService() {
  if (!window.confirm(t("settings.serviceStopConfirm"))) return;
  serviceBusy.value = true;
  try {
    const data = await api<{ note?: string }>("/api/settings/stop-service", { method: "POST" });
    serviceMessage.value = data.note || t("settings.serviceStopped");
  } catch (err) {
    serviceMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    serviceBusy.value = false;
  }
}

async function restartService() {
  if (!window.confirm(t("settings.serviceRestartConfirm"))) return;
  serviceBusy.value = true;
  try {
    const data = await api<{ note?: string }>("/api/settings/restart-service", { method: "POST" });
    serviceMessage.value = data.note || t("settings.serviceRestarting");
  } catch (err) {
    serviceMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    serviceBusy.value = false;
  }
}

async function cleanup() {
  const data = await api<{ note?: string; disk?: { free_mb?: number } }>("/api/settings/cleanup-temp", { method: "POST" });
  cleanupMessage.value = data.note || t("settings.cleanupDone");
  if (data.disk?.free_mb != null) diskFree.value = data.disk.free_mb;
}
</script>
