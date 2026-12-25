<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>{{ t("settings.title") }}</h1>
        <p class="muted">{{ t("settings.lead") }}</p>
      </div>
    </div>
    <nav class="anchor-nav" :aria-label="t('settings.nav')">
      <a href="#basic">{{ t("settings.basicTitle") }}</a>
      <a href="#postiz">{{ t("postiz.settingsTitle") }}</a>
      <a href="#env">{{ t("settings.envTitle") }}</a>
      <a href="#backup">{{ t("settings.backupTitle") }}</a>
      <a href="#fonts">{{ t("settings.fontsTitle") }}</a>
      <a href="#wm">{{ t("settings.wmTitle") }}</a>
      <a href="#agent">{{ t("settings.agentTitle") }}</a>
      <a href="#service">{{ t("settings.serviceTitle") }}</a>
      <a href="#disk">{{ t("settings.diskTitle") }}</a>
      <a href="#habits">{{ t("settings.habitsTitle") }}</a>
    </nav>
    <section class="card" id="postiz">
      <h2>{{ t("postiz.settingsTitle") }}</h2>
      <p class="muted">{{ t("postiz.settingsHint") }}</p>
      <div v-if="postizStatus" class="banner">
        <div>
          {{ t("postiz.serviceLine", {
            installed: postizStatus.installed ? t("postiz.yes") : t("postiz.no"),
            running: postizStatus.running ? t("postiz.yes") : t("postiz.no"),
            reachable: postizStatus.reachable ? t("postiz.yes") : t("postiz.no"),
            url: postizStatus.url || postizConfig?.base_url || "http://127.0.0.1:4007",
          }) }}
        </div>
        <div class="muted">{{ t("postiz.dataLine", { dir: postizStatus.data_dir || "runtime/postiz" }) }}</div>
        <div class="muted">{{ postizStatus.postgres }} · {{ postizStatus.redis }} · {{ postizStatus.temporal }}</div>
        <div class="muted">{{ t("postiz.licenseLine", { license: postizStatus.license || "AGPL-3.0" }) }} · {{ postizStatus.repo }}</div>
        <div v-if="postizInstall?.state && postizInstall.state !== 'idle'" class="muted">
          {{ t("postiz.installState", { state: postizInstall.state }) }}<span v-if="postizInstall.error"> · {{ postizInstall.error }}</span>
        </div>
      </div>
      <div class="row" style="margin-top: 8px; flex-wrap: wrap">
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="postizAction('install')">{{ t("postiz.installBtn") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="postizAction('start')">{{ t("postiz.startBtn") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="postizAction('stop')">{{ t("postiz.stopBtn") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="loadPostiz">{{ t("common.refresh") }}</t-button>
        <a class="btn secondary" :href="postizConsoleUrl" target="_blank" rel="noreferrer">{{ t("postiz.openConsole") }} ↗</a>
      </div>
      <div class="postiz-guide">
        <h3>{{ t("postiz.consoleTitle") }}</h3>
        <ol class="postiz-steps">
          <li>{{ t("postiz.consoleStep1") }}</li>
          <li>{{ t("postiz.consoleStep2") }}</li>
          <li>{{ t("postiz.consoleStep3") }}</li>
          <li>{{ t("postiz.consoleStep4") }}</li>
        </ol>
      </div>
      <p class="muted">{{ postizMessage }}</p>
      <label style="margin-top: 10px">{{ t("postiz.baseUrl") }}</label>
      <t-input v-model="postizBaseUrl" placeholder="http://127.0.0.1:4007" style="max-width: 320px" />
      <label style="margin-top: 8px">{{ t("postiz.apiKey") }}</label>
      <div class="row">
        <t-input v-model="postizKey" type="password" autocomplete="off" :placeholder="postizConfig?.api_key_masked ? t('postiz.keyKeep', { mask: postizConfig.api_key_masked }) : t('postiz.keyPh')" style="max-width: 320px" />
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="savePostizConfig">{{ t("common.save") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="testPostiz">{{ t("postiz.testBtn") }}</t-button>
      </div>
      <p class="muted">{{ t("postiz.keyNote") }}</p>
    </section>
    <section class="card" id="basic">
      <h2>{{ t("settings.basicTitle") }}</h2>
      <div class="form-grid">
        <div>
          <label>{{ t("settings.language") }}</label>
          <t-select v-model="language">
            <t-option value="zh-CN">{{ t("lang.zh") }}</t-option>
            <t-option value="en">{{ t("lang.en") }}</t-option>
          </t-select>
        </div>
        <div>
          <label>{{ t("settings.defaultAspect") }}</label>
          <t-select v-model="defaultAspect">
            <t-option v-for="item in allowedAspects" :key="item" :value="item">{{ item }}</t-option>
          </t-select>
        </div>
        <div>
          <label>{{ t("settings.outputDir") }}</label>
          <t-input v-model="outputDir" placeholder="outputs/" />
          <p class="muted" style="font-size: 12px">{{ t("settings.outputDirHint", { path: outputDirResolved || "outputs/" }) }}</p>
        </div>
        <div>
          <label>{{ t("settings.costLimit") }}</label>
          <t-input v-model="costLimit" :placeholder="t('settings.costLimitPh')" />
        </div>
      </div>
      <div style="margin-top: 12px">
        <div class="muted" style="font-size: 12.5px; font-weight: 600">{{ t("settings.platforms") }}</div>
        <div class="row" style="flex-wrap: wrap; gap: 12px; margin-top: 4px">
          <label v-for="item in allowedAspects" :key="item" class="field-check">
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
      <div style="margin-top: 8px; max-width: 220px">
        <label>{{ t("settings.trashRetention") }}</label>
        <input v-model.number="trashRetentionDays" type="number" min="0" max="3650" />
        <p class="muted" style="font-size: 12px">{{ t("settings.trashHint", { n: trashCount }) }}</p>
      </div>
      <div class="actions-bar">
        <t-button theme="primary" variant="base" @click="save">{{ t("common.save") }}</t-button>
      </div>
      <p class="muted">{{ message }}</p>
    </section>
    <section class="card" id="usage">
      <h2>{{ t("settings.usageTitle") }}</h2>
      <p class="muted">{{ t("settings.usageHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <router-link class="btn secondary" to="/usage">{{ t("settings.usageOpen") }}</router-link>
      </div>
    </section>
    <section class="card" id="entries">
      <h2>{{ t("settings.entriesTitle") }}</h2>
      <p class="muted">{{ t("settings.entriesHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <router-link class="btn secondary" to="/#trash">{{ t("settings.trashLink", { n: trashCount }) }}</router-link>
        <router-link class="btn secondary" to="/notifications">{{ t("notify.title") }}</router-link>
        <router-link class="btn secondary" to="/ops">{{ t("ops.title") }}</router-link>
      </div>
    </section>
    <section class="card" id="env">
      <h2>{{ t("settings.envTitle") }}</h2>
      <p class="muted">{{ t("settings.envHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <t-button theme="default" variant="outline" type="button" :disabled="checkingEnv" @click="runEnvCheck">
          {{ checkingEnv ? t("settings.envChecking") : t("settings.envCheck") }}
        </t-button>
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
    <section class="card" id="backup">
      <h2>{{ t("settings.backupTitle") }}</h2>
      <p class="muted">{{ t("settings.backupHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <t-input v-model="backupNote" :placeholder="t('settings.backupNotePh')" style="max-width: 260px" />
        <t-button theme="default" variant="outline" type="button" :disabled="backupBusy" @click="createBackup">{{ t("settings.backupCreate") }}</t-button>
        <t-button theme="default" variant="outline" type="button" @click="loadBackups">{{ t("settings.backupRefresh") }}</t-button>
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
        <t-button theme="default" variant="outline" type="button" :disabled="backupBusy" @click="restoreBackup(item.name)">{{ t("settings.backupRestore") }}</t-button>
      </div>
    </section>
    <section class="card" id="fonts">
      <h2>{{ t("settings.fontsTitle") }}</h2>
      <p class="muted">{{ t("settings.fontsHint") }}</p>
      <div v-for="item in fontItems" :key="item.id" style="margin: 6px 0">
        <strong>{{ item.name }}</strong>
        <span class="muted"> · {{ item.uses }} · {{ item.license }}</span>
        <span v-if="!item.installed" class="muted"> · {{ t("settings.fontMissing") }}</span>
        <a :href="fontUrl(item)" target="_blank" rel="noreferrer" class="muted" style="margin-left: 8px">{{ t("settings.fontLicense") }}</a>
      </div>
      <h3>{{ t("settings.localFontsTitle") }}</h3>
      <p class="muted" style="font-size: 12px">{{ t("settings.localFontNote") }}</p>
      <div v-for="item in localFonts" :key="'local-' + item.id" style="margin: 6px 0">
        <strong>{{ item.name }}</strong>
        <span class="status-pill" :class="item.installed ? 'ok' : ''" style="margin-left: 6px">{{ item.installed ? t("settings.localFontYes") : t("settings.localFontNo") }}</span>
        <span class="muted"> · {{ item.license }}</span>
        <span v-if="item.installed && item.files?.length" class="muted"> · {{ item.files.join("、") }}</span>
      </div>
    </section>
    <section class="card" id="wm">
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
        <t-button theme="default" variant="outline" type="button" @click="removeWatermark(item.id)">{{ t("common.delete") }}</t-button>
      </div>
      <div class="row" style="margin-top: 8px">
        <t-button theme="default" variant="outline" type="button" :disabled="!selected" @click="chooseWatermark('')">{{ t("settings.wmUnselect") }}</t-button>
      </div>
      <h3>{{ t("settings.wmAddText") }}</h3>
      <div class="row">
        <t-input v-model="textName" :placeholder="t('settings.wmNamePh')" style="max-width: 220px" />
        <t-input v-model="textValue" :placeholder="t('settings.wmValuePh')" style="max-width: 260px" />
        <t-button theme="default" variant="outline" type="button" @click="addTextWatermark">{{ t("settings.wmAddTextBtn") }}</t-button>
      </div>
      <h3>{{ t("settings.wmAddImage") }}</h3>
      <div class="row">
        <t-input v-model="imageName" :placeholder="t('settings.wmImageNamePh')" style="max-width: 220px" />
        <input type="file" accept="image/png,image/jpeg,image/webp" @change="onImageFile" style="max-width: 260px" />
        <t-button theme="default" variant="outline" type="button" :disabled="!imageFile" @click="addImageWatermark">{{ t("settings.wmAddImageBtn") }}</t-button>
      </div>
      <p class="muted">{{ watermarkMessage }}</p>
    </section>
    <section class="card" id="agent">
      <h2>{{ t("settings.agentTitle") }}</h2>
      <p class="muted">{{ t("settings.agentHint") }}</p>
      <p>{{ t("settings.agentAccount") }}: {{ agentAccount || "local" }}</p>
      <p>{{ t("settings.agentMask") }}: {{ agentMasked || t("settings.agentNotCreated") }}</p>
      <div class="row" style="margin-top: 12px">
        <t-button theme="default" variant="outline" @click="regenKey">{{ t("settings.agentRegen") }}</t-button>
      </div>
      <p class="muted">{{ keyMessage }}</p>
    </section>
    <section class="card" id="service">
      <h2>{{ t("settings.serviceTitle") }}</h2>
      <p class="muted">{{ t("settings.serviceHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <t-button theme="default" variant="outline" type="button" :disabled="serviceBusy" @click="restartService">{{ t("settings.serviceRestart") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="serviceBusy" @click="stopService">{{ t("settings.serviceStop") }}</t-button>
      </div>
      <p class="muted">{{ serviceMessage }}</p>
    </section>
    <section class="card" id="disk">
      <h2>{{ t("settings.diskTitle") }}</h2>
      <p>{{ t("settings.diskFree", { n: diskFree }) }}</p>
      <p class="muted">{{ diskSuggest }}</p>
      <div class="row" style="margin-top: 12px">
        <t-button theme="default" variant="outline" @click="cleanup">{{ t("settings.cleanup") }}</t-button>
      </div>
      <p class="muted">{{ cleanupMessage }}</p>
    </section>
    <section class="card" id="habits">
      <h2>{{ t("settings.habitsTitle") }}</h2>
      <p class="muted">{{ t("settings.habitsHint") }}</p>
      <p v-if="!habits.length" class="muted">{{ t("settings.habitsEmpty") }}</p>
      <div v-for="item in habits" :key="item.id" class="card">
        <div>{{ item.pattern }} · {{ t("settings.habitsTimes", { n: item.count }) }}</div>
        <t-input v-model="item.note" />
        <div class="row" style="margin-top: 8px">
          <t-button theme="default" variant="outline" @click="saveHabit(item)">{{ t("settings.habitsSave") }}</t-button>
          <t-button theme="default" variant="outline" @click="removeHabit(item.id)">{{ t("common.delete") }}</t-button>
        </div>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api } from "../api/client";
import { setLanguage, t } from "../i18n";
import { confirmDialog } from "../ui";

const postizConsoleUrl = computed(
  () => postizStatus.value?.url || postizConfig.value?.base_url || postizBaseUrl.value || "http://127.0.0.1:4007",
);

const route = useRoute();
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
const localFonts = ref<{ id: string; name: string; license: string; source: string; note: string; installed: boolean; files: string[] }[]>([]);
const habits = ref<{ id: number; pattern: string; count: number; note: string }[]>([]);
const agentAccount = ref("");
const agentMasked = ref("");
const keyMessage = ref("");
const diskFree = ref(0);
const diskSuggest = ref("");
const cleanupMessage = ref("");
const serviceBusy = ref(false);
const serviceMessage = ref("");
const postizStatus = ref<{
  installed?: boolean;
  running?: boolean;
  reachable?: boolean;
  url?: string;
  data_dir?: string;
  license?: string;
  repo?: string;
  postgres?: string;
  redis?: string;
  temporal?: string;
} | null>(null);
const postizInstall = ref<{ state?: string; error?: string } | null>(null);
const postizConfig = ref<{ base_url?: string; api_key_masked?: string; has_key?: boolean } | null>(null);
const postizBaseUrl = ref("http://127.0.0.1:4007");
const postizKey = ref("");
const postizBusy = ref(false);
const postizMessage = ref("");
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
    const data = await api<{ items: typeof fontItems.value; local_only_status?: typeof localFonts.value }>("/api/fonts");
    fontItems.value = data.items || [];
    localFonts.value = data.local_only_status || [];
  } catch {
    fontItems.value = [];
    localFonts.value = [];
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
  if (!(await confirmDialog({ body: t("settings.restoreConfirm", { name }), danger: true }))) return;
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
  await loadPostiz();
  habits.value = await api("/api/habits");
  void scrollToHash();
});

async function scrollToHash() {
  if (String(route.hash || "") !== "#postiz") return;
  await nextTick();
  document.getElementById("postiz")?.scrollIntoView({ behavior: "smooth", block: "start" });
}

watch(
  () => route.hash,
  () => {
    void scrollToHash();
  },
);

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

async function loadPostiz() {
  try {
    const data = await api<{
      status: typeof postizStatus.value;
      config: typeof postizConfig.value;
      install: typeof postizInstall.value;
    }>("/api/postiz/status");
    postizStatus.value = data.status || null;
    postizConfig.value = data.config || null;
    postizInstall.value = data.install || null;
    postizBaseUrl.value = data.config?.base_url || data.status?.url || "http://127.0.0.1:4007";
  } catch (err) {
    postizMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function postizAction(kind: "install" | "start" | "stop") {
  if (kind === "stop" && !(await confirmDialog({ body: t("postiz.confirmStop"), danger: true }))) return;
  postizBusy.value = true;
  postizMessage.value = "";
  try {
    let data: { note?: string } = {};
    if (kind === "install") data = await api("/api/postiz/install", { method: "POST" });
    else if (kind === "start") data = await api("/api/postiz/start", { method: "POST" });
    else data = await api("/api/postiz/stop", { method: "POST" });
    postizMessage.value = data.note || t("postiz.actionDone");
    await loadPostiz();
  } catch (err) {
    postizMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    postizBusy.value = false;
  }
}

async function savePostizConfig() {
  postizBusy.value = true;
  postizMessage.value = "";
  try {
    const body: Record<string, unknown> = { base_url: postizBaseUrl.value };
    if (postizKey.value.trim()) body.api_key = postizKey.value.trim();
    const data = await api<{ config: typeof postizConfig.value }>("/api/postiz/config", {
      method: "POST",
      body: JSON.stringify(body),
    });
    postizConfig.value = data.config || null;
    postizKey.value = "";
    postizMessage.value = t("postiz.configSaved");
    await loadPostiz();
  } catch (err) {
    postizMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    postizBusy.value = false;
  }
}

async function testPostiz() {
  postizBusy.value = true;
  postizMessage.value = "";
  try {
    const data = await api<{ ok: boolean; error?: string; integrations?: { name?: string }[] }>("/api/postiz/test", { method: "POST" });
    postizMessage.value = data.ok
      ? t("postiz.testOk", { n: data.integrations?.length || 0 })
      : t("postiz.testFail", { error: data.error || "" });
  } catch (err) {
    postizMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    postizBusy.value = false;
  }
}

async function stopService() {
  if (!(await confirmDialog({ body: t("settings.serviceStopConfirm"), danger: true }))) return;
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
  if (!(await confirmDialog({ body: t("settings.serviceRestartConfirm") }))) return;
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
