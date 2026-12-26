<template>
  <section class="card">
    <h2>{{ t("char.title") }}</h2>
    <p class="muted">{{ t("char.lead") }}</p>
    <p v-if="!ws.payload.value.script_confirmed" class="muted">{{ t("char.needScript") }}</p>
    <p v-if="ws.payload.value.character?.fallback_note" class="muted">{{ ws.payload.value.character.fallback_note }}</p>
    <t-button theme="primary" variant="base" v-if="ws.payload.value.script_confirmed && !ws.payload.value.character?.look_file && ws.payload.value.kind !== 'three'" @click="ws.makeLooks" :disabled="ws.busy.value">{{ t("char.makeLook") }}</t-button>
    <t-button theme="primary" variant="base" v-if="ws.payload.value.script_confirmed && ws.payload.value.kind === 'three'" @click="ws.threeD" :disabled="ws.busy.value">
      {{ subtype === "3D 角色" ? t("char.start3d") : t("char.start3dScene") }}
    </t-button>
    <p v-if="ws.payload.value.kind === 'three' && subtype === '3D 角色'" class="muted">{{ t("char.threeRoleHint") }}</p>
    <p v-else-if="ws.payload.value.kind === 'three'" class="muted">{{ t("char.threeSceneHint", { subtype }) }}</p>
    <div v-if="ws.payload.value.script_confirmed && ws.payload.value.kind === 'three' && subtype !== '3D 角色'" class="row" style="margin-top: 8px">
      <t-button theme="default" variant="outline" type="button" :disabled="lineBusy" @click="submitShowcaseLine">{{ t("char.bgShowcase") }}</t-button>
      <span v-if="lineNote" class="muted">{{ lineNote }}</span>
    </div>
    <div v-if="showcaseFrames.length" style="margin-top: 10px">
      <div class="muted">{{ t("char.showcaseTitle", { engine: ws.workspace.value?.three_showcase?.engine || "Blender" }) }}</div>
      <div class="row" style="margin-top: 6px">
        <img v-for="url in showcaseFrames" :key="url" :src="url" :alt="t('char.look')" style="max-width: 200px; border-radius: 8px; background: #f4f1ea" />
      </div>
      <p v-if="ws.workspace.value?.three_showcase?.note" class="muted">{{ ws.workspace.value?.three_showcase?.note }}</p>
    </div>
    <div v-if="ws.payload.value.script_confirmed" style="margin-top: 10px">
      <label>{{ t("char.uploadLook") }}</label>
      <input type="file" accept="image/png,image/jpeg,image/webp" :disabled="lookBusy" @change="onLookFile" />
      <p v-if="lookNote" class="muted">{{ lookNote }}</p>
    </div>
    <div v-if="ws.files.value.character_look" style="margin-top: 10px">
      <div class="muted">{{ t("char.look") }}</div>
      <img :src="ws.files.value.character_look" :alt="t('char.look')" style="max-width: 240px; background: #f4f1ea" />
    </div>
    <div v-if="ws.files.value.character_head && !ws.payload.value.character?.head_confirmed" style="margin-top: 10px">
      <div class="muted">{{ t("char.confirmHeadHint") }}</div>
      <img :src="ws.files.value.character_head" :alt="t('char.confirmHead')" style="max-width: 240px; background: #f4f1ea" />
      <div class="row" style="margin-top: 8px">
        <t-button theme="primary" variant="base" @click="ws.confirmHead" :disabled="ws.busy.value">{{ t("char.confirmHead") }}</t-button>
      </div>
    </div>
    <div v-if="ws.payload.value.character?.head_confirmed && ws.files.value.character_body && !ws.payload.value.character?.body_confirmed" style="margin-top: 10px">
      <div class="muted">{{ t("char.confirmBodyHint") }}</div>
      <img :src="ws.files.value.character_body" :alt="t('char.confirmBody')" style="max-width: 240px; background: #f4f1ea" />
      <div class="row" style="margin-top: 8px">
        <t-button theme="primary" variant="base" @click="ws.confirmBody" :disabled="ws.busy.value">{{ t("char.confirmBody") }}</t-button>
      </div>
    </div>
    <div style="margin-top: 12px">
      <div class="muted">{{ t("char.modelUpload") }}</div>
      <p class="muted" style="font-size: 12px">{{ t("char.modelUploadHint") }}</p>
      <div class="row" style="margin-bottom: 8px">
        <input type="file" accept=".glb,.gltf" :disabled="modelBusy" @change="onModelFile" style="max-width: 280px" />
        <span v-if="modelNote" class="muted">{{ modelNote }}</span>
      </div>
    </div>
    <div v-if="ws.files.value.character_model" style="margin-top: 12px">
      <div class="muted">{{ t("char.preview3d") }}</div>
      <p class="muted" style="font-size: 12px">{{ t("char.preview3dHint") }}</p>
      <model-viewer
        :src="ws.files.value.character_model"
        camera-controls
        auto-rotate
        shadow-intensity="0.6"
        :alt="t('char.preview3d')"
        style="width: 100%; height: 360px; background: #f4f1ea; border-radius: 12px; display: block"
      ></model-viewer>
      <div class="row" style="margin-top: 8px">
        <t-button variant="outline" :disabled="ws.busy.value" @click="compressModel">{{ t("char.compress3d") }}</t-button>
        <span class="muted" v-if="ws.payload.value.character?.model_compress">
          {{ ws.payload.value.character.model_compress.before }} → {{ ws.payload.value.character.model_compress.after }}
          · {{ ws.payload.value.character.model_compress.engine }}
        </span>
      </div>
      <p v-if="ws.payload.value.character?.model_original" class="muted" style="font-size: 12px">
        {{ t("char.compress3dBefore", { name: ws.payload.value.character.model_original }) }}
      </p>
      <p v-if="compressNote" class="muted">{{ compressNote }}</p>
      <div class="row" style="margin-top: 10px; align-items: center">
        <t-button variant="outline" :disabled="ws.busy.value || showcaseBusy" @click="renderShowcase">{{ showcaseBusy ? t("common.loading") : t("char.modelShowcase") }}</t-button>
        <span v-if="showcaseNote" class="muted">{{ showcaseNote }}</span>
      </div>
      <div v-if="modelShowcaseFrames.length" style="margin-top: 10px">
        <div class="muted">{{ t("char.modelShowcaseTitle", { engine: ws.workspace.value?.model_showcase?.engine || "Blender" }) }}</div>
        <div class="row" style="margin-top: 6px; flex-wrap: wrap">
          <img v-for="(url, idx) in modelShowcaseFrames" :key="url" :src="url" :alt="(ws.workspace.value?.model_showcase?.views || [])[idx] || t('char.modelShowcaseTitle', { engine: 'Blender' })" style="max-width: 260px; border-radius: 8px; background: #f4f1ea" />
        </div>
        <p v-if="ws.workspace.value?.model_showcase?.note" class="muted" style="font-size: 12px">{{ ws.workspace.value.model_showcase.note }}</p>
      </div>
    </div>
    <div style="margin-top: 12px">
      <div class="muted">{{ t("char.vrmTitle") }}</div>
      <p class="muted" style="font-size: 12px">{{ t("char.vrmHint") }}</p>
      <div v-if="ws.payload.value.script_confirmed || ws.files.value.character_vrm" class="row" style="margin-bottom: 8px">
        <label class="muted" style="margin: 0; font-weight: 400">
          {{ t("char.vrmUpload") }}
          <input type="file" accept=".vrm" :disabled="vrmBusy" @change="onVrmFile" />
        </label>
        <span v-if="vrmNote" class="muted">{{ vrmNote }}</span>
      </div>
      <VrmViewer v-if="ws.files.value.character_vrm" :src="ws.files.value.character_vrm" />
      <p v-else class="muted" style="font-size: 12px">—</p>
    </div>
    <div v-if="ws.characterRenders.value.length" class="row" style="margin-top: 10px; flex-wrap: wrap">
      <div v-for="item in ws.characterRenders.value" :key="item.url" style="margin: 6px">
        <div class="muted">{{ item.name }}</div>
        <img :src="item.url" :alt="item.name" style="max-width: 140px; background: #f4f1ea" />
      </div>
    </div>
    <p v-if="ws.payload.value.script_confirmed && !ws.characterNeeded.value" class="muted">{{ t("char.notNeeded") }}</p>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import "@google/model-viewer";
