<template>
  <main class="page narrow">
    <div class="page-head">
      <div>
        <h1>{{ t("create.title") }}</h1>
        <p class="muted">{{ t("create.step") }}</p>
      </div>
      <t-button theme="default" variant="outline" type="button" @click="router.push('/templates')">{{ t("create.fromTemplate") }}</t-button>
    </div>

    <section class="card">
      <h2>{{ t("create.sectionBasic") }}</h2>
      <div class="form-grid">
        <div>
          <label>{{ t("create.kind") }}</label>
          <t-select v-model="typeId" @change="onTypeChange">
            <t-option v-for="item in types" :key="item.id" :value="item.id">{{ kindName(item.id, item.name) }}</t-option>
          </t-select>
          <p class="muted" style="font-size: 12px">{{ t("create.subtypeHint", { list: (current?.children || []).map(childName).join("、") }) }}</p>
        </div>
        <div>
          <label>{{ t("create.subtype") }}</label>
          <t-select v-model="subtype">
            <t-option v-for="item in current?.children || []" :key="item" :value="item">{{ childName(item) }}</t-option>
          </t-select>
          <p v-if="!canEnter" class="muted" style="font-size: 12px">{{ t("create.later") }}</p>
        </div>
        <div>
          <label>{{ t("create.name") }}</label>
          <t-input v-model="name" :placeholder="t('create.namePh')" />
        </div>
        <div>
          <label>{{ t("create.inputMode") }}</label>
          <t-select v-model="inputMode">
            <t-option value="idea">{{ t("create.modeIdea") }}</t-option>
            <t-option value="novel">{{ t("create.modeNovel") }}</t-option>
            <t-option value="script">{{ t("create.modeScript") }}</t-option>
            <t-option v-if="typeId === 'promo'" value="brief">{{ t("create.modeBrief") }}</t-option>
          </t-select>
          <p v-if="inputMode === 'script'" class="muted" style="font-size: 12px">{{ t("create.scriptHint") }}</p>
        </div>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("create.sectionContent") }}</h2>

      <div v-if="inputMode === 'idea'">
        <label>{{ t("create.idea") }}</label>
        <t-textarea v-model="idea" :autosize="{ minRows: 6 }" :placeholder="t('create.ideaPh')" />
      </div>

      <div v-if="inputMode === 'novel'">
        <label>{{ t("create.novelFile") }}</label>
        <input type="file" accept=".txt,.md,.docx,.doc" @change="onTextFile" />
        <p class="muted">{{ fileNote }}</p>
        <div v-if="chapters.length">
          <p class="muted">{{ t("create.novelChapters", { n: chapters.length }) }}</p>
          <div class="row" style="max-height: 190px; overflow: auto">
            <t-button
              v-for="item in chapters"
              :key="'ch-' + item.index"
              size="small"
              :theme="item.index === chapterIndex ? 'primary' : 'default'"
              :variant="item.index === chapterIndex ? 'base' : 'outline'"
              @click="pickChapter(item.index)"
            >
              {{ item.title }} ({{ item.chars }} chars)
            </t-button>
          </div>
        </div>
        <label>{{ t("create.novel") }}</label>
        <t-textarea v-model="novel" :autosize="{ minRows: 4 }" :placeholder="t('create.novelPh')" />
      </div>

      <div v-if="inputMode === 'script'">
        <label>{{ t("create.scriptLabel") }}</label>
        <input type="file" accept=".txt,.md,.docx,.doc" @change="onTextFile" />
        <p class="muted">{{ fileNote }}</p>
        <t-textarea v-model="importedScript" :autosize="{ minRows: 8 }" :placeholder="t('create.scriptPh')" />
      </div>

      <div v-if="inputMode === 'brief'">
        <label>{{ t("create.briefLabel") }}</label>
        <input type="file" accept=".txt,.md,.docx,.doc" @change="onTextFile" />
        <p class="muted">{{ fileNote }}</p>
        <t-textarea v-model="clientBrief" :autosize="{ minRows: 6 }" :placeholder="t('create.briefPh')" />
        <label>{{ t("create.moreIdea") }}</label>
        <t-textarea v-model="idea" :autosize="{ minRows: 2 }" />
      </div>
    </section>

    <section class="card">
      <h2>{{ t("create.sectionSpec") }}</h2>
      <div class="form-grid">
        <template v-if="typeId === 'drama' && subtype === '电影'">
          <div>
            <label>{{ t("create.scenesLabel") }}</label>
            <t-input-number v-model="scenes" min="1" max="60" theme="normal" :placeholder="t('create.scenesPh')" />
          </div>
        </template>
        <template v-if="(typeId === 'drama' && subtype !== '电影') || typeId === 'anime'">
          <div>
            <label>{{ t("create.episodesLabel") }}</label>
            <t-input-number v-model="episodes" min="1" max="60" theme="normal" :placeholder="t('create.scenesPh')" />
          </div>
        </template>
        <template v-if="typeId === 'graphic'">
          <div>
            <label>{{ subtype === "连环画" ? t("create.pagesLabel") : t("create.sheetsLabel") }}</label>
            <t-input-number v-model="pages" min="1" max="60" theme="normal" :placeholder="t('create.scenesPh')" />
          </div>
        </template>
        <div>
          <label>{{ t("create.duration") }}</label>
          <t-input-number v-model="duration" min="6" max="180" theme="normal" :placeholder="t('create.durationPh')" />
        </div>
        <div>
          <label>{{ t("create.aspect") }}</label>
          <t-select v-model="aspect">
            <t-option v-for="item in aspectOptions" :key="item" :value="item">{{ item }}</t-option>
          </t-select>
        </div>
      </div>
      <p class="muted" style="font-size: 12px">{{ t("create.defaults") }}</p>

      <template v-if="typeId === 'graphic'">
        <h3>{{ t("create.printTitle") }}</h3>
        <p class="muted">{{ t("create.printHint") }}</p>
        <div class="form-grid three" style="max-width: 560px">
          <div>
            <label>{{ t("create.widthMm") }}</label>
            <t-input-number v-model="printWidth" min="0.1" step="0.1" theme="normal" :placeholder="t('exp.optional')" />
          </div>
          <div>
            <label>{{ t("create.heightMm") }}</label>
            <t-input-number v-model="printHeight" min="0.1" step="0.1" theme="normal" :placeholder="t('exp.optional')" />
          </div>
          <div>
            <label>{{ t("create.bleedMm") }}</label>
            <t-input-number v-model="printBleed" min="0" step="0.1" theme="normal" :placeholder="t('exp.optional')" />
          </div>
        </div>
      </template>

      <template v-if="typeId === 'drama' || typeId === 'anime'">
        <h3>{{ t("create.placementTitle") }}</h3>
        <p class="muted">{{ t("create.placementHint") }}</p>
        <t-checkbox v-model="placement.enabled">{{ t("create.placementEnable") }}</t-checkbox>
        <div v-if="placement.enabled" class="form-grid">
          <div>
            <label>{{ t("create.placementBrand") }}</label>
            <t-input v-model="placement.brand" :placeholder="t('create.placementBrandPh')" />
          </div>
          <div>
            <label>{{ t("create.placementProduct") }}</label>
            <t-input v-model="placement.product" :placeholder="t('create.placementProductPh')" />
          </div>
          <div>
            <label>{{ t("create.placementAllowed") }}</label>
            <t-input v-model="placement.allowed" :placeholder="t('create.placementAllowedPh')" />
          </div>
          <div>
            <label>{{ t("create.placementRequired") }}</label>
            <t-input v-model="placement.required_text" :placeholder="t('exp.optional')" />
          </div>
          <div>
            <label>{{ t("create.placementForbidden") }}</label>
            <t-input v-model="placement.forbidden" :placeholder="t('create.placementForbiddenPh')" />
          </div>
          <div>
            <label>{{ t("create.placementTarget") }}</label>
            <t-input v-model="placement.target" :placeholder="t('create.placementTargetPh')" />
          </div>
          <div style="grid-column: 1 / -1">
            <label>{{ t("create.placementNote") }}</label>
            <t-input v-model="placement.note" :placeholder="t('exp.optional')" />
          </div>
        </div>
      </template>
    </section>

    <section class="card">
      <h2>{{ t("create.sectionStyle") }}</h2>
      <div class="form-grid">
        <div>
          <label>{{ t("create.director") }}</label>
          <t-select :placeholder="t('create.directorNone')"  v-model="directorPreset">
            <t-option value="">{{ t("create.directorNone") }}</t-option>
            <t-option v-for="item in directors" :key="item.id" :value="item.id">{{ item.nameZh }}</t-option>
          </t-select>
          <p class="muted" style="font-size: 12px">{{ t("create.directorHint") }}</p>
        </div>
        <div>
          <label>{{ t("create.borrow") }}</label>
          <t-select :placeholder="t('create.directorNone')"  v-model="directorBorrow">
            <t-option value="">{{ t("create.directorNone") }}</t-option>
            <t-option v-for="item in directors" :key="'b-' + item.id" :value="item.id">{{ item.nameZh }}</t-option>
          </t-select>
        </div>
        <div>
          <label>{{ t("create.borrowDim") }}</label>
          <t-select :placeholder="t('create.directorNone')"  v-model="borrowDim">
            <t-option value="">{{ t("create.directorNone") }}</t-option>
            <t-option v-for="item in dims" :key="item" :value="item">{{ item }}</t-option>
          </t-select>
        </div>
        <div>
          <label>{{ t("create.light") }}</label>
          <t-select :placeholder="t('create.baseline')"  v-model="lightPreset">
            <t-option value="">{{ t("create.baseline") }}</t-option>
            <t-option v-for="item in lights" :key="item.id" :value="item.id">{{ item.nameZh }}</t-option>
          </t-select>
        </div>
        <div>
          <label>{{ t("create.aesthetic") }}</label>
          <t-select :placeholder="t('create.baseline')"  v-model="aestheticPreset">
            <t-option value="">{{ t("create.baseline") }}</t-option>
            <t-option v-for="item in aesthetics" :key="item.id" :value="item.id">{{ item.nameZh }}</t-option>
          </t-select>
        </div>
      </div>
      <t-checkbox v-if="typeId === 'social'" v-model="keepSingle">{{ t("create.keepSingle") }}</t-checkbox>
      <p v-if="error" class="banner" style="margin-top: 14px; border-left-color: var(--danger)">{{ error }}</p>
      <div class="actions-bar">
        <t-button theme="primary" variant="base" @click="submit" :disabled="!canEnter || busy">{{ busy ? t("create.submitting") : t("create.submit") }}</t-button>
        <t-button theme="default" variant="outline" @click="router.push('/templates')">{{ t("create.fromTemplate") }}</t-button>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api/client";
import { childName, kindName, t } from "../i18n";

type TypeItem = { id: string; name: string; children: string[]; phase1: boolean };

const route = useRoute();
const router = useRouter();
const types = ref<TypeItem[]>([]);
const typeId = ref((route.query.kind as string) || "promo");
const subtype = ref("");
const name = ref("");
const idea = ref("");
const novel = ref("");
const duration = ref("");
const aspect = ref("16:9");
const keepSingle = ref(false);
const directorPreset = ref("");
const directorBorrow = ref("");
const borrowDim = ref("");
const lightPreset = ref("");
const aestheticPreset = ref("");
const directors = ref<{ id: string; nameZh: string }[]>([]);
const lights = ref<{ id: string; nameZh: string }[]>([]);
const aesthetics = ref<{ id: string; nameZh: string }[]>([]);
const dims = ref<string[]>([]);
const error = ref("");
const busy = ref(false);
const inputMode = ref("idea");
const importedScript = ref("");
const clientBrief = ref("");
const chapters = ref<{ index: number; title: string; text: string; chars: number }[]>([]);
const chapterIndex = ref(0);
const fileNote = ref("");
const scenes = ref("");
const episodes = ref("");
const pages = ref("");
const printWidth = ref("");
const printHeight = ref("");
const printBleed = ref("");
const placement = ref({
  enabled: false,
  brand: "",
  product: "",
  allowed: "",
  required_text: "",
  forbidden: "",
  target: "",
  note: "",
});