import { t } from "../../i18n";
import VrmViewer from "./VrmViewer.vue";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const lookBusy = ref(false);
const lookNote = ref("");
const lineBusy = ref(false);
const lineNote = ref("");
const compressNote = ref("");
const showcaseBusy = ref(false);
const showcaseNote = ref("");
const modelBusy = ref(false);
const modelNote = ref("");
async function onModelFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  modelBusy.value = true;
  modelNote.value = "";
  try {
    await ws.uploadCharacterModel(file);
    modelNote.value = t("char.modelUploaded");
  } catch (err) {
    modelNote.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    modelBusy.value = false;
    input.value = "";
  }
}
const vrmBusy = ref(false);
const vrmNote = ref("");

async function renderShowcase() {
  showcaseBusy.value = true;
  showcaseNote.value = "";
  try {
    await ws.renderModelShowcase();
    showcaseNote.value = t("char.modelShowcaseDone");
  } catch (err) {
    showcaseNote.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    showcaseBusy.value = false;
  }
}

const modelShowcaseFrames = computed(() => {
  const frames = ((ws.workspace.value as any)?.model_showcase?.frames || []) as string[];
  const project = ws.project.value as (Record<string, any> | null);
  const account = String(project?.account || "local");
  const pid = String(project?.id || ws.projectId.value);
  const stamp = String(project?.updated_at || "").replace(/[ :]/g, "");
  return frames.map((rel) => `/media/projects/${account}/${pid}/${rel}?t=${stamp}`);
});