const current = computed(() => types.value.find((item) => item.id === typeId.value));
const canEnter = computed(() => {
  if (typeId.value === "promo" || typeId.value === "graphic" || typeId.value === "social" || typeId.value === "anime") return true;
  if (typeId.value === "drama") return true;
  if (typeId.value === "three") return true;
  return false;
});
const aspectOptions = computed(() => (typeId.value === "social" ? ["9:16", "16:9", "4:3", "1:1", "3:4"] : ["16:9", "9:16"]));
const styleByKind: Record<string, string> = {
  drama: "写实剧情",
  graphic: "平面构图",
  social: "社交短片",
  anime: "动画动漫",
  three: "立体展示",
  promo: "商业文字动效",
};

function defaultAspect(kind: string) {
  return kind === "drama" || kind === "social" ? "9:16" : "16:9";
}

function onTypeChange() {
  subtype.value = current.value?.children[0] || "";
  aspect.value = defaultAspect(typeId.value);
  if (inputMode.value === "brief" && typeId.value !== "promo") inputMode.value = "idea";
}

function pickChapter(index: number) {
  chapterIndex.value = index;
  novel.value = chapters.value[index]?.text || "";
}

async function onTextFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  fileNote.value = t("create.reading", { name: file.name });
  const body = new FormData();
  body.append("file", file);
  try {
    const res = await fetch("/api/intake/extract", { method: "POST", body });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(String(data.detail || t("create.unreadable")));
    const text = String(data.chapters?.[0]?.text || data.preview || "");
    if (inputMode.value === "novel") {
      chapters.value = data.chapters || [];
      pickChapter(0);
      fileNote.value = t("create.novelChapters", { n: data.chapter_count }) + ` (${data.filename}, ${data.chars} chars)`;
    } else if (inputMode.value === "brief") {
      clientBrief.value = data.preview || text;
      fileNote.value = `${data.filename}: ${data.chars} chars`;
    } else {
      importedScript.value = text;
      fileNote.value = `${data.filename}: ${data.chars} chars`;
    }
  } catch (err) {
    fileNote.value = err instanceof Error ? err.message : t("create.unreadable");
  } finally {
    input.value = "";
  }
}

onMounted(async () => {
  const data = await api<{ types: TypeItem[] }>("/api/types");
  types.value = data.types;
  if (!types.value.some((item) => item.id === typeId.value)) typeId.value = "promo";
  subtype.value = current.value?.children.includes("微短剧") && typeId.value === "drama"
    ? "微短剧"
    : current.value?.children[0] || "";
  aspect.value = defaultAspect(typeId.value);
  const presets = await api<{
    directors: { id: string; nameZh: string }[];
    lights: { id: string; nameZh: string }[];
    aesthetics: { id: string; nameZh: string }[];
    dims: string[];
  }>("/api/presets");
  directors.value = presets.directors || [];
  lights.value = presets.lights || [];
  aesthetics.value = presets.aesthetics || [];
  dims.value = presets.dims || [];
});

async function submit() {
  error.value = "";
  busy.value = true;
  try {
    if (inputMode.value === "script" && !importedScript.value.trim()) {
      throw new Error(t("create.needScript"));
    }
    if (inputMode.value === "brief" && !clientBrief.value.trim()) {
      throw new Error(t("create.needBrief"));
    }
    const printSpec: Record<string, number | null> = {};
    if (typeId.value === "graphic") {
      if (printWidth.value !== "") printSpec.width_mm = Number(printWidth.value);
      if (printHeight.value !== "") printSpec.height_mm = Number(printHeight.value);
      if (printBleed.value !== "") printSpec.bleed_mm = Number(printBleed.value);
      if ((printSpec.width_mm == null) !== (printSpec.height_mm == null)) {
        throw new Error(t("create.printPair"));
      }
    }
    const placementBody =
      (typeId.value === "drama" || typeId.value === "anime") && placement.value.enabled && placement.value.brand.trim()
        ? placement.value
        : undefined;
    let modelOverrides: Record<string, { preview: string; final: string }> | undefined;
    if (String(route.query.mode || "") === "oneclick") {
      try {
        const raw = sessionStorage.getItem("qianmu_oneclick_overrides");
        if (raw) modelOverrides = JSON.parse(raw);
      } catch {
        modelOverrides = undefined;
      }
    }
    const created = await api<{ id: string }>("/api/projects", {
      method: "POST",
      body: JSON.stringify({
        model_overrides: modelOverrides || undefined,
        name: name.value,
        kind: typeId.value,
        subtype: subtype.value,
        idea: idea.value,
        novel: novel.value,
        duration: duration.value ? Number(duration.value) : null,
        aspect: aspect.value,
        style: styleByKind[typeId.value] || "商业文字动效",
        keep_single_take: keepSingle.value,
        director_preset: directorPreset.value,
        director_borrow: directorBorrow.value,
        director_borrow_dims: borrowDim.value ? [borrowDim.value] : [],
        light_preset: lightPreset.value,
        aesthetic_preset: aestheticPreset.value,
        input_mode: inputMode.value,
        imported_script: inputMode.value === "script" ? importedScript.value : "",
        client_brief: inputMode.value === "brief" ? clientBrief.value : "",
        scenes: typeId.value === "drama" && subtype.value === "电影" && scenes.value ? Number(scenes.value) : null,
        episodes: episodes.value ? Number(episodes.value) : null,
        pages: typeId.value === "graphic" && pages.value ? Number(pages.value) : null,
        brand_placement: placementBody || null,
        print_spec: Object.keys(printSpec).length ? printSpec : null,
        novel_name: inputMode.value === "novel" ? fileNote.value : "",
      }),
    });
    if (inputMode.value === "novel" && chapters.value.length) {
      await api(`/api/projects/${created.id}/intake`, {
        method: "POST",
        body: JSON.stringify({
          input_mode: "novel",
          novel_name: fileNote.value,
          chapters: chapters.value,
          novel_chapter_index: chapterIndex.value,
        }),
      });
    }
    await api(`/api/projects/${created.id}/write`, { method: "POST" });
    const mode = String(route.query.mode || "");
    const flowId = String(route.query.flow || "");
    if (mode === "oneclick") {
      try {
        sessionStorage.removeItem("qianmu_oneclick_overrides");
      } catch {
        /* ignore */
      }
      await api(`/api/projects/${created.id}/one-click`, { method: "POST", body: JSON.stringify({ model_overrides: modelOverrides || null }) });
      router.push(`/project/${created.id}/studio/home`);
      return;
    }
    if (mode === "custom") {
      await api(`/api/projects/${created.id}/custom-combo`, {
        method: "POST",
        body: JSON.stringify({ mode: "custom", enabled: [], flow_id: flowId }),
      });
      router.push(`/project/${created.id}/studio/capabilities`);
      return;
    }
    router.push(`/project/${created.id}/studio/home`);
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("create.fail");
  } finally {
    busy.value = false;
  }
}
</script>