async function compressModel() {
  compressNote.value = "";
  try {
    await ws.compressModel();
    compressNote.value = t("char.compress3dDone");
  } catch (err) {
    compressNote.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function onVrmFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  vrmBusy.value = true;
  vrmNote.value = "";
  try {
    await ws.uploadCharacterVrm(file);
    vrmNote.value = t("char.vrmUploaded");
  } catch (err) {
    vrmNote.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    vrmBusy.value = false;
    input.value = "";
  }
}

async function submitShowcaseLine() {
  lineBusy.value = true;
  lineNote.value = "";
  try {
    await ws.submitLine("three-showcase");
    lineNote.value = t("char.lineSubmitted");
  } catch (err) {
    lineNote.value = err instanceof Error ? err.message : t("char.lineFailed");
  } finally {
    lineBusy.value = false;
  }
}
const subtype = computed(() => String(ws.payload.value.subtype || "3D 角色"));
const showcaseFrames = computed(() => {
  const frames = (ws.workspace.value?.three_showcase?.frames || []) as string[];
  const project = ws.project.value as (Record<string, any> | null);
  const account = String(project?.account || "local");
  const pid = String(project?.id || ws.projectId.value);
  const stamp = String(project?.updated_at || "").replace(/[ :]/g, "");
  return frames.map((rel) => `/media/projects/${account}/${pid}/${rel}?t=${stamp}`);
});

async function onLookFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  lookBusy.value = true;
  lookNote.value = "";
  try {
    const dataUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(new Error(t("char.lookUnreadable")));
      reader.readAsDataURL(file);
    });
    await ws.uploadLook(dataUrl);
    lookNote.value = t("char.lookUploaded");
  } catch (err) {
    lookNote.value = err instanceof Error ? err.message : t("char.lookUploadFailed");
  } finally {
    lookBusy.value = false;
    input.value = "";
  }
}
</script>
